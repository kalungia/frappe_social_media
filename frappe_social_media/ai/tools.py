# Copyright (c) 2026, Abraham Kalungi
# License: AGPL-3.0. See license.txt

import hashlib
import json
from typing import Annotated, Literal

import frappe
from frappe import _
from frappe.flow import ToolContext, tool
from frappe.utils import cint, get_url
from pydantic import BaseModel, Field

from frappe_social_media.ai import brand_kit
from frappe_social_media.core import models
from frappe_social_media.core.permissions import check_app_permission
from frappe_social_media.core.publishing import format_body
from frappe_social_media.core.resources import ACCOUNT_FIELDS, account_resource, media_type
from frappe_social_media.core.util import str_limit
from frappe_social_media.inertia.routes import PREFIX

Section = Literal["voice", "look", "memory"]


class AccountText(BaseModel):
	account_id: int
	text: str


class BrandColor(BaseModel):
	hex: str = Field(description="#RRGGBB")
	role: Literal["primary", "secondary", "accent", "dark", "light"]
	name: str | None = None


class Question(BaseModel):
	question: str
	options: list[str] = Field(description="2-4 short choices")
	multiple: bool = Field(False, description="Several choices allowed")


ANSWER_KEY = "social_ai_answer"
ANSWER_SECONDS = 600
MEDIA_LIMIT = 20
STOCK_KEY = "social_ai_stock"
STOCK_SECONDS = 60 * 60
STOCK_LIMIT = 10
BATCH_LIMIT = 20
STOCK_OFF = "Unsplash is not set up. Tell the user to add the Access Key in Admin › Services › Unsplash."


@tool
def list_accounts(*, ctx: ToolContext) -> str:
	"""The connected accounts: id, network, name, username, character limit."""
	check_app_permission()
	rows = frappe.get_all("Social Account", fields=ACCOUNT_FIELDS, order_by="creation asc")
	if not rows:
		return "No accounts are connected."
	lines = []
	for row in rows:
		account = account_resource(row)
		limit = account["post_configs"]["text_char_limit"]["max"]["default"]
		handle = f" @{account['username']}" if account["username"] else ""
		state = "" if account["authorized"] else " (needs reconnecting)"
		lines.append(
			f"{account['id']} {account['provider_name']} · {account['name']}{handle} · max {limit}{state}"
		)
	return "\n".join(lines)


@tool
def list_labels(*, ctx: ToolContext) -> str:
	"""The post labels, comma-separated, to tag drafts with."""
	check_app_permission()
	names = frappe.get_all("Social Tag", order_by="tag_name asc", pluck="tag_name")
	return ", ".join(names) if names else "No labels."


@tool
def get_brand_kit(
	sections: Annotated[list[Section] | None, "Default: voice"] = None, *, ctx: ToolContext
) -> str:
	"""The business's brand kit, by section, as plain-text notes."""
	check_app_permission()
	asked = list(sections or ["voice"])
	if "voice" in asked:
		asked.append("posts")
	return brand_kit.digest(asked)


@tool
def create_draft(
	text: Annotated[str, "Main post text, plain"],
	account_ids: list[int],
	versions: Annotated[list[AccountText] | None, "Different text for some accounts"] = None,
	media_ids: Annotated[list[int] | None, "Media library ids to attach"] = None,
	labels: Annotated[list[str] | None, "Label names from list_labels"] = None,
	*,
	ctx: ToolContext,
) -> str:
	"""Save a new draft post. Never publishes."""
	check_app_permission()
	ids = _account_ids(account_ids)
	post = models.create_post(
		ids, _versions(text, versions, ids, media_ids or []), tags=_label_ids(labels), ai_session=ctx.session_id
	)
	return _saved(post, len(ids))


