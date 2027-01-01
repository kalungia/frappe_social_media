# Copyright (c) 2026, Abraham Kalungi
# License: AGPL-3.0. See license.txt

import frappe

from frappe_social_media.core import replies
from frappe_social_media.inertia import Json, Page, ValidationError

TABS = {"to_answer": replies.TO_ANSWER, "answered": replies.ANSWERED, "skipped": replies.SKIPPED}
INSTRUCTION_LIMIT = 200


def index(request):
	from frappe_social_media.ai import replies as ai_replies

	range_key = request.input("range") if request.input("range") in replies.RANGES else replies.DEFAULT_RANGE
	tab = request.input("tab") if request.input("tab") in TABS else "to_answer"
	return Page("Replies", {
		"range": range_key,
		"tab": tab,
		"groups": replies.groups(range_key, TABS[tab]),
		"counts": replies.counts(range_key),
		"status": replies.status_info(),
		"drafting": {"enabled": ai_replies.is_enabled(), "auto": replies.auto_draft()},
	})


def _reply(request) -> str:
	name = request.route("reply")
	if not frappe.db.exists(replies.DOCTYPE, name):
		raise ValidationError({"reply": "This reply is gone. Use Update to read replies again."})
	return name


def update(request):
	started = replies.enqueue_fetch(notify=True)
	return Json({"fetching": True, "started": started})


def post(request):
	name = _reply(request)
	try:
		result = replies.post_reply(name, request.input("text") or "")
	except frappe.ValidationError as e:
		raise ValidationError({"text": str(e)}) from e
	return Json(result)


def save(request):
	replies.save_draft(_reply(request), request.input("text") or "")
	return Json({"ok": True})


def skip(request):
	replies.set_status(_reply(request), replies.SKIPPED)
	return Json({"ok": True})


def restore(request):
	replies.set_status(_reply(request), replies.TO_ANSWER)
	return Json({"ok": True})


def redraft(request):
	from frappe_social_media.ai import replies as ai_replies

	if not ai_replies.is_enabled():
		raise ValidationError({"instruction": "Turn on AI in Frappe to draft answers."})
	name = _reply(request)
	instruction = (request.input("instruction") or "").strip()[:INSTRUCTION_LIMIT] or None
	ai_replies.enqueue_drafts([name], instruction)
	return Json({"ok": True})


def settings(request):
	replies.set_auto_draft(bool(request.input("auto")))
	return Json({"auto": replies.auto_draft()})
