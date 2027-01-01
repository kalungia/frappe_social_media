# Copyright (c) 2026, Abraham Kalungi
# License: AGPL-3.0. See license.txt

import re
from datetime import timedelta

import frappe
from frappe.utils import cint

from frappe_social_media.core import models, post_query, util
from frappe_social_media.core.pagination import paginate
from frappe_social_media.core.resources import all_accounts, all_tags, post_collection, single_post
from frappe_social_media.core.services import ServiceManager
from frappe_social_media.core.settings import Settings
from frappe_social_media.inertia import Back, Json, NoContent, Page, Redirect, ValidationError
from frappe_social_media.inertia.routes import PREFIX

DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
TIME_RE = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")


def _filter(request) -> dict:
	return {
		"keyword": request.input("keyword", ""),
		"status": request.input("status"),
		"tags": request.input("tags", []),
		"accounts": request.input("accounts", []),
	}


def index(request):
	params = request.query
	per_page = 20
	page = max(1, cint(request.input("page", 1)))
	total = post_query.count(params)
	meta, links = paginate(total, page, per_page, f"/{PREFIX}/posts", request.query)
	names = post_query.names(
		params, "p.creation desc, p.name desc", limit=per_page, offset=(meta["current_page"] - 1) * per_page
	)
	return Page("Posts/Index", {
		"accounts": lambda: all_accounts("asc"),
		"tags": lambda: all_tags(),
		"filter": _filter(request),
		"posts": lambda: post_collection(names, request.route_name, request.input("accounts", []), meta, links),
		"has_failed_posts": bool(frappe.db.exists("Social Post", {"status": models.FAILED})),
	})


def create(request):
	if session := request.input("session"):
		return Redirect(f"/{PREFIX}/chats/{session}")
	schedule_at = request.route("schedule_at") or ""
	date, _, time = schedule_at.partition(" ")
	return Page("Posts/CreateEdit", {
		"default_accounts": Settings.get("default_accounts"),
		"accounts": all_accounts("asc"),
		"tags": all_tags(),
		"post": None,
		"schedule_at": {"date": date, "time": time if schedule_at else ""},
		"prefill": {"body": request.input("body", "")},
		"is_configured_service": ServiceManager.is_active(),
		"ai_session": None,
	})


def edit(request):
	post = models.get_post(request.route("post"))
	return Page("Posts/CreateEdit", {
		"accounts": all_accounts("asc"),
		"tags": all_tags(),
		"post": single_post(post.name, request.route_name),
		"is_configured_service": ServiceManager.is_active(),
		"service_configs": ServiceManager.exposed_configuration(),
		"ai_session": post.ai_session or None,
	})


def _validate_post_form(request) -> str | None:
	errors = {}
	for key in ("accounts", "tags"):
		value = request.input(key, [])
		if not isinstance(value, list) or any(not str(v).lstrip("-").isdigit() for v in value):
			errors[key] = f"The {key} field must be an array of integers."
	date, time = request.input("date"), request.input("time")
	if date and not DATE_RE.match(str(date)):
		errors["date"] = "The date field must match the format Y-m-d."
	if time and not TIME_RE.match(str(time)):
		errors["time"] = "The time field must match the format H:i."
	versions = request.input("versions")
	if not isinstance(versions, list) or not versions:
		errors["versions"] = "The versions field is required."
	else:
		for vi, version in enumerate(versions):
			for ci, item in enumerate(version.get("content") or []):
				body = item.get("body")
				if body is not None and len(str(body)) > 5000:
					errors[f"versions.{vi}.content.{ci}.body"] = "The body must not be greater than 5000 characters."
				media = item.get("media") or []
				if not isinstance(media, list) or any(not str(m).isdigit() for m in media):
					errors[f"versions.{vi}.content.{ci}.media"] = "The media must be an array of integers."
	if errors:
		raise ValidationError(errors)
	return f"{date} {time}" if date and time else None


