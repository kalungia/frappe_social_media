# Copyright (c) 2026, Abraham Kalungi
# License: AGPL-3.0. See license.txt

from contextlib import contextmanager
from importlib.util import find_spec

import frappe
from frappe import _
from frappe.utils import cint

from frappe_social_media.ai.agent import AGENT, ensure_agent, session_model
from frappe_social_media.core import models
from frappe_social_media.core.media import EXTERNAL_DISK, is_image

SETTINGS_URL = "/flow"
HAS_FLOW = find_spec("frappe.flow") is not None
TITLE_LIMIT = 60
MESSAGE_LIMIT = 4000
CHAT_LIMIT = 30
RECENT_LIMIT = 5
PAGES = {"brand-kit": "brand kit", "home": "home", "posts": "posts"}
ASK_USER = "ask_user"
OFFER_SCHEDULE = "offer_schedule"


def is_enabled() -> bool:
	if not HAS_FLOW:
		return False
	from frappe.flow.lib.model import is_enabled as flow_enabled

	return flow_enabled()


def can_chat() -> bool:
	return frappe.has_permission("Flow Session", "create") and frappe.has_permission("Flow Agent", "read")


def state() -> dict:
	enabled = is_enabled() and can_chat()
	return {
		"enabled": enabled,
		"can_configure": HAS_FLOW and not enabled and bool(frappe.has_permission("Flow Model", "create")),
		"settings_url": SETTINGS_URL,
		"recent": recent() if enabled else [],
	}


def recent(limit: int = RECENT_LIMIT) -> list[dict]:
	rows = frappe.get_all(
		"Flow Session",
		filters={"owner": frappe.session.user, "agent": AGENT},
		fields=["name", "title"],
		order_by="modified desc",
		limit=limit,
	)
	running = set(
		frappe.get_all(
			"Flow Run",
			filters={"session": ["in", [row.name for row in rows]], "status": "Running"},
			pluck="session",
		)
		if rows
		else []
	)
	return [{"id": row.name, "title": row.title or _("New chat"), "running": row.name in running} for row in rows]


def drafts(session: str) -> list[str]:
	_session(session, "read")
	return frappe.get_all("Social Post", filters={"ai_session": session}, order_by="creation asc", pluck="name")


def title(session: str) -> str:
	return _session(session, "read").title or _("New chat")


def check_enabled():
	if not (is_enabled() and can_chat()):
		frappe.throw(_("AI is not turned on for you."), frappe.PermissionError)


def start(prompt: str, accounts=None, media=None, post: str | None = None, page: str | None = None) -> str:
	from frappe.flow.lib.session import new_session

	check_enabled()
	prompt = (prompt or "").strip()
	if not prompt:
		frappe.throw(_("Say what you want to post."))
	if post:
		post = models.get_post(post).name
	session = new_session(ensure_agent(), model=session_model(), title=_title(prompt))
	if post:
		frappe.db.set_value("Social Post", post, "ai_session", session.name, update_modified=False)
		if not frappe.flags.in_test:
			frappe.db.commit()  # nosemgrep
	with flow_errors():
		session.chat(context_line(accounts, media, post, page) + prompt, attachments=chat_files(media))
	return session.name


def send(session: str, message: str, media=None, post: str | None = None, accounts=None) -> dict:
	from frappe.flow.lib.session import sync_with_retry

	check_enabled()
	doc = _session(session, "write")
	message = (message or "").strip()
	if not message and not media:
		frappe.throw(_("Write a message first."))
	if post and f"[draft: {post}]" not in message:
		post = models.get_post(post).name
	else:
		post = None
	sync_with_retry(doc)
	notice = None
	with flow_errors():
		settled = settle_pending(doc, message)
		if settled == ANSWERED:
			notice = _(ANSWERED_NOTICE)
			if not media:
				return {"run": _latest_run(doc.name), "notice": notice}
			message = ""
		doc = _session(session, "write")
		run = doc.chat(context_line(accounts, media, post) + (message or _("Use these images.")), attachments=chat_files(media))
	return {"run": run.name, "notice": notice}


