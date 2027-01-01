# Copyright (c) 2026, Abraham Kalungi
# License: AGPL-3.0. See license.txt

import re

import frappe
from frappe.utils import now_datetime

DOCTYPE = "Social Brand Kit"
CACHE_KEY = "social_brand_kit_digest"
SECTIONS = ("voice", "posts", "replies", "look", "memory")

FACT_LIMIT = 600
CATEGORIES = ("Spelling and words", "Formatting", "Images", "Design", "Other")
DEFAULT_CATEGORY = "Other"
SAME_RULE = 0.6

VOICE_FIELDS = (
	("Business", "business_name"),
	("Tagline", "tagline"),
	("What we do", "what_you_do"),
	("Audience", "audience"),
	("Tone", "tone"),
	("Do", "dos"),
	("Avoid", "donts"),
	("Hashtags", "hashtags"),
	("Website", "website"),
	("Call to action", "call_to_action"),
	("Language", "language"),
)


def get_kit():
	return frappe.get_cached_doc(DOCTYPE)


def digest(sections: list[str] | None = None) -> str:
	wanted = [section for section in SECTIONS if section in (sections or ["voice"])]
	parts = [
		frappe.cache.hget(CACHE_KEY, section, generator=lambda s=section: _build(s)) for section in wanted
	]
	return "\n\n".join(part for part in parts if part) or "The brand kit is empty."


def clear_cache():
	frappe.cache.delete_value(CACHE_KEY)


def media_roles() -> dict[str, str]:
	kit = get_kit()
	roles = {}
	for field, role in (("logo_primary", "logo"), ("logo_reversed", "reversed logo")):
		if kit.get(field):
			roles[str(kit.get(field))] = role
	for table, role in (("backgrounds", "background"), ("inspirations", "inspiration")):
		for row in kit.get(table) or []:
			if row.media:
				roles.setdefault(str(row.media), role)
	return roles


def _build(section: str) -> str:
	kit = get_kit()
	return {"voice": _voice, "posts": _posts, "replies": _replies, "look": _look, "memory": _memory}[section](kit)


def _line(value) -> str:
	return " ".join(str(value or "").split())


def _voice(kit) -> str:
	lines = [f"{label}: {_line(kit.get(field))}" for label, field in VOICE_FIELDS if kit.get(field)]
	return "VOICE\n" + "\n".join(lines) if lines else ""


def _style(title: str, note) -> str:
	lines = [" ".join(line.split()) for line in str(note or "").splitlines() if line.strip()]
	return f"{title}\n" + "\n".join(lines) if lines else ""


def _posts(kit) -> str:
	return _style("POST STYLE (how our posts read; follow it)", kit.get("post_style"))


def _replies(kit) -> str:
	return _style("REPLY STYLE (how our replies read; follow it)", kit.get("reply_style"))


def _look(kit) -> str:
	lines = []
	if kit.colors:
		colors = ", ".join(
			f"{row.color_name or 'Color'} {row.hex}" + (f" ({row.role})" if row.role else "")
			for row in kit.colors
		)
		lines.append(f"Colors: {colors}")
	fonts = " / ".join(font for font in (kit.heading_font, kit.body_font) if font)
	if fonts:
		lines.append(f"Fonts: {fonts}" + (f" ({_line(kit.font_note)})" if kit.font_note else ""))
	if kit.photo_source:
		lines.append(f"Photos: {kit.photo_source}")
	if kit.logo_on_posts:
		lines.append(f"Logo on posts: {kit.logo_on_posts}")
	return "LOOK\n" + "\n".join(lines) if lines else ""


def _memory(kit) -> str:
	groups = {}
	for row in kit.memory:
		groups.setdefault(category_of(row.get("category")), []).append(f"- {_line(row.fact)}")
	if not groups:
		return ""
	parts = [f"{name}:\n" + "\n".join(groups[name]) for name in CATEGORIES if name in groups]
	return "RULES (always follow; they override your defaults)\n" + "\n".join(parts)


def category_of(value) -> str:
	return value if value in CATEGORIES else DEFAULT_CATEGORY


def clean_fact(fact: str) -> str:
	text = _line(fact)
	if len(text) <= FACT_LIMIT:
		return text
	return text[: FACT_LIMIT - 1].rsplit(" ", 1)[0].rstrip(",;.") + "…"


def rule_key(text: str) -> str:
	return " ".join(re.sub(r"[^\w\s]", " ", (text or "").casefold()).split())


