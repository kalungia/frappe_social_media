# Copyright (c) 2026, Abraham Kalungi
# License: AGPL-3.0. See license.txt

import frappe
from frappe.utils import cint, validate_url

from frappe_social_media.ai import brand_kit
from frappe_social_media.core import util
from frappe_social_media.core.resources import media_map, media_resource
from frappe_social_media.inertia import Back, Json, Page, ValidationError

DOCTYPE = brand_kit.DOCTYPE

VOICE = (
	"business_name",
	"tagline",
	"what_you_do",
	"audience",
	"tone",
	"dos",
	"donts",
	"hashtags",
	"website",
	"call_to_action",
	"language",
)
FONTS = ("heading_font", "body_font", "font_note")
STYLES = brand_kit.STYLE_FIELDS
CHOICES = {
	"photo_source": ("Only your photos", "Your photos and stock", "Stock"),
	"logo_on_posts": ("Always", "Sometimes", "Never"),
}
IMAGE_TABLES = ("backgrounds", "inspirations")
LOGOS = ("logo_primary", "logo_reversed")


def index(request):
	return Page("BrandKit", {"kit": kit_props(), "tab": request.input("tab", "look")})


def kit_props() -> dict:
	kit = frappe.get_doc(DOCTYPE)
	media_ids = [kit.get(field) for field in LOGOS if kit.get(field)]
	media_ids += [row.media for table in IMAGE_TABLES for row in kit.get(table)]
	media = media_map(media_ids)

	def resource(name):
		return media_resource(media[str(name)]) if name and str(name) in media else None

	return {
		**{field: kit.get(field) or "" for field in (*VOICE, *FONTS, *STYLES)},
		"changes": {
			field: util.diff_for_humans(change.get("at")) if change.get("at") else ""
			for field, change in brand_kit.ai_changes(kit).items()
		},
		"learning": _learning(),
		**{field: kit.get(field) or "" for field in CHOICES},
		**{field: resource(kit.get(field)) for field in LOGOS},
		**{
			table: [m for m in (resource(row.media) for row in kit.get(table)) if m] for table in IMAGE_TABLES
		},
		"colors": [
			{"name": row.color_name or "", "hex": row.hex, "role": row.role or ""} for row in kit.colors
		],
		"memory": [
			{
				"id": row.name,
				"fact": row.fact,
				"category": brand_kit.category_of(row.category),
				"source": row.source,
				"added": util.diff_for_humans(row.added_on),
			}
			for row in kit.memory
		],
		"categories": list(brand_kit.CATEGORIES),
		"choices": {field: list(options) for field, options in CHOICES.items()},
	}


def update(request):
	section = request.input("section")
	kit = frappe.get_doc(DOCTYPE)
	data = request.input("data") or {}
	if section == "voice":
		before = {field: kit.get(field) or "" for field in VOICE}
		_set_text(kit, data, VOICE)
		brand_kit.forget_changes(kit, [f for f in VOICE if (kit.get(f) or "") != before[f]])
	elif section == "style":
		fields = [f for f in STYLES if f in data]
		if not fields:
			raise ValidationError({"section": "Unknown section."})
		_set_text(kit, data, fields, multiline=True)
		brand_kit.forget_changes(kit, fields)
	elif section == "fonts":
		_set_text(kit, data, FONTS)
	elif section == "photos":
		for field, options in CHOICES.items():
			if data.get(field) not in options:
				raise ValidationError({field: "Pick one of the options."})
			kit.set(field, data[field])
	elif section == "logos":
		for field in LOGOS:
			kit.set(field, _media_id(data.get(field)))
	elif section in IMAGE_TABLES:
		ids = [_media_id(m) for m in data.get(section) or []]
		kit.set(section, [{"media": m} for m in ids if m])
	elif section == "colors":
		kit.set("colors", [_color(row, i) for i, row in enumerate(data.get("colors") or [])])
	else:
		raise ValidationError({"section": "Unknown section."})
	kit.save(ignore_permissions=True)
	return Back()


def _rule(request) -> tuple[str, str]:
	fact = " ".join(str(request.input("fact") or "").split())
	if not fact:
		raise ValidationError({"fact": "Write the rule first."})
	if len(fact) > brand_kit.FACT_LIMIT:
		raise ValidationError({"fact": f"Keep it under {brand_kit.FACT_LIMIT} characters."})
	category = request.input("category") or brand_kit.DEFAULT_CATEGORY
	if category not in brand_kit.CATEGORIES:
		raise ValidationError({"category": "Pick one of the categories."})
	return fact, category


def store_fact(request):
	fact, category = _rule(request)
	_text, result = brand_kit.add_fact(fact, source="User", category=category)
	if result == "known":
		raise ValidationError({"fact": "That rule is already there."})
	return Back()


def update_fact(request):
	fact, category = _rule(request)
	kit = frappe.get_doc(DOCTYPE)
	row = next((row for row in kit.memory if row.name == request.route("fact")), None)
	if not row:
		raise ValidationError({"fact": "That rule is gone. Reload the page."})
	row.update({"fact": fact, "category": category})
	kit.save(ignore_permissions=True)
	return Back()


def destroy_fact(request):
	kit = frappe.get_doc(DOCTYPE)
	kit.set("memory", [row for row in kit.memory if row.name != request.route("fact")])
	kit.save(ignore_permissions=True)
	return Back()


def undo(request):
	field = request.input("field")
	if field not in (*VOICE, *STYLES) or not brand_kit.undo_change(field):
		raise ValidationError({"field": "There is nothing to undo there."})
	return Back()


def learn(request):
	from frappe_social_media.ai import style

	channel = request.input("channel")
	try:
		value = style.learn(channel)
	except frappe.PermissionError as e:
		raise ValidationError({"channel": "Turn on AI to learn your style."}) from e
	except frappe.ValidationError as e:
		raise ValidationError({"channel": str(e) or "The AI could not start."}) from e
	return Json(value)


def learn_status(request):
	from frappe_social_media.ai import style

	value = style.status(request.route("channel"))
	return Json({"status": value.get("status"), "error": value.get("error")})


def _learning() -> dict:
	from frappe_social_media.ai import chat, style

	enabled = chat.is_enabled() and chat.can_chat()
	return {
		"enabled": enabled,
		"posts": len(style.samples("posts")),
		"replies": len(style.samples("replies")),
	}


def _set_text(kit, data: dict, fields, multiline: bool = False):
	errors = {}
	for field in fields:
		value = str(data.get(field) or "").strip()
		if multiline:
			value = brand_kit.tidy_note(value)
		if len(value) > 1000:
			errors[field] = "Keep it under 1000 characters."
		kit.set(field, value)
	if kit.get("website") and not validate_url(kit.website, valid_schemes=["http", "https"]):
		errors["website"] = "Enter a full web address, like https://example.com."
	if errors:
		raise ValidationError(errors)


def _media_id(value):
	media_id = cint(value.get("id") if isinstance(value, dict) else value)
	return media_id if media_id and frappe.db.exists("Social Media Asset", media_id) else None


def _color(row: dict, index: int) -> dict:
	color = str(row.get("hex") or "").strip()
	if not util.is_hex_color(color if color.startswith("#") else f"#{color}"):
		raise ValidationError({f"colors.{index}.hex": "Use a color like #4F46E5."})
	return {
		"color_name": str(row.get("name") or "").strip()[:140],
		"hex": color,
		"role": str(row.get("role") or "").strip()[:140],
	}

