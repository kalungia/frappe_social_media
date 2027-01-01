# Copyright (c) 2026, Abraham Kalungi
# License: AGPL-3.0. See license.txt

import frappe
from frappe.utils import cint

from frappe_social_media.ai import brand_kit, chat
from frappe_social_media.core import models
from frappe_social_media.core.resources import (
	MEDIA_FIELDS,
	all_accounts,
	all_tags,
	media_resource,
	single_post,
)
from frappe_social_media.inertia import Json, NoContent, Page, ValidationError

MEDIA_IDS_LIMIT = 50


def start(request):
	prompt = _message(request, "prompt", "Say what you want to post.")
	try:
		session = chat.start(
			prompt,
			accounts=request.input("accounts", []),
			media=request.input("media", []),
			post=request.input("post"),
			page=request.input("page"),
		)
	except frappe.PermissionError:
		raise
	except frappe.ValidationError as e:
		raise ValidationError({"prompt": _plain(e, "The AI could not start.")}) from e
	return Json({"session": session})


def send(request):
	media = request.input("media", [])
	message = _message(request, "message", "Write a message first.", required=not media)
	try:
		run = chat.send(
			request.route("session"),
			message,
			media=media,
			post=request.input("post"),
			accounts=request.input("accounts", []),
		)
	except frappe.PermissionError:
		raise
	except frappe.ValidationError as e:
		raise ValidationError({"message": _plain(e, "The message could not be sent.")}) from e
	return Json(run)


def rewind(request):
	try:
		chat.rewind(request.route("session"), request.input("target_seq"))
	except frappe.PermissionError:
		raise
	except frappe.ValidationError as e:
		raise ValidationError({"message": _plain(e, "The last message could not be sent again.")}) from e
	return NoContent()


def _plain(error, fallback: str) -> str:
	return chat.friendly_error(error) or str(error) or fallback


def answer(request):
	try:
		chat.answer(request.route("session"), request.input("answers") or {})
	except frappe.PermissionError:
		raise
	except frappe.ValidationError as e:
		raise ValidationError({"answers": _plain(e, "The answer could not be sent.")}) from e
	return NoContent()


def chats(request):
	return Json({"chats": chat.chats(request.input("query"))})


def chats_page(request):
	chat.check_enabled()
	return Page("Chats/Index", {"chats": chat.chats()[:10]})


def chat_page(request):
	chat.check_enabled()
	session = request.route("session")
	return Page(
		"Chats/Show",
		{
			"session": session,
			"title": chat.title(session),
			"drafts": chat.drafts(session),
			"post": request.input("post"),
		},
	)


def drafts(request):
	return Json({"drafts": chat.drafts(request.route("session"))})


def duplicate(request):
	chat.check_enabled()
	source = models.get_post(request.route("post"))
	versions = []
	for row in source.versions:
		content = frappe.parse_json(row.content) or [{"body": "", "media": []}]
		options = content[0].pop("options", {}) if isinstance(content[0], dict) else {}
		versions.append(
			{"account_id": row.account_id, "is_original": row.is_original, "content": content, "options": options}
		)
	post = models.create_post(
		[row.account for row in source.accounts],
		versions,
		tags=[row.tag for row in source.tags],
		ai_session=source.ai_session,
	)
	return Json({"post": post.name})


def next_time(request):
	from frappe_social_media.core import posting_times

	chat.check_enabled()
	slot = posting_times.next_open_slot()
	return Json(posting_times.slot_payload(slot) if slot else {"date": None, "time": None})


def starters(request):
	return Json({"starters": chat.starters()})


def delete_chat(request):
	chat.delete_chat(request.route("session"))
	return NoContent()


def session_post(request):
	return Json({"post": chat.session_post(request.route("session"))})


def draft(request):
	chat.check_enabled()
	post = models.get_post(request.route("post"))
	return Json({"post": single_post(post.name, request.route_name), "tags": all_tags(), "accounts": all_accounts("asc")})


def media(request):
	chat.check_enabled()
	ids = request.input("ids") or []
	if isinstance(ids, str):
		ids = ids.split(",")
	ids = [str(cint(i)) for i in ids[:MEDIA_IDS_LIMIT] if cint(i)]
	return Json({"media": _media(ids)})


def brand_media(request):
	chat.check_enabled()
	roles = brand_kit.media_roles()
	return Json({"media": _media(list(roles), roles)})


def _media(ids: list[str], roles: dict | None = None) -> list[dict]:
	if not ids:
		return []
	rows = {
		str(row["name"]): row
		for row in frappe.get_all("Social Media Asset", filters={"name": ["in", ids]}, fields=MEDIA_FIELDS)
	}
	return [
		media_resource(rows[i], {"role": (roles or {}).get(i)} if roles else None) for i in ids if i in rows
	]


def _message(request, field: str, required_message: str, required: bool = True) -> str:
	text = request.input(field) or ""
	if not isinstance(text, str):
		raise ValidationError({field: "Write a message first."})
	text = text.strip()
	if required and not text:
		raise ValidationError({field: required_message})
	if len(text) > chat.MESSAGE_LIMIT:
		raise ValidationError({field: f"Keep it under {chat.MESSAGE_LIMIT} characters."})
	return text