@tool
def update_draft(
	post_id: str,
	text: Annotated[str | None, "New main text; omit to keep"] = None,
	account_ids: Annotated[list[int] | None, "Omit to keep"] = None,
	versions: Annotated[list[AccountText] | None, "Replaces per-account texts; omit to keep"] = None,
	labels: Annotated[list[str] | None, "Label names; replaces them; omit to keep"] = None,
	*,
	ctx: ToolContext,
) -> str:
	"""Change a draft's text, accounts, per-account texts or labels."""
	check_app_permission()
	post = _draft(post_id)
	ids = (
		_account_ids(account_ids) if account_ids is not None else [cint(row.account) for row in post.accounts]
	)
	current = [_stored_version(row) for row in post.versions]
	original = next((v for v in current if v["is_original"]), None) or _version(0, "", [], True)
	if text is not None:
		original = {**original, "content": [{**original["content"][0], "body": text_to_body(text)}]}
	if versions is None:
		others = [v for v in current if not v["is_original"] and v["account_id"] in ids]
	else:
		others = _account_versions(versions, ids, original["content"][0].get("media"))
	tags = _label_ids(labels) if labels is not None else None
	models.update_post(post, ids, [original, *others], tags=tags, scheduled_at=post.scheduled_at)
	if not post.ai_session:
		post.db_set("ai_session", ctx.session_id)
	return _saved(post, len(ids))


@tool
def get_draft(post_id: str, *, ctx: ToolContext) -> str:
	"""A draft's current text, as the user may have edited it."""
	check_app_permission()
	post = _draft(post_id)
	labels = frappe.get_all(
		"Social Tag", filters={"name": ["in", [row.tag for row in post.tags] or [""]]}, pluck="tag_name"
	)
	lines = [
		f"Draft {post.name} · accounts: {', '.join(str(row.account) for row in post.accounts) or 'none'}"
		+ (f" · labels: {', '.join(labels)}" if labels else "")
	]
	for row in post.versions:
		version = _stored_version(row)
		label = "Main" if version["is_original"] else f"Account {version['account_id']}"
		media = sum(len(item.get("media") or []) for item in version["content"])
		lines.append(
			f"{label}: {format_body(version['content'][0]['body'])}" + (f" [{media} media]" if media else "")
		)
	return "\n".join(lines)


@tool
def list_recent_posts(limit: Annotated[int, "At most 10"] = 5, *, ctx: ToolContext) -> str:
	"""The latest posts, to avoid repeating them."""
	check_app_permission()
	names = frappe.get_all(
		"Social Post", order_by="creation desc", limit=max(1, min(cint(limit), 10)), pluck="name"
	)
	if not names:
		return "No posts yet."
	lines = []
	for name in names:
		post = frappe.get_doc("Social Post", name)
		original = next((row for row in post.versions if row.is_original), None)
		body = format_body(_stored_version(original)["content"][0]["body"]) if original else ""
		lines.append(f"{name} · {post.status} · {str_limit(' '.join(body.split()), 90)}")
	return "\n".join(lines)


Category = Literal["Spelling and words", "Formatting", "Images", "Design", "Other"]


@tool
def remember(
	rule: Annotated[str, "One short, clear rule in the brand's words"],
	category: Category = "Other",
	*,
	ctx: ToolContext,
) -> str:
	"""Save a lasting rule about the business to the brand kit; it replaces a rule about the same thing."""
	check_app_permission()
	_text, result = brand_kit.add_fact(rule, source="AI", category=category)
	models.refetch()
	return {"added": "Saved.", "updated": "Updated the existing rule.", "known": "Already known."}[result]


@tool
def update_brand_kit(
	section: Literal["voice", "look"],
	values: Annotated[dict[str, str], "Field: new text. See get_brand_kit for the fields"],
	*,
	ctx: ToolContext,
) -> str:
	"""Change the brand kit's text fields. Voice: business_name, tagline, what_you_do, audience, tone, dos,
	donts, hashtags, website, call_to_action, language, post_style, reply_style. Look: heading_font,
	body_font, font_note."""
	check_app_permission()
	changed = brand_kit.update_fields(section, values)
	models.refetch()
	return f"Updated {section}: {', '.join(changed)}" if changed else "Nothing changed."


