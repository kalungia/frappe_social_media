# Copyright (c) 2026, Abraham Kalungi
# License: AGPL-3.0. See license.txt

from collections import Counter
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

import frappe
from frappe.utils import cint

from frappe_social_media.core import util
from frappe_social_media.core.resources import account_image
from frappe_social_media.core.settings import Settings

UTC = ZoneInfo("UTC")


def _local_day_bounds(day, timezone):
	start = datetime.combine(day, time.min, timezone)
	end = datetime.combine(day, time.max, timezone)
	return start.astimezone(UTC).replace(tzinfo=None), end.astimezone(UTC).replace(tzinfo=None)


def _label(day, fmt: str) -> str:
	return fmt.replace("D", day.strftime("%a")).replace("M", day.strftime("%b")).replace("j", str(day.day))


def attention_items() -> dict:
	since = (util.utc_now() - timedelta(days=14)).replace(tzinfo=None)
	return {
		"failed_posts": frappe.db.count("Social Post", {"status": "Failed", "scheduled_at": [">=", since]}),
		"unauthorized_accounts": [
			{"uuid": a.uuid, "name": a.account_name, "provider": a.provider}
			for a in frappe.get_all("Social Account", filters={"authorized": 0},
				fields=["uuid", "account_name", "provider"])
		],
	}


def schedule_timeline() -> dict:
	timezone = util.tz()
	today = datetime.now(timezone).date()
	tomorrow = today + timedelta(days=1)
	start, _ = _local_day_bounds(today, timezone)
	_, end = _local_day_bounds(tomorrow, timezone)

	posts = frappe.get_all("Social Post", filters={"scheduled_at": ["between", [start, end]]},
		fields=["name", "status", "schedule_status", "scheduled_at"], order_by="scheduled_at asc")
	names = [p.name for p in posts]

	accounts_by_post: dict = {}
	excerpt_by_post: dict = {}
	if names:
		rows = frappe.get_all("Social Post Account", filters={"parent": ["in", names], "parenttype": "Social Post"},
			fields=["parent", "account"], order_by="idx asc")
		account_rows = {
			a.name: a for a in frappe.get_all("Social Account", filters={"name": ["in", list({r.account for r in rows})]},
				fields=["name", "account_name", "media", "provider"])
		} if rows else {}
		for r in rows:
			a = account_rows.get(cint(r.account)) or account_rows.get(r.account)
			if a:
				accounts_by_post.setdefault(r.parent, []).append(
					{"id": cint(a.name), "name": a.account_name, "image": account_image(a.media), "provider": a.provider}
				)
		for v in frappe.get_all("Social Post Version", filters={"parent": ["in", names], "is_original": 1},
			fields=["parent", "content"]):
			content = frappe.parse_json(v.content) or []
			body = content[0].get("body", "") if content else ""
			excerpt_by_post[v.parent] = util.str_limit(util.remove_html_tags(body).strip(), 70)

	by_day: dict = {}
	for p in posts:
		local = util.to_local(p.scheduled_at)
		by_day.setdefault(local.date(), []).append({
			"type": "post",
			"uuid": p.name,
			"time": local.strftime("%H:%M"),
			"time_label": local.strftime(util.time_format()).lower() if cint(Settings.get("time_format")) != 24
			else local.strftime(util.time_format()),
			"status": "PUBLISHING" if p.schedule_status == "Processing" else (p.status or "Draft").upper(),
			"excerpt": excerpt_by_post.get(p.name, ""),
			"accounts": accounts_by_post.get(p.name, []),
		})

	def day(d, is_today):
		return {"date": d.isoformat(), "is_today": is_today, "label": _label(d, "D, M j"), "items": by_day.get(d, [])}

	return {"timezone": str(timezone), "days": [day(today, True), day(tomorrow, False)]}


