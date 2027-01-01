# Copyright (c) 2026, Abraham Kalungi
# License: AGPL-3.0. See license.txt

from datetime import datetime, timedelta

import frappe
from frappe.utils import cint

from frappe_social_media.core import models, post_query, posting_times, util
from frappe_social_media.core.resources import all_accounts, all_tags, post_collection
from frappe_social_media.core.settings import Settings
from frappe_social_media.inertia import Json, Page, optional

TYPES = ("4days", "week", "2weeks", "month")
DEFAULT_TYPE = "week"
DRAFTS_LIMIT = 30
TIMELINE_PAST_DAYS = 14
TIMELINE_FUTURE_DAYS = 60
TIMELINE_LIMIT = 200


def _filter(request) -> dict:
	return {
		"keyword": request.input("keyword", ""),
		"status": request.input("status"),
		"tags": request.input("tags", []),
		"accounts": request.input("accounts", []),
	}


def _drafts_count() -> int:
	return frappe.db.count("Social Post", {"status": models.DRAFT})


def _drafts(request):
	names = frappe.get_all(
		"Social Post", filters={"status": models.DRAFT}, order_by="modified desc", limit=DRAFTS_LIMIT, pluck="name"
	)
	return post_collection(names, request.route_name)


def index(request):
	calendar_type = request.route("type")
	if calendar_type in TYPES:
		Settings.put("calendar_type", calendar_type)
	else:
		calendar_type = Settings.get_from_cache("calendar_type", DEFAULT_TYPE)
		if calendar_type not in TYPES:
			calendar_type = DEFAULT_TYPE
	selected_date = request.route("date") or datetime.now(util.tz()).date().isoformat()
	if not post_query.DATE_RE.match(selected_date):
		selected_date = datetime.now(util.tz()).date().isoformat()

	params = {**request.query, "calendar_type": calendar_type, "date": selected_date}
	names = post_query.names(params, "p.scheduled_at asc")

	return Page("Calendar", {
		"accounts": lambda: all_accounts("asc"),
		"tags": lambda: all_tags(),
		"posts": lambda: post_collection(names, request.route_name, request.input("accounts", [])),
		"type": calendar_type,
		"selected_date": selected_date,
		"filter": _filter(request),
		"posting_times": lambda: posting_times.weekly(),
		"drafts_count": lambda: _drafts_count(),
		"drafts": optional(lambda: _drafts(request)),
	})


def timeline(request):
	today = datetime.now(util.tz()).date()
	start, end = today - timedelta(days=TIMELINE_PAST_DAYS), today + timedelta(days=TIMELINE_FUTURE_DAYS)
	where, values = post_query.build({k: v for k, v in request.query.items() if k != "date"})
	values.update(
		date_from=util.convert_time_to_utc(f"{start.isoformat()} 00:00"),
		date_to=util.convert_time_to_utc(f"{end.isoformat()} 23:59"),
	)
	names = [row[0] for row in frappe.db.sql(
		f"select p.name from `tabSocial Post` p where {where}"
		" and p.scheduled_at between %(date_from)s and %(date_to)s"
		f" order by p.scheduled_at asc limit {TIMELINE_LIMIT}",
		values,
	)]
	return Page("Posts/Timeline", {
		"accounts": lambda: all_accounts("asc"),
		"tags": lambda: all_tags(),
		"posts": lambda: post_collection(names, request.route_name, request.input("accounts", [])),
		"filter": _filter(request),
		"today": today.isoformat(),
		"drafts_count": lambda: _drafts_count(),
	})


def slots(request):
	count = min(max(cint(request.input("count", 9)) or 9, 1), 30)
	upcoming = posting_times.upcoming_slots(count=count)
	following = posting_times.next_open_slots(count=1)
	return Json({
		"slots": [{**posting_times.slot_payload(item["at"]), "taken": item["taken"]} for item in upcoming],
		"next_open": posting_times.slot_payload(following[0]) if following else None,
		"timezone": Settings.get("timezone"),
		"abbr": datetime.now(util.tz()).strftime("%Z"),
	})
