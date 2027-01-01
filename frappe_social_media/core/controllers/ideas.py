# Copyright (c) 2026, Abraham Kalungi
# License: AGPL-3.0. See license.txt

import frappe

from frappe_social_media.ai import chat, ideas
from frappe_social_media.inertia import Json, Page, ValidationError


def index(request):
	data = ideas.page()
	if (
		chat.state()["enabled"]
		and not data["updated_at"]
		and not data["updating"]
		and any(s["current"] for s in data["sections"])
		and ideas.claim_first_run()
	):
		ideas.update()
		data["updating"] = True
	return Page("Ideas", data)


def update(request):
	try:
		ideas.update()
	except frappe.PermissionError:
		raise
	return Json({"updating": True})


def store(request):
	hook = str(request.input("hook", "") or "").strip()
	if not hook:
		raise ValidationError({"hook": "Write your idea first."})
	source_type = request.input("source_type") or "Own"
	if source_type not in ideas.SOURCES:
		raise ValidationError({"source_type": "Unknown source."})
	name = ideas.add(hook, source_type, request.input("source_ref"), request.input("source_text"))
	return Json({"idea": name})


def draft(request):
	try:
		return Json(ideas.draft(request.route("idea"), request.input("provider")))
	except frappe.DoesNotExistError as e:
		raise ValidationError({"idea": str(e)}) from e


def set_status(request):
	status = request.input("status")
	if status not in ideas.STATUSES:
		raise ValidationError({"status": "Unknown status."})
	ideas.set_status(request.route("idea"), status)
	return Json({"status": status})