@tool
def set_brand_colors(
	colors: Annotated[list[BrandColor], "The brand's colours, each with its role"],
	*,
	ctx: ToolContext,
) -> str:
	"""Save the brand's colours to the brand kit, replacing the ones there. Graphics use them as brand.*."""
	check_app_permission()
	changed = brand_kit.set_colors([color.model_dump() for color in colors])
	models.refetch()
	return f"Brand colours: {changed}"


def _question_prompt(args: dict) -> str:
	return " ".join(str(q.get("question") or "") for q in args.get("questions") or [] if isinstance(q, dict))


@tool(requires_confirmation=True, confirm_prompt=_question_prompt, needs_user=True)
def ask_user(questions: Annotated[list[Question], "1-3 questions"], *, ctx: ToolContext) -> str:
	"""Ask the user multiple-choice questions, shown as buttons; they may type another answer."""
	check_app_permission()
	answers = _take_answers(ctx.session_id, asked_questions(questions))
	if answers is None:
		frappe.throw(_("The questions could not be shown. Ask in a message instead."))
	if not any(answers):
		return "The user skipped the questions. Use your best judgement."
	return "\n".join(
		f"{question.question} → {answer or 'skipped'}" for question, answer in zip(questions, answers)
	)


def asked_questions(questions) -> list[dict]:
	return [Question.model_validate(q).model_dump() for q in questions or []]


def answer_key(session: str, asked) -> str:
	digest = hashlib.sha1(json.dumps(asked, sort_keys=True, default=str).encode()).hexdigest()[:16]
	return f"{ANSWER_KEY}:{session}:{digest}"


def _take_answers(session: str, asked):
	key = answer_key(session, asked)
	answers = frappe.cache.get_value(key)
	frappe.cache.delete_value(key)
	return answers


def _schedule_prompt(args: dict) -> str:
	return f"Schedule draft {args.get('post_id')} for {args.get('time')}?"


@tool(requires_confirmation=True, confirm_prompt=_schedule_prompt, needs_user=True)
def offer_schedule(
	post_id: str, time: Annotated[str, "Local time, YYYY-MM-DD HH:MM"], *, ctx: ToolContext
) -> str:
	"""Offer the user a time to post a draft, as buttons. They schedule it themselves; you cannot."""
	check_app_permission()
	_draft(post_id)
	answers = _take_answers(ctx.session_id, {"post_id": post_id, "time": time})
	if not answers:
		frappe.throw(_("The offer could not be shown. Ask in a message instead."))
	return answers[0]


@tool
def next_open_time(*, ctx: ToolContext) -> str:
	"""The next posting time (from the posting-times settings) that no post takes, local time."""
	check_app_permission()
	slot = open_slot()
	return slot.strftime("%Y-%m-%d %H:%M (%A)") if slot else "No open time in the next four weeks."


def open_slot():
	from frappe_social_media.core.posting_times import next_open_slot

	return next_open_slot()


@tool
def list_media(
	query: Annotated[str | None, "Words in the name"] = None,
	limit: Annotated[int, "At most 20"] = 10,
	*,
	ctx: ToolContext,
) -> str:
	"""The media library, newest first: id, type, name, and its brand kit role if any."""
	check_app_permission()
	filters = {"media_name": ["like", f"%{query.strip()}%"]} if query and query.strip() else {}
	rows = frappe.get_all(
		"Social Media Asset",
		filters=filters,
		fields=["name", "media_name", "mime_type", "source_media", "design_spec"],
		order_by="creation desc",
		limit=max(1, min(cint(limit) or 10, MEDIA_LIMIT)),
	)
	if not rows:
		return "No media found."
	roles = brand_kit.media_roles()
	return "\n".join(
		f"{row.name} {media_type(row.mime_type)} · {row.media_name}"
		+ (f" · brand {roles[str(row.name)]}" if str(row.name) in roles else "")
		+ (" · graphic" if '"graphic"' in (row.design_spec or "") else f" · edit of {row.source_media}" if row.source_media else "")
		for row in rows
	)