def _overlap(a: str, b: str) -> float:
	left, right = set(rule_key(a).split()), set(rule_key(b).split())
	return len(left & right) / len(left | right) if left and right else 0


def add_fact(fact: str, source: str = "User", category: str | None = None) -> tuple[str, str]:
	text = clean_fact(fact)
	if not text:
		frappe.throw(frappe._("The rule is empty."))
	category = category_of(category)
	kit = frappe.get_doc(DOCTYPE)
	key = rule_key(text)
	if any(key == rule_key(row.fact) or f" {key} " in f" {rule_key(row.fact)} " for row in kit.memory):
		return text, "known"
	same = max(
		(row for row in kit.memory if category_of(row.get("category")) == category),
		key=lambda row: 1 if f" {rule_key(row.fact)} " in f" {key} " else _overlap(row.fact, text),
		default=None,
	)
	if same and (f" {rule_key(same.fact)} " in f" {key} " or _overlap(same.fact, text) >= SAME_RULE):
		same.update({"fact": text, "source": source, "added_on": now_datetime()})
		result = "updated"
	else:
		kit.append("memory", {"fact": text, "category": category, "source": source, "added_on": now_datetime()})
		result = "added"
	kit.save(ignore_permissions=True)
	return text, result


LOOK_FIELDS = ("heading_font", "body_font", "font_note")
TEXT_LIMIT = 1000


STYLE_FIELDS = ("post_style", "reply_style")


def set_colors(colors: list[dict]) -> str:
	from frappe_social_media.core.graphics import parse_hex

	rows = []
	for color in colors or []:
		value = str(color.get("hex") or "").strip()
		value = value if value.startswith("#") else f"#{value}"
		if not parse_hex(value):
			frappe.throw(frappe._("{0} is not a colour. Use #RRGGBB.").format(color.get("hex")))
		rows.append({"hex": value.upper(), "role": color.get("role"), "color_name": color.get("name") or color.get("role")})
	if not rows:
		frappe.throw(frappe._("Give at least one colour."))
	kit = frappe.get_doc(DOCTYPE)
	kit.set("colors", rows)
	kit.save(ignore_permissions=True)
	clear_cache()
	return ", ".join(f"{row['role']} {row['hex']}" for row in rows)


def update_fields(section: str, values: dict) -> list[str]:
	from frappe.utils import validate_url

	kit = frappe.get_doc(DOCTYPE)
	voice = {field for _label, field in VOICE_FIELDS} | set(STYLE_FIELDS)
	changes = ai_changes(kit)
	changed = []
	for name, value in (values or {}).items():
		limit = NOTE_LIMIT if name in STYLE_FIELDS else TEXT_LIMIT
		value = (tidy_note(value) if name in STYLE_FIELDS else " ".join(str(value or "").split()))[:limit]
		if section == "voice" and name in voice:
			if name == "website" and value and not validate_url(value, valid_schemes=["http", "https"]):
				frappe.throw(frappe._("The website must be a full address, like https://example.com."))
			if (kit.get(name) or "") != value:
				previous = changes.get(name, {}).get("previous", kit.get(name) or "")
				changes[name] = {"previous": previous, "at": str(now_datetime())}
				if value == previous:
					changes.pop(name)
			kit.set(name, value)
		elif section == "look" and name in LOOK_FIELDS:
			kit.set(name, value)
		else:
			frappe.throw(frappe._("{0} is not a {1} field you can change.").format(name, section))
		changed.append(name)
	if changed:
		kit.ai_changes = frappe.as_json(changes) if changes else None
		kit.save(ignore_permissions=True)
	return changed


NOTE_LIMIT = 1000


def tidy_note(value) -> str:
	return "\n".join(" ".join(line.split()) for line in str(value or "").splitlines() if line.strip())


def ai_changes(kit=None) -> dict:
	kit = kit or get_kit()
	data = frappe.parse_json(kit.get("ai_changes")) if kit.get("ai_changes") else {}
	return data if isinstance(data, dict) else {}


def forget_changes(kit, fields) -> None:
	changes = ai_changes(kit)
	for field in fields:
		changes.pop(field, None)
	kit.ai_changes = frappe.as_json(changes) if changes else None


def undo_change(field: str) -> bool:
	kit = frappe.get_doc(DOCTYPE)
	changes = ai_changes(kit)
	if field not in changes:
		return False
	kit.set(field, changes[field].get("previous") or "")
	forget_changes(kit, [field])
	kit.save(ignore_permissions=True)
	return True
