# Copyright (c) 2026, Abraham Kalungi
# License: AGPL-3.0. See license.txt

import re
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

import frappe
from frappe.utils import cint

from frappe_social_media.core import util

DOCTYPE = "Social Media Settings"
WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
DEFAULT_TIMES = ["09:00", "12:00", "17:00"]
TIME_RE = re.compile(r"^([01]?\d|2[0-3]):([0-5]\d)(:\d{2}(\.\d+)?)?$")
MAX_PER_DAY = 12

FREE_STATUSES = ("Failed",)


def _hhmm(value) -> str | None:
	if isinstance(value, timedelta):
		minutes = int(value.total_seconds() // 60)
		return f"{minutes // 60 % 24:02d}:{minutes % 60:02d}"
	if isinstance(value, time):
		return value.strftime("%H:%M")
	match = TIME_RE.match(str(value or "").strip())
	return f"{int(match.group(1)):02d}:{match.group(2)}" if match else None


def defaults() -> dict[str, list[str]]:
	return {day: list(DEFAULT_TIMES) for day in WEEKDAYS}


def weekly() -> dict[str, list[str]]:
	rows = frappe.get_all(
		"Social Posting Time",
		filters={"parent": DOCTYPE, "parenttype": DOCTYPE, "parentfield": "posting_times"},
		fields=["weekday", "time"],
		order_by="idx asc",
	)
	if not rows:
		return defaults()
	week = {day: [] for day in WEEKDAYS}
	for row in rows:
		value = _hhmm(row.time)
		if row.weekday in week and value and value not in week[row.weekday]:
			week[row.weekday].append(value)
	return {day: sorted(times) for day, times in week.items()}


def is_default() -> bool:
	return not frappe.db.count("Social Posting Time", {"parent": DOCTYPE, "parenttype": DOCTYPE})


def validate(value) -> dict[str, list[str]]:
	if not isinstance(value, dict):
		frappe.throw("The posting times must be a list per weekday.")
	week = {}
	for day in WEEKDAYS:
		times = value.get(day) or []
		if not isinstance(times, list):
			frappe.throw(f"{day}'s posting times must be a list.")
		cleaned = []
		for item in times:
			hhmm = _hhmm(item)
			if not hhmm:
				frappe.throw(f"{item!r} on {day} is not a time. Use HH:MM.")
			if hhmm not in cleaned:
				cleaned.append(hhmm)
		if len(cleaned) > MAX_PER_DAY:
			frappe.throw(f"{day} can have at most {MAX_PER_DAY} posting times.")
		week[day] = sorted(cleaned)
	return week


def save(value) -> dict[str, list[str]]:
	week = validate(value)
	doc = frappe.get_single(DOCTYPE)
	doc.set("posting_times", [])
	for day in WEEKDAYS:
		for hhmm in week[day]:
			doc.append("posting_times", {"weekday": day, "time": f"{hhmm}:00"})
	doc.save(ignore_permissions=True)
	return weekly()


def _local(value: datetime | None, zone: ZoneInfo) -> datetime:
	if value is None:
		return datetime.now(zone)
	if value.tzinfo is None:
		return value.replace(tzinfo=zone)
	return value.astimezone(zone)


def slots_between(start: date, end: date, week: dict | None = None, zone: ZoneInfo | None = None) -> list[datetime]:
	week = week or weekly()
	zone = zone or util.tz()
	slots, day = [], start
	while day <= end:
		for hhmm in week.get(WEEKDAYS[day.weekday()], []):
			hour, minute = (int(part) for part in hhmm.split(":"))
			slots.append(datetime.combine(day, time(hour, minute), tzinfo=zone))
		day += timedelta(days=1)
	return slots


def _taken(slots: list[datetime], accounts=None) -> set[datetime]:
	if not slots:
		return set()
	utc = ZoneInfo("UTC")
	windows = []
	for index, slot in enumerate(slots):
		end = slot + timedelta(hours=1)
		following = slots[index + 1] if index + 1 < len(slots) else None
		if following and following.date() == slot.date() and following < end:
			end = following
		windows.append((slot, slot.astimezone(utc).replace(tzinfo=None), end.astimezone(utc).replace(tzinfo=None)))

	conditions = ["p.scheduled_at >= %(start)s", "p.scheduled_at < %(end)s", "p.status not in %(free)s"]
	values = {"start": windows[0][1], "end": max(w[2] for w in windows), "free": FREE_STATUSES}
	accounts = [cint(a) for a in (accounts or []) if cint(a)]
	if accounts:
		conditions.append(
			"exists (select 1 from `tabSocial Post Account` a where a.parent = p.name"
			" and a.parenttype = 'Social Post' and a.account in %(accounts)s)"
		)
		values["accounts"] = tuple(accounts)
	times = [row[0] for row in frappe.db.sql(
		f"select p.scheduled_at from `tabSocial Post` p where {' and '.join(conditions)}", values
	)]
	return {slot for slot, start, end in windows if any(start <= t < end for t in times)}


def upcoming_slots(after: datetime | None = None, count: int = 6, accounts=None, days: int = 28) -> list[dict]:
	zone = util.tz()
	after = _local(after, zone)
	week = weekly()
	slots = [s for s in slots_between(after.date(), after.date() + timedelta(days=days), week, zone) if s > after]
	slots = slots[: max(0, cint(count))]
	taken = _taken(slots, accounts)
	return [{"at": slot, "taken": slot in taken} for slot in slots]


def next_open_slots(after: datetime | None = None, count: int = 1, accounts=None, days: int = 28) -> list[datetime]:
	zone = util.tz()
	after = _local(after, zone)
	slots = [s for s in slots_between(after.date(), after.date() + timedelta(days=days), None, zone) if s > after]
	taken = _taken(slots, accounts)
	return [slot for slot in slots if slot not in taken][: max(0, cint(count))]


def next_open_slot(after: datetime | None = None, accounts=None, lead_minutes: int = 30, days: int = 28):
	zone = util.tz()
	start = _local(after, zone) + timedelta(minutes=lead_minutes)
	found = next_open_slots(start, 1, accounts, days)
	return found[0] if found else None


def slot_payload(slot: datetime) -> dict:
	return {"date": slot.date().isoformat(), "time": slot.strftime("%H:%M")}