def content_runway(account_ids: list[int]) -> dict:
	days_count = 14
	timezone = util.tz()
	start_day = datetime.now(timezone).date()
	start, _ = _local_day_bounds(start_day, timezone)
	_, end = _local_day_bounds(start_day + timedelta(days=days_count - 1), timezone)

	account_filter, values = "", {"start": start, "end": end}
	if account_ids:
		account_filter = (" and exists (select 1 from `tabSocial Post Account` a where a.parent = p.name"
			" and a.parenttype = 'Social Post' and a.account in %(accounts)s)")
		values["accounts"] = tuple(account_ids)
	rows = frappe.db.sql(
		f"""select p.status, p.scheduled_at, p.published_at from `tabSocial Post` p
		where ((p.status = 'Scheduled' and p.scheduled_at between %(start)s and %(end)s)
			or (p.status = 'Published' and p.published_at between %(start)s and %(end)s)){account_filter}""",
		values, as_dict=True,
	)
	counts = Counter(
		util.to_local(r.published_at if r.status == "Published" else r.scheduled_at).date().isoformat() for r in rows
	)
	days = []
	for offset in range(days_count):
		d = start_day + timedelta(days=offset)
		days.append({"date": d.isoformat(), "label": _label(d, "D, M j"), "count": counts.get(d.isoformat(), 0)})

	runway = 0
	for d in days:
		if d["count"] == 0:
			break
		runway += 1

	return {
		"days": days,
		"runway_days": runway,
		"total": sum(counts.values()),
		"has_history": bool(counts) or bool(
			frappe.db.exists("Social Post", {"status": ["in", ["Scheduled", "Published", "Failed"]]})
		),
	}


def consistency() -> dict:
	days_count = 365
	timezone = util.tz()
	week_starts_on = cint(Settings.get("week_starts_on"))
	end_day = datetime.now(timezone).date()
	start_day = end_day - timedelta(days=days_count - 1)
	start, _ = _local_day_bounds(start_day, timezone)
	_, end = _local_day_bounds(end_day, timezone)

	published = frappe.get_all("Social Post", filters={"status": "Published", "published_at": ["between", [start, end]]},
		pluck="published_at")
	counts = Counter(util.to_local(p).date().isoformat() for p in published)

	days, active = [], 0
	for offset in range(days_count):
		d = start_day + timedelta(days=offset)
		count = counts.get(d.isoformat(), 0)
		active += 1 if count else 0
		days.append({"date": d.isoformat(), "label": _label(d, "M j"), "count": count})

	def dow(d):
		return (d.weekday() + 1) % 7

	leading = (dow(start_day) - week_starts_on + 7) % 7
	trailing = 6 - ((dow(end_day) - week_starts_on + 7) % 7)
	cells = [None] * leading + days + [None] * trailing
	columns = [cells[i:i + 7] for i in range(0, len(cells), 7)]

	grid_start = start_day - timedelta(days=leading)
	labels, month = {}, None
	for index in range(len(columns)):
		d = grid_start + timedelta(weeks=index)
		if d.month != month:
			month = d.month
			labels[index] = d.strftime("%b")
	indexes = list(labels)
	if len(indexes) > 1 and indexes[1] - indexes[0] < 3:
		labels.pop(indexes[0])
	if indexes and len(columns) - indexes[-1] < 3:
		labels.pop(indexes[-1], None)

	week_start = end_day - timedelta(days=(dow(end_day) - week_starts_on + 7) % 7)
	weekdays = [(week_start + timedelta(days=i)).strftime("%a") for i in range(7)]

	reversed_days = list(reversed(days))
	if reversed_days and reversed_days[0]["count"] == 0:
		reversed_days.pop(0)
	streak = 0
	for d in reversed_days:
		if d["count"] == 0:
			break
		streak += 1

	return {
		"weeks": [{"month": labels.get(i), "days": col} for i, col in enumerate(columns)],
		"weekdays": weekdays,
		"active_days": active,
		"total_days": days_count,
		"current_streak": streak,
	}