@tool
def attach_media_to_draft(
	post_id: str,
	media_ids: Annotated[list[int], "In display order"],
	account_id: Annotated[int | None, "Only this account's version; omit for all"] = None,
	replace: Annotated[bool, "Set exactly these, in this order (to reorder)"] = False,
	*,
	ctx: ToolContext,
) -> str:
	"""Add media library items to a draft."""
	check_app_permission()
	ids = _media_ids(media_ids)
	if not ids:
		frappe.throw(_("Unknown media ids. Call list_media."))
	added = [str(i) for i in ids]
	return _change_media(
		post_id,
		account_id,
		lambda media: added if replace else [*media, *(i for i in added if i not in media)],
	)


def _stock_key(photo_id: str) -> str:
	return f"{STOCK_KEY}:{photo_id}"


@tool
def search_stock_photos(
	query: Annotated[str, "A few English words for what the photo shows"],
	limit: Annotated[int, "At most 10"] = 6,
	*,
	ctx: ToolContext,
) -> str:
	"""Search Unsplash stock photos. Returns photo ids with what each shows; save one with add_stock_photos."""
	from frappe_social_media.core.controllers import media as media_controller
	from frappe_social_media.core.services import ServiceManager

	check_app_permission()
	client_id = ServiceManager.get("unsplash", "configuration.client_id")
	if not client_id:
		return STOCK_OFF
	try:
		items = media_controller.search_unsplash(
			client_id, (query or "").strip(), per_page=max(1, min(cint(limit) or 6, STOCK_LIMIT))
		)
	except media_controller.ExternalMediaError as error:
		return str(error)
	if not items:
		return "No photos found. Try other words."
	lines = []
	for item in items:
		about = str_limit(item.get("alt_description") or item.get("description") or "photo", 90)
		author = (item.get("user") or {}).get("name") or "Unsplash"
		frappe.cache.set_value(_stock_key(item["id"]), {
			"url": item["urls"]["regular"],
			"download_location": (item.get("links") or {}).get("download_location"),
			"name": f"{about} by {author} (Unsplash)",
		}, expires_in_sec=STOCK_SECONDS)
		lines.append(f"{item['id']} · {about} · by {author}")
	return "\n".join(lines)


@tool
def add_stock_photos(
	photo_ids: Annotated[list[str], "Ids from search_stock_photos"],
	post_id: Annotated[str | None, "A draft to put them on"] = None,
	*,
	ctx: ToolContext,
) -> str:
	"""Save Unsplash photos to the media library, and put them on a draft when post_id is given."""
	from frappe_social_media.core.controllers import media as media_controller

	check_app_permission()
	saved, missing = [], []
	for photo_id in photo_ids or []:
		photo = frappe.cache.get_value(_stock_key(str(photo_id)))
		if not photo:
			missing.append(str(photo_id))
			continue
		try:
			doc = media_controller.save_media(media_controller.download_media(photo["url"]), photo["name"])
		except Exception:
			frappe.log_error(title="Social Media: saving a stock photo failed")
			missing.append(str(photo_id))
			continue
		if photo.get("download_location"):
			media_controller._download_action_stock({"download_data": {"download_location": photo["download_location"]}})
		saved.append(doc.name)
	if not saved:
		return f"Could not save {', '.join(missing) or 'any photo'}. Search again, then use the new ids."
	note = f" Not saved: {', '.join(missing)}." if missing else ""
	if post_id:
		return _change_media(post_id, None, lambda media: [*media, *(str(i) for i in saved if str(i) not in media)]) + note
	return f"Saved to the media library as {', '.join(str(i) for i in saved)}.{note}"


@tool
def remove_media_from_draft(
	post_id: str,
	media_ids: list[int],
	account_id: Annotated[int | None, "Only this account's version; omit for all"] = None,
	*,
	ctx: ToolContext,
) -> str:
	"""Take media off a draft. The media stays in the library."""
	check_app_permission()
	removed = {str(cint(i)) for i in media_ids}
	return _change_media(post_id, account_id, lambda media: [i for i in media if i not in removed])


def _design_error(error) -> None:
	frappe.throw(str(error), title=_("Fix the design"))


