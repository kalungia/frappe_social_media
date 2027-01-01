# Copyright (c) 2026, Abraham Kalungi
# License: AGPL-3.0. See license.txt

import frappe
from frappe import _
from frappe.flow import Agent

from frappe_social_media.ai import agent as writer
from frappe_social_media.ai import brand_kit

NAME = "style_writer"
AGENT = f"frappe_social_media/{NAME}"
ON_COMPLETE = "frappe_social_media.ai.style.on_complete"
STATUS_KEY = "social_style_learning"
STATUS_SECONDS = 10 * 60
SAMPLES = 20
SAMPLE_CHARS = 500
NOTE_LIMIT = 1000

CHANNELS = {
	"posts": ("post_style", "POSTS"),
	"replies": ("reply_style", "REPLIES TO COMMENTS"),
}

INSTRUCTIONS = """You describe how one business writes on social media, so a writer can copy its style.

The message gives some of its recent posts or replies, newest first. Write a short style note of 3-6 lines, each starting with "- ": length, structure (opening line, line breaks, lists), tone, emoji and hashtag habits, how it addresses people, how it ends (questions, calls to action), and words or phrases it uses often.

Describe only what the samples show. No quotes longer than a few words, no names of people, no advice. Plain text, nothing before or after the note."""


def style_writer(model: str) -> Agent:
	return Agent(
		name=NAME,
		model=model,
		description="Sums up how the business writes its posts or replies, as a short style note.",
		instructions=INSTRUCTIONS,
		tools=[],
		max_iterations=1,
		session_retention_days=1,
	)


def agents() -> list[Agent]:
	model = writer.default_model()
	return [style_writer(model)] if model else []


def ensure_agent() -> str:
	if not writer.usable(AGENT):
		default = writer.default_model()
		if not default:
			frappe.throw(_("Turn on AI in Frappe first."))
		writer.sync_on([style_writer(default)], default)
	return AGENT


def _clip(text: str) -> str:
	line = " ".join(str(text or "").split())
	return line if len(line) <= SAMPLE_CHARS else line[: SAMPLE_CHARS - 1].rsplit(" ", 1)[0] + "…"


def samples(channel: str, limit: int = SAMPLES) -> list[str]:
	if channel == "replies":
		rows = frappe.get_all(
			"Social Reply",
			filters={"posted_reply": ["is", "set"]},
			fields=["posted_reply"],
			order_by="posted_at desc",
			limit=limit,
		)
		return [t for t in (_clip(row.posted_reply) for row in rows) if t]

	from frappe_social_media.core import models
	from frappe_social_media.core.publishing import format_body

	texts = []
	for name in frappe.get_all(
		"Social Post", filters={"status": models.PUBLISHED}, order_by="published_at desc", limit=limit, pluck="name"
	):
		body = frappe.db.get_value("Social Post Version", {"parent": name, "is_original": 1}, "content")
		content = frappe.parse_json(body) if body else []
		if content and isinstance(content[0], dict):
			texts.append(_clip(format_body(content[0].get("body"))))
	if len(texts) < limit:
		for raw in frappe.get_all(
			"Social Imported Post", fields=["content"], order_by="created_at desc", limit=limit - len(texts), pluck="content"
		):
			content = frappe.parse_json(raw) if raw else {}
			texts.append(_clip(content.get("text") if isinstance(content, dict) else ""))
	return [t for t in texts if t]


def prompt(channel: str, texts: list[str]) -> str:
	_field, label = CHANNELS[channel]
	return "\n".join([f"{label} (newest first)", *(f"- {t}" for t in texts), "", "Write the style note."])


def status(channel: str) -> dict:
	return frappe.cache.hget(STATUS_KEY, channel) or {"status": "idle"}


def _set_status(channel: str, value: dict):
	frappe.cache.hset(STATUS_KEY, channel, value)


def learn(channel: str) -> dict:
	from frappe_social_media.ai.chat import check_enabled

	if channel not in CHANNELS:
		frappe.throw(_("Unknown channel."))
	check_enabled()
	texts = samples(channel)
	if not texts:
		frappe.throw(
			_("There are no published posts to learn from yet.")
			if channel == "posts"
			else _("There are no posted replies to learn from yet.")
		)
	run = frappe.get_doc("Flow Agent", ensure_agent()).run(prompt(channel, texts), on_complete=ON_COMPLETE)
	value = {"status": "learning", "session": run.session, "count": len(texts)}
	_set_status(channel, value)
	return value


def on_complete(run):
	channel = next(
		(key for key in CHANNELS if (frappe.cache.hget(STATUS_KEY, key) or {}).get("session") == run.session), None
	)
	if not channel:
		return
	note = clean_note(run.output) if run.status == "Completed" else ""
	if not note:
		_set_status(channel, {"status": "failed", "error": _("The AI could not sum up your style. Try again.")})
		return
	frappe.set_user("Administrator")
	set_note(channel, note)
	_set_status(channel, {"status": "done"})
	from frappe_social_media.core import models

	models.refetch()


def clean_note(text: str) -> str:
	lines = [" ".join(line.split()) for line in str(text or "").strip().strip("`").splitlines()]
	return "\n".join(line for line in lines if line)[:NOTE_LIMIT].strip()


def set_note(channel: str, note: str):
	field, _label = CHANNELS[channel]
	kit = frappe.get_doc(brand_kit.DOCTYPE)
	kit.set(field, note)
	kit.save(ignore_permissions=True)
