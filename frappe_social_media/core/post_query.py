# Copyright (c) 2026, Abraham Kalungi
# License: AGPL-3.0. See license.txt

import re
from datetime import date, timedelta

import frappe
from frappe.utils import cint, getdate

STATUS_MAP = {"draft": "Draft", "scheduled": "Scheduled", "published": "Published", "failed": "Failed"}
ROLLING_DAYS = {"4days": 4, "week": 7, "2weeks": 14}
DATE_RE = re.compile(r"^\d{4}-(0[1-9]|1[0-2])-(0[1-9]|[12]\d|3[01])$")


def _as_list(value):
	if value in (None, "", []):
		return []
	return value if isinstance(value, list) else [value]


def build(params: dict, week_starts_on: int = 1) -> tuple[str, dict]:
	conditions, values = ["1=1"], {}

	status = STATUS_MAP.get(params.get("status") or "")
	if status:
		conditions.append("p.status = %(status)s")
		values["status"] = status

	exclude = STATUS_MAP.get(params.get("exclude_status") or "")
	if exclude:
		conditions.append("p.status != %(exclude_status)s")
		values["exclude_status"] = exclude

	keyword = (params.get("keyword") or "").strip()
	if keyword:
		conditions.append(
			"exists (select 1 from `tabSocial Post Version` v where v.parent = p.name and v.parenttype = 'Social Post'"
			" and lower(json_extract(v.content, '$[*].body')) like %(keyword)s)"
		)
		values["keyword"] = f"%{keyword.lower()}%"

	accounts = [cint(a) for a in _as_list(params.get("accounts"))]
	if accounts:
		conditions.append(
			"exists (select 1 from `tabSocial Post Account` a where a.parent = p.name and a.parenttype = 'Social Post'"
			" and a.account in %(accounts)s)"
		)
		values["accounts"] = tuple(accounts)

	tags = [cint(t) for t in _as_list(params.get("tags"))]
	if tags:
		conditions.append(
			"exists (select 1 from `tabSocial Post Tag` t where t.parent = p.name and t.parenttype = 'Social Post'"
			" and t.tag in %(tags)s)"
		)
		values["tags"] = tuple(tags)

	day = params.get("date")
	if day and DATE_RE.match(str(day)):
		start, end = date_range(getdate(day), params.get("calendar_type"), week_starts_on)
		if start:
			from frappe_social_media.core import util

			conditions.append("p.scheduled_at between %(date_from)s and %(date_to)s")
			values.update(
				date_from=util.convert_time_to_utc(f"{start.isoformat()} 00:00:00"),
				date_to=util.convert_time_to_utc(f"{end.isoformat()} 23:59:59"),
			)

	return " and ".join(conditions), values


def date_range(day: date, calendar_type: str | None, week_starts_on: int = 1):
	if calendar_type == "month":
		first = day.replace(day=1)
		next_month = (first + timedelta(days=32)).replace(day=1)
		return first - timedelta(days=10), next_month - timedelta(days=1) + timedelta(days=10)
	if calendar_type in ROLLING_DAYS:
		return day, day + timedelta(days=ROLLING_DAYS[calendar_type] - 1)
	if calendar_type == "day":
		return day, day
	return None, None


def names(params: dict, order_by: str, limit: int | None = None, offset: int = 0) -> list[str]:
	where, values = build(params)
	sql = f"select p.name from `tabSocial Post` p where {where} order by {order_by}"
	if limit:
		sql += f" limit {cint(limit)} offset {cint(offset)}"
	return [r[0] for r in frappe.db.sql(sql, values)]


def count(params: dict) -> int:
	where, values = build(params)
	return cint(frappe.db.sql(f"select count(*) from `tabSocial Post` p where {where}", values)[0][0])
