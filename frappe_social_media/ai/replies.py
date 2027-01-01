# Copyright (c) 2026, Abraham Kalungi
# License: AGPL-3.0. See license.txt

import json
import re
from datetime import timedelta
from typing import Annotated

import frappe
from frappe import _
from frappe.flow import Agent, ToolContext, tool

from frappe_social_media.ai import brand_kit
from frappe_social_media.core import replies as core
from frappe_social_media.core import util
from frappe_social_media.core.permissions import check_app_permission

NAME = "reply_writer"
AGENT = f"frappe_social_media/{NAME}"
BATCH = 8
PENDING_LIMIT = 40
STALE_MINUTES = 15
POST_CHARS = 600
COMMENT_CHARS = 1000
ON_COMPLETE = "frappe_social_media.ai.replies.on_drafted"
DRAFTING, DRAFTED, FAILED = "Drafting", "Drafted", "Failed"

INSTRUCTIONS = """You answer comments people left on a business's social media posts, as the business.

The message gives the brand notes, then one comment per line as JSON: id, network, post (the business's post), from, comment, and sometimes previous (an earlier answer) with change (what to change in it).

Reply with only a JSON array, one object per comment in the same order, nothing before or after it:
[{"id": "...", "reply": "...", "skip": false, "reason": ""}]

How to answer:
- Write in the brand's voice. The brand notes' rules override these defaults.
- Use the comment's language. Be warm, specific to what they said, and short: 1-2 sentences, under 250 characters.
- Answer questions only from the post and the brand notes. Never invent prices, dates, hours, stock, links or promises. If you don't know, say you'll check or invite them to send a message.
- No hashtags, no @mentions (the network adds them), no links unless they are in the brand notes, no quotes around the answer. Emojis only if the brand voice uses them.
- A complaint: acknowledge it, don't argue, offer to sort it out in a message.
- Spam, scams, abuse, hate, bots, or comments that should not get an answer: "skip": true, "reply": "", and a reason of up to 6 words. A plain compliment or an emoji still gets a short thanks.
- With previous and change: rewrite the previous answer as asked."""


def writer_model(default: str | None = None) -> str | None:
	small = frappe.db.get_single_value("Flow Settings", "small_model")
	if small and frappe.db.get_value("Flow Model", small, "enabled"):
		return small
	if default:
		return default
	from frappe_social_media.ai.agent import default_model

	return default_model()


def reply_writer(model: str) -> Agent:
	return Agent(
		name=NAME,
		model=model,
		description="Drafts answers to comments on the business's posts, in the brand's voice. Never posts.",
		instructions=INSTRUCTIONS,
		tools=[],
		max_iterations=2,
		session_retention_days=1,
	)


def with_replies(agents: list[Agent]) -> list[Agent]:
	if not agents:
		return agents
	agents[0].tools += [list_replies, draft_reply]
	return [*agents, reply_writer(writer_model(agents[0].model))]


def ensure_agent() -> str:
	from frappe_social_media.ai.agent import sync_on, usable

	if not usable(AGENT):
		chosen = writer_model()
		if not chosen:
			frappe.throw(_("Turn on AI in Frappe first."))
		sync_on([reply_writer(chosen)], chosen)
	return AGENT


def is_enabled() -> bool:
	from frappe_social_media.ai.chat import is_enabled as ai_enabled

	return ai_enabled()


def enqueue_drafts(names: list[str] | None = None, instruction: str | None = None):
	if not is_enabled():
		return
	if names:
		frappe.db.set_value(core.DOCTYPE, {"name": ["in", names]}, "draft_status", DRAFTING, update_modified=False)
	frappe.enqueue("frappe_social_media.ai.replies.draft_job", queue="default", names=names, instruction=instruction,
		enqueue_after_commit=True)


def draft_job(names: list[str] | None = None, instruction: str | None = None):
	if not is_enabled():
		return
	frappe.set_user("Administrator")
	_reset_stale()
	fields = ["name", "provider", "post_text", "author_name", "author_handle", "comment_text", "drafted_reply"]
	if names:
		rows = frappe.get_all(core.DOCTYPE, filters={"name": ["in", names]}, fields=fields)
	else:
		since = (util.utc_now() - timedelta(days=core.WINDOW_DAYS)).replace(tzinfo=None)
		rows = frappe.get_all(core.DOCTYPE, filters={
			"status": core.TO_ANSWER, "draft_status": ["in", ["", None]], "commented_at": [">=", since],
		}, fields=fields, order_by="commented_at desc", limit=PENDING_LIMIT)
	for start in range(0, len(rows), BATCH):
		start_batch(rows[start:start + BATCH], instruction)


def _reset_stale():
	before = (util.utc_now() - timedelta(minutes=STALE_MINUTES)).replace(tzinfo=None)
	frappe.db.set_value(core.DOCTYPE, {"draft_status": DRAFTING, "modified": ["<", before]}, "draft_status", "",
		update_modified=False)