def _validate_editable(post):
	if errors := models.editable_errors(post):
		raise ValidationError(errors)


def store(request):
	scheduled_at = _validate_post_form(request)
	post = models.create_post(
		request.input("accounts", []),
		request.input("versions"),
		request.input("tags", []),
		util.convert_time_to_utc(scheduled_at) if scheduled_at else None,
	)
	return Redirect(f"/{PREFIX}/posts/{post.name}")


def update(request):
	post = models.get_post(request.route("post"))
	scheduled_at = _validate_post_form(request)
	_validate_editable(post)
	models.update_post(
		post,
		request.input("accounts", []),
		request.input("versions"),
		request.input("tags", []),
		util.convert_time_to_utc(scheduled_at) if scheduled_at else None,
	)
	return NoContent()


def destroy(request):
	frappe.delete_doc("Social Post", models.get_post(request.route("post")).name, ignore_permissions=True)
	return _redirect_after_deleted(request)


def multiple_delete(request):
	for name in request.input("posts", []) or []:
		if frappe.db.exists("Social Post", name):
			frappe.delete_doc("Social Post", name, ignore_permissions=True)
	return _redirect_after_deleted(request)


def _redirect_after_deleted(request):
	if request.input("status") == "failed":
		if not frappe.db.exists("Social Post", {"status": models.FAILED}):
			return Redirect(f"/{PREFIX}/posts")
	return Back()


def schedule(request):
	post = models.get_post(request.route("post"))
	post_now = request.input("postNow")
	if post_now is None:
		raise ValidationError({"postNow": "The post now field is required."})
	post_now = bool(post_now) and str(post_now).lower() not in ("0", "false")

	errors = models.editable_errors(post)
	if post_now:
		post.scheduled_at = util.utc_now().replace(tzinfo=None, second=0, microsecond=0) + timedelta(minutes=1)
	if not models.can_schedule(post):
		errors["cannot_scheduled"] = "This post cannot be scheduled!\nThe date is in the past."
	if errors:
		raise ValidationError(errors)

	scheduled = util.utc_now().replace(tzinfo=None) if post_now else post.scheduled_at
	models.set_scheduled(post, scheduled)
	post.save(ignore_permissions=True)

	if post_now:
		from frappe_social_media.core.publishing import publish_post

		publish_post(post.name)

	return Json(f"The post has been scheduled.\n{util.published_format(scheduled)}")


def duplicate(request):
	source = models.get_post(request.route("post"))
	post = frappe.new_doc("Social Post")
	post.status = models.DRAFT
	for row in source.accounts:
		post.append("accounts", {"account": row.account})
	for row in source.tags:
		post.append("tags", {"tag": row.tag})
	for row in source.versions:
		post.append("versions", {"account_id": row.account_id, "is_original": row.is_original, "content": row.content})
	post.insert(ignore_permissions=True)
	if request.input("open") == "edit":
		return Redirect(f"/{PREFIX}/posts/{post.name}")
	return Redirect(f"/{PREFIX}/posts")


def update_scheduled_at(request):
	post = models.get_post(request.route("post"))
	date, time = request.input("date"), request.input("time")
	errors = {}
	if not date or not DATE_RE.match(str(date)):
		errors["date"] = "The date field must match the format Y-m-d."
	if not time or not TIME_RE.match(str(time)):
		errors["time"] = "The time field must match the format H:i."
	if errors:
		raise ValidationError(errors)
	_validate_editable(post)
	scheduled = util.convert_time_to_utc(f"{date} {time}")
	if post.status == models.SCHEDULED and util.as_utc(scheduled) < util.utc_now().replace(second=0, microsecond=0):
		raise ValidationError({"date": "The selected date and time is in the past."})
	models.set_scheduled(post, scheduled, status=None)
	post.save(ignore_permissions=True)
	return Json(single_post(post.name, request.route_name))