def _on_draft(post_id: str | None, old: str | None, new: list) -> str:
	if not post_id:
		return ""
	added = [str(i) for i in new]

	def swap(media):
		if old and old in media:
			at = media.index(old)
			return [*media[:at], *added, *(m for m in media[at + 1 :] if m not in added)]
		return [*media, *(i for i in added if i not in media)]

	return "\n" + _change_media(post_id, None, swap)


def _graphic_line(doc, size, report, warnings) -> str:
	line = f"Media {doc.name} · {size[0]}x{size[1]}" + (f" · {'; '.join(report)}" if report else "")
	return line + (f"\nCheck: {'; '.join(warnings)}" if warnings else "")


@tool
def make_graphic(
	spec: Annotated[dict, "Design spec: size, background, layers (see the social-graphics skill)"],
	post_id: Annotated[str | None, "A draft to put it on"] = None,
	name: Annotated[str | None, "Media library name"] = None,
	*,
	ctx: ToolContext,
) -> str:
	"""Render a social graphic from a design spec into a new media library image."""
	from frappe_social_media.core import graphics

	check_app_permission()
	try:
		doc, size, report, warnings = graphics.make(spec, name)
	except graphics.SpecError as error:
		_design_error(error)
	return _graphic_line(doc, size, report, warnings) + _on_draft(post_id, None, [doc.name])


@tool
def edit_graphic(
	media_id: int,
	changes: Annotated[dict, "Only what changes: {layers: [{id, ...}], background, size, order}. remove: true drops a layer"],
	post_id: Annotated[str | None, "A draft to swap it on"] = None,
	replace_on_draft: Annotated[bool, "Swap the old graphic for the new one on the draft"] = True,
	*,
	ctx: ToolContext,
) -> str:
	"""Change a graphic made with make_graphic; saves a new image, the old one stays."""
	from frappe_social_media.core import graphics

	check_app_permission()
	design = graphics.stored(media_id) if frappe.db.exists("Social Media Asset", cint(media_id)) else {}
	if design.get("kind") != "graphic":
		frappe.throw(_("Media {0} is not a graphic made here. Use edit_photo, or make_graphic with it as the background.").format(media_id))
	try:
		spec = graphics.apply_changes(design["spec"], changes)
		name = frappe.db.get_value("Social Media Asset", cint(media_id), "media_name").rsplit(".", 1)[0]
		doc, size, report, warnings = graphics.make(spec, name)
	except graphics.SpecError as error:
		_design_error(error)
	old = str(cint(media_id)) if replace_on_draft else None
	return _graphic_line(doc, size, report, warnings) + _on_draft(post_id, old, [doc.name])


@tool
def get_graphic(media_id: int, *, ctx: ToolContext) -> str:
	"""A media item's design spec, edit history, size and photo colors, to edit it."""
	from frappe_social_media.core import graphics, photo

	check_app_permission()
	try:
		media_id = graphics.resolve_media(media_id)
		design = graphics.stored(media_id)
		if design.get("kind") == "graphic":
			return f"Graphic {media_id}: {graphics.compact(design['spec'])}"
		image = graphics.load_image(media_id)
	except graphics.SpecError as error:
		_design_error(error)
	colors = ", ".join(f"{key} {value}" for key, value in photo.photo_colors(image).items())
	line = f"Photo {media_id} · {image.width}x{image.height} · colors: {colors}"
	if design.get("kind") == "photo":
		line += f"\nEdited from {design.get('source')} with: {graphics.compact(design.get('operations') or [])}"
	return line


@tool
def edit_photo(
	media_id: int,
	operations: Annotated[list[dict], "In order, like [{op: auto_enhance}, {op: crop, size: portrait}]"],
	post_id: Annotated[str | None, "A draft to swap it on"] = None,
	from_original: Annotated[bool, "Start again from the original instead of adding to earlier edits"] = False,
	*,
	ctx: ToolContext,
) -> str:
	"""Edit a photo (crop, light, color, looks, cleanup, cutout, logo). Saves a new image; the original stays."""
	from frappe_social_media.core import graphics

	check_app_permission()
	try:
		doc, before, after, notes = graphics.edit(media_id, operations, from_original)
	except graphics.SpecError as error:
		_design_error(error)
	line = f"Media {doc.name} · {after[0]}x{after[1]} (was {before[0]}x{before[1]})" + (f" · {'; '.join(notes)}" if notes else "")
	return line + _on_draft(post_id, str(cint(media_id)), [doc.name])