def settle_pending(doc, message: str = "") -> str | None:
	if not frappe.db.exists("Flow Run", {"session": doc.name, "status": "Paused"}):
		return None
	pending = pending_calls(doc)
	if not pending:
		doc.cancel_pending()
		return CANCELLED
	answers, used = {}, False
	for call_id, call in pending.items():
		name, args = _call_name(call), call.get("args") or {}
		if name == ASK_USER and message:
			answers[call_id] = {"answers": [message] * max(1, len(args.get("questions") or []))}
			used = True
		elif name == ASK_USER:
			answers[call_id] = {"answers": []}
		elif name == OFFER_SCHEDULE:
			answers[call_id] = {"answers": ["Not now."]}
		else:
			answers[call_id] = {"approve": False}
	_resolve(doc, pending, answers)
	return ANSWERED if used else DECLINED


def rewind(session: str, target_seq: int) -> str:
	check_enabled()
	doc = _session(session, "write")
	with flow_errors():
		if frappe.db.exists("Flow Run", {"session": doc.name, "status": "Paused"}):
			doc.cancel_pending()
			doc = _session(session, "write")
		return doc.rewind(cint(target_seq))


def _latest_run(session: str) -> str | None:
	return frappe.db.get_value("Flow Run", {"session": session}, "name", order_by="creation desc")


def _call_name(call: dict) -> str:
	return (call.get("name") or "").split("__")[-1]


ANSWERED = "answered"
DECLINED = "declined"
CANCELLED = "cancelled"
ANSWERED_NOTICE = "That step was waiting for your answer, so I used your message as the answer."
SERVER_ERRORS = (
	("paused for approval", "That step is waiting for your answer. Pick an option on the card, or send your message again."),
	("already active", "The writer is still working on the last message. Wait for it to finish, then send again."),
	("unreachable", "The AI is not reachable right now. Try again in a moment."),
	("flow server 5", "The AI is not reachable right now. Try again in a moment."),
)
UNKNOWN_ERROR = "Something went wrong with the AI. Try again."


class ChatError(frappe.ValidationError):
	pass


def friendly_error(exc: Exception) -> str:
	text = str(exc)
	if not text.startswith("flow server") and not isinstance(exc, ChatError):
		return None
	if isinstance(exc, ChatError):
		return text
	frappe.log_error(title="AI chat: the flow server refused", message=text)
	return next((_(plain) for key, plain in SERVER_ERRORS if key in text), _(UNKNOWN_ERROR))


@contextmanager
def flow_errors():
	try:
		yield
	except frappe.ValidationError as exc:
		plain = friendly_error(exc)
		if plain is None:
			raise
		_drop_server_messages(str(exc))
		raise ChatError(plain) from exc


def _drop_server_messages(text: str):
	log = getattr(frappe.local, "message_log", None) or []
	frappe.local.message_log = [m for m in log if text not in str(m)]


def chat_files(media) -> list[str]:
	files = []
	for media_id in [cint(m) for m in media or [] if cint(m)]:
		asset = frappe.db.get_value(
			"Social Media Asset", media_id, ["media_name", "mime_type", "disk", "file", "conversions"], as_dict=True
		)
		if not asset or asset.disk == EXTERNAL_DISK or not is_image(asset.mime_type):
			continue
		conversions = frappe.parse_json(asset.conversions) if asset.conversions else []
		thumb = next((c.get("file") for c in conversions or [] if c.get("name") == "thumb" and c.get("file")), None)
		source = thumb or asset.file
		if not source or not frappe.db.exists("File", source):
			continue
		original = frappe.get_doc("File", source)
		copy = frappe.get_doc(
			{
				"doctype": "File",
				"file_name": original.file_name,
				"content": original.get_content(),
				"is_private": 1,
			}
		)
		copy.flags.skip_file_size_check = True
		copy.insert(ignore_permissions=True)
		files.append(copy.name)
	return files


def pending_calls(doc) -> dict[str, dict]:
	rows = doc.entries(path="active")["entries"]
	answered = {row.get("tool_call_id") for row in rows if row.get("type") == "tool_result"}
	for row in reversed(rows):
		if row.get("type") == "approval_required" and not row.get("subagent_id"):
			return {call["id"]: call for call in row.get("calls") or [] if call.get("id") not in answered}
	return {}


def answer(session: str, answers: dict) -> str:
	check_enabled()
	doc = _session(session, "write")
	with flow_errors():
		from frappe.flow.lib.session import sync_with_retry

		sync_with_retry(doc)
		pending = pending_calls(doc) if frappe.db.exists("Flow Run", {"session": doc.name, "status": "Paused"}) else {}
		if not pending:
			raise ChatError(_("That card is no longer waiting. Send a message instead."))
		if not isinstance(answers, dict) or set(pending) - set(answers):
			raise ChatError(_("Answer every question first."))
		_resolve(doc, pending, answers)
	return doc.name