def start_batch(rows: list, instruction: str | None = None):
	names = [row.name for row in rows]
	frappe.db.set_value(core.DOCTYPE, {"name": ["in", names]}, "draft_status", DRAFTING)
	core._commit()
	try:
		from frappe.flow.lib.session import new_session

		session = new_session(ensure_agent(), title="Reply drafts")
		session.chat(prompt(rows, instruction), reference_doctype=core.DOCTYPE, reference_name=names[0],
			on_complete=ON_COMPLETE)
	except Exception as e:
		frappe.log_error(title="Replies: drafting failed")
		_failed(names, str(e) or _("The AI could not draft answers."))
	core._commit()


def prompt(rows: list, instruction: str | None = None) -> str:
	from frappe_social_media.core.providers import get_provider_class

	lines = []
	for row in rows:
		provider_class = get_provider_class(row.provider)
		item = {
			"id": row.name,
			"network": provider_class.name() if provider_class else row.provider,
			"post": util.str_limit(row.post_text or "", POST_CHARS),
			"from": row.author_name or row.author_handle or "",
			"comment": util.str_limit(row.comment_text or "", COMMENT_CHARS),
		}
		if instruction and row.drafted_reply:
			item.update({"previous": row.drafted_reply, "change": util.str_limit(instruction, 200)})
		elif instruction:
			item["change"] = util.str_limit(instruction, 200)
		lines.append(json.dumps(item, ensure_ascii=False))
	return f"Brand notes:\n{brand_kit.digest(['voice', 'replies', 'memory'])}\n\nComments:\n" + "\n".join(lines)


def batch_ids(text: str | None) -> list[str]:
	ids = []
	for line in (text or "").splitlines():
		if line.startswith("{"):
			try:
				ids.append(str(json.loads(line)["id"]))
			except (ValueError, KeyError, TypeError):
				continue
	return ids


def parse_output(text: str | None) -> list[dict]:
	text = (text or "").strip()
	match = re.search(r"\[.*\]", text, re.S)
	if not match:
		return []
	try:
		data = json.loads(match.group(0))
	except ValueError:
		return []
	return [item for item in data if isinstance(item, dict) and item.get("id")] if isinstance(data, list) else []


def on_drafted(run):
	ids = batch_ids(run.input)
	if not ids:
		return
	waiting = set(frappe.get_all(core.DOCTYPE, filters={"name": ["in", ids], "draft_status": DRAFTING}, pluck="name"))
	done = set()
	if run.status == "Completed":
		for item in parse_output(run.output):
			name = str(item["id"])
			if name not in waiting or name in done:
				continue
			skip = bool(item.get("skip"))
			reply = str(item.get("reply") or "").strip().strip('"')
			if not reply and not skip:
				continue
			frappe.db.set_value(core.DOCTYPE, name, {
				"drafted_reply": reply,
				"suggest_skip": 1 if skip else 0,
				"skip_reason": util.str_limit(str(item.get("reason") or ""), 140, "") if skip else None,
				"draft_status": DRAFTED,
				"error": None,
			})
			done.add(name)
	_failed(list(waiting - done), run.error or _("The AI didn't draft an answer. Try Redraft."))
	frappe.publish_realtime("social_media_refetch", {}, after_commit=True)


def _failed(names: list[str], error: str):
	if names:
		frappe.db.set_value(core.DOCTYPE, {"name": ["in", names]}, {"draft_status": FAILED,
			"error": util.str_limit(error, 300)}, update_modified=False)


@tool
def list_replies(
	status: Annotated[str, "To answer, Answered or Skipped"] = "To answer",
	limit: Annotated[int, "At most 30"] = 15,
	*,
	ctx: ToolContext,
) -> str:
	"""Comments people left on the business's posts, newest first: id, network, author, comment, current draft."""
	check_app_permission()
	if status not in core.STATUSES:
		status = core.TO_ANSWER
	rows = frappe.get_all(core.DOCTYPE, filters={"status": status},
		fields=["name", "provider", "author_name", "comment_text", "post_text", "drafted_reply", "suggest_skip"],
		order_by="commented_at desc", limit=max(1, min(int(limit or 15), 30)))
	if not rows:
		return f"No replies with status {status}."
	lines = []
	for row in rows:
		draft = "suggest skip" if row.suggest_skip else (util.str_limit(row.drafted_reply, 120) if row.drafted_reply else "no draft")
		lines.append(f"{row.name} · {core._network({'provider': row.provider})} · {row.author_name}: "
			f"\"{util.str_limit(row.comment_text or '', 200)}\" on \"{util.str_limit(row.post_text or '', 60)}\" → {draft}")
	return "\n".join(lines)


@tool
def draft_reply(
	reply_id: str,
	text: Annotated[str, "The answer, plain text"],
	*,
	ctx: ToolContext,
) -> str:
	"""Save an answer as the draft of a reply, for the user to post from the Replies page. Never posts."""
	check_app_permission()
	doc = core.get(reply_id)
	if doc.status == core.ANSWERED:
		return "That comment is already answered."
	if len(text.strip()) > core.max_length(doc.provider):
		return f"Too long: {core.max_length(doc.provider)} characters at most."
	core.save_draft(reply_id, text)
	frappe.publish_realtime("social_media_refetch", {}, after_commit=True)
	return "Draft saved. The user posts it from Replies."