@tool
def edit_photos(
	media_ids: Annotated[list[int], "2-20 photos to give one look"],
	operations: Annotated[list[dict], "The same edits for every photo"],
	post_id: Annotated[str | None, "A draft to swap them on"] = None,
	*,
	ctx: ToolContext,
) -> str:
	"""Apply the same edits to several photos so they look like one set. Originals stay."""
	from frappe_social_media.core import graphics

	check_app_permission()
	ids = list(dict.fromkeys(cint(i) for i in media_ids or [] if cint(i)))[:BATCH_LIMIT]
	if not ids:
		frappe.throw(_("Give the media ids to edit."))
	lines, failed, swaps = [], [], []
	for media_id in ids:
		try:
			doc, _before, after, _notes = graphics.edit(media_id, operations)
		except graphics.SpecError as error:
			if not lines and media_id == ids[0]:
				_design_error(error)
			failed.append(f"{media_id} ({error})")
			continue
		lines.append(f"Media {doc.name} · {after[0]}x{after[1]} (from {media_id})")
		swaps.append((str(media_id), str(doc.name)))
	if failed:
		lines.append(f"Not edited: {'; '.join(failed)}")
	if post_id and swaps:
		mapping = dict(swaps)
		lines.append(_change_media(post_id, None, lambda media: [mapping.get(m, m) for m in media] + [n for o, n in swaps if o not in media and n not in media]))
	return "\n".join(lines)


@tool
def read_image_text(media_id: int, *, ctx: ToolContext) -> str:
	"""Read every line of text in an image with its number, place, color, weight and alignment, plus the main colors. Use before rewrite_image."""
	from frappe_social_media.core import graphics, rewrite

	check_app_permission()
	try:
		return rewrite.describe(graphics.resolve_media(media_id))
	except graphics.SpecError as error:
		_design_error(error)


@tool
def rewrite_image(
	media_id: int,
	lines: Annotated[
		list[dict] | None,
		"Per line: {line: 3, text: 'new words'}; text '' removes it; optional weight, color, align, font, width, box. "
		"New text: {box: [x,y,w,h], text, like: 3}",
	] = None,
	recolor: Annotated[list[dict] | None, "Swap colors: [{from: '#FFC93C', to: 'brand.primary'}]"] = None,
	logo: Annotated[dict | None, "Put the brand logo where the old logo or name was: {line: 1} or {box: [x,y,w,h]}"] = None,
	name: str | None = None,
	post_id: Annotated[str | None, "A draft to put it on"] = None,
	*,
	ctx: ToolContext,
) -> str:
	"""Edit an image in place: replace its text with the user's words in the same spot, size and color, swap its colors to the brand and put in the logo. Keeps the layout exactly. Calling it on its own result changes only what you pass."""
	from frappe_social_media.core import graphics, rewrite

	check_app_permission()
	try:
		doc, size, report, warnings = rewrite.rewrite(media_id, lines, recolor, logo, name)
	except graphics.SpecError as error:
		_design_error(error)
	out = f"Media {doc.name} · {size[0]}x{size[1]}\nDone: " + "; ".join(report)
	if warnings:
		out += "\nCheck: " + "\n".join(warnings)
	return out + _on_draft(post_id, None, [doc.name])


def text_to_body(text: str) -> str:
	lines = str(text or "").strip().replace("\r\n", "\n").split("\n")
	return "".join(
		f"<div>{frappe.utils.escape_html(line)}</div>" if line.strip() else "<div></div>" for line in lines
	)


def _version(account_id: int, text: str, media: list, is_original: bool = False) -> dict:
	return {
		"account_id": account_id,
		"is_original": is_original,
		"content": [{"body": text_to_body(text), "media": [str(cint(m)) for m in media]}],
		"options": {},
	}