def _resolve(doc, pending: dict, answers: dict):
	from frappe_social_media.ai.tools import ANSWER_SECONDS, answer_key, asked_questions

	decisions = {}
	for call_id, call in pending.items():
		given = answers.get(call_id) if isinstance(answers.get(call_id), dict) else {}
		name, args = _call_name(call), call.get("args") or {}
		replies = [" ".join(str(a or "").split())[:500] for a in given.get("answers") or []]
		if name == ASK_USER:
			asked = asked_questions(args.get("questions"))
			replies = (replies + [""] * len(asked))[: len(asked)]
		elif name == OFFER_SCHEDULE:
			asked = {"post_id": args.get("post_id"), "time": args.get("time")}
			replies = replies[:1] or ["Not now."]
		else:
			decisions[call_id] = "Approve" if given.get("approve") else "Deny"
			continue
		frappe.cache.set_value(answer_key(doc.name, asked), replies, expires_in_sec=ANSWER_SECONDS)
		decisions[call_id] = "Approve"
	doc.resume(decisions)


def chats(query: str | None = None) -> list[dict]:
	check_enabled()
	filters = {"owner": frappe.session.user, "agent": AGENT}
	if query and query.strip():
		filters["title"] = ["like", f"%{query.strip()}%"]
	rows = frappe.get_all(
		"Flow Session", filters=filters, fields=["name", "title", "modified"], order_by="modified desc", limit=CHAT_LIMIT
	)
	posts = {}
	if rows:
		for post in frappe.get_all(
			"Social Post",
			filters={"ai_session": ["in", [row.name for row in rows]]},
			fields=["name", "ai_session"],
			order_by="modified asc",
		):
			posts[post.ai_session] = post.name
	return [
		{"id": row.name, "title": row.title or _("New chat"), "modified": _iso(row.modified), "post": posts.get(row.name)}
		for row in rows
	]


def starters() -> list[str]:
	from frappe_social_media.ai.brand_kit import get_kit

	kit = get_kit()
	business = " ".join((kit.business_name or "").split())
	ideas = [f"Introduce {business} to new followers" if business else "Introduce our business to new followers"]
	ideas.append("A weekend offer, short and friendly")
	ideas.append("Behind the scenes of a normal day")
	if kit.audience:
		ideas.append("A useful tip for our customers")
	return ideas[:4]


def delete_chat(session: str):
	doc = _session(session, "delete")
	frappe.db.set_value("Social Post", {"ai_session": doc.name}, "ai_session", None, update_modified=False)
	doc.delete()


def _iso(value) -> str:
	from zoneinfo import ZoneInfo

	from frappe.utils import get_datetime, get_system_timezone

	return get_datetime(value).replace(tzinfo=ZoneInfo(get_system_timezone())).isoformat()


def _session(session: str, ptype: str):
	if not isinstance(session, str) or not session.strip():
		frappe.throw(_("Session is required."))
	doc = frappe.get_doc("Flow Session", session.strip())
	frappe.has_permission("Flow Session", ptype, doc, throw=True)
	return doc


def context_line(accounts=None, media=None, post: str | None = None, page: str | None = None) -> str:
	parts = [f"[page: {PAGES[page]}]"] if page in PAGES else []
	if ids := [str(cint(a)) for a in accounts or [] if cint(a)]:
		parts.append(f"[accounts: {', '.join(ids)}]")
	if ids := [str(cint(m)) for m in media or [] if cint(m)]:
		parts.append(f"[media: {', '.join(ids)}]")
	if post:
		parts.append(f"[draft: {post}]")
	return " ".join(parts) + "\n" if parts else ""


def session_post(session: str) -> str | None:
	frappe.has_permission("Flow Session", "read", session, throw=True)
	return frappe.db.get_value("Social Post", {"ai_session": session}, "name", order_by="modified desc")


def _title(prompt: str) -> str:
	line = " ".join(prompt.split())
	return line if len(line) <= TITLE_LIMIT else line[: TITLE_LIMIT - 1].rsplit(" ", 1)[0] + "…"