def _versions(text: str, versions, ids: list[int], media: list) -> list[dict]:
	return [_version(0, text, _media_ids(media), True), *_account_versions(versions, ids, media)]


def _account_versions(versions, ids: list[int], media: list | None = None) -> list[dict]:
	result = []
	for item in versions or []:
		account_id = cint(item.account_id)
		if account_id in ids and account_id not in [v["account_id"] for v in result]:
			result.append(_version(account_id, item.text, _media_ids(media or [])))
	return result


def _stored_version(row) -> dict:
	content = frappe.parse_json(row.content) if row.content else []
	if not content:
		content = [{"body": "", "media": []}]
	options = content[0].pop("options", {}) if isinstance(content[0], dict) else {}
	return {
		"account_id": cint(row.account_id),
		"is_original": bool(row.is_original),
		"content": content,
		"options": options,
	}


def _account_ids(account_ids) -> list[int]:
	ids = list(dict.fromkeys(cint(i) for i in account_ids or []))
	found = (
		set(frappe.get_all("Social Account", filters={"name": ["in", ids]}, pluck="name")) if ids else set()
	)
	missing = [i for i in ids if i not in found]
	if missing:
		frappe.throw(_("Unknown account ids: {0}. Call list_accounts.").format(", ".join(map(str, missing))))
	if not ids:
		frappe.throw(_("Choose at least one account."))
	return ids


def _label_ids(labels) -> list[int]:
	if not labels:
		return []
	by_name = {
		row.tag_name.strip().lower(): cint(row.name)
		for row in frappe.get_all("Social Tag", fields=["name", "tag_name"])
	}
	wanted = [str(label).strip() for label in labels if str(label).strip()]
	missing = [label for label in wanted if label.lower() not in by_name]
	if missing:
		frappe.throw(_("Unknown labels: {0}. Call list_labels.").format(", ".join(missing)))
	return list(dict.fromkeys(by_name[label.lower()] for label in wanted))


def _media_ids(media: list) -> list[int]:
	ids = [cint(m) for m in media if cint(m)]
	found = (
		set(frappe.get_all("Social Media Asset", filters={"name": ["in", ids]}, pluck="name"))
		if ids
		else set()
	)
	return [i for i in ids if i in found]


def _draft(post_id: str):
	if not post_id or not frappe.db.exists("Social Post", post_id):
		frappe.throw(_("No post {0}.").format(post_id))
	post = frappe.get_doc("Social Post", post_id)
	if models.editable_errors(post) or post.status != models.DRAFT:
		frappe.throw(
			_("Post {0} is {1}, so only drafts can be changed here.").format(post.name, post.status.lower())
		)
	return post


def _change_media(post_id: str, account_id: int | None, change) -> str:
	post = _draft(post_id)
	ids = [cint(row.account) for row in post.accounts]
	versions = [_stored_version(row) for row in post.versions]
	original = next((v for v in versions if v["is_original"]), None)
	if not original:
		original = _version(0, "", [], True)
		versions.insert(0, original)
	if account_id:
		account_id = cint(account_id)
		if account_id not in ids:
			frappe.throw(_("Account {0} is not on draft {1}.").format(account_id, post.name))
		target = next((v for v in versions if v["account_id"] == account_id and not v["is_original"]), None)
		if not target:
			target = {**original, "account_id": account_id, "is_original": False}
			target["content"] = [dict(item) for item in original["content"]]
			versions.append(target)
		targets = [target]
	else:
		targets = versions
	for version in targets:
		first = version["content"][0]
		first["media"] = change([str(m) for m in first.get("media") or []])
	models.update_post(post, ids, versions, scheduled_at=post.scheduled_at)
	where = f"account {account_id}" if account_id else "all versions"
	return f"Draft {post.name} media ({where}): {', '.join(targets[0]['content'][0]['media']) or 'none'}"


def _saved(post, count: int) -> str:
	accounts = "account" if count == 1 else "accounts"
	return f"Draft {post.name} saved for {count} {accounts}: {get_url(f'/{PREFIX}/posts/{post.name}')}"
