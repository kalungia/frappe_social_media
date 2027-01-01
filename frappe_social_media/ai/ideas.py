# Copyright (c) 2026, Abraham Kalungi
# License: AGPL-3.0. See license.txt

import json
import re

import frappe
from frappe import _
from frappe.flow import Agent
from frappe.utils import cint

from frappe_social_media.ai import agent as writer
from frappe_social_media.ai import brand_kit, chat
from frappe_social_media.core import util

NAME = "idea_writer"
AGENT = f"frappe_social_media/{NAME}"
DOCTYPE = "Social Idea"
ON_COMPLETE = "frappe_social_media.ai.ideas.on_complete"
JOB = "frappe_social_media.ai.ideas.generate_job"
UPDATED_EVENT = "social_media_ideas_updated"

UPDATING_KEY = "social_media_ideas_updating"
PENDING_KEY = "social_media_ideas_pending"
UPDATING_SECONDS = 10 * 60

PER_SOURCE = 3
RECENT_POSTS = 10
KNOWN_HOOKS = 40
SOURCE_LIMIT = 600
TEXT_LIMITS = {"label": 40, "hook": 220, "format": 40, "angle": 120}

SOURCES = {
	"Brand kit": ("brand", "From your Brand kit"),
	"Post": ("post", "From your posts"),
	"Memory": ("memory", "From your Memory"),
	"Own": ("own", "Your ideas"),
}
ORIGINS = {"Brand kit": "our brand kit", "Post": "one of our posts", "Memory": "a rule we keep"}
STATUSES = ("New", "Drafted", "Saved", "Dismissed")

INSTRUCTIONS = """You suggest social media post ideas for one business. You reply with JSON only.

The message gives you the business's brand kit (its rules override your defaults), its recent posts with how they did, a few sources, and ideas already suggested.

For each source, write exactly 3 ideas that grow out of that source. Each idea:
- "label": the kind of idea, 1-4 words, such as "What it means for you", "Myth vs. fact", "Behind the decision", "The tiny detail", "How-to", "Customer question", "By the numbers", "Before and after".
- "hook": the post's opening line, written in the brand's voice and language, under 120 characters, concrete and specific to this business. No hashtags, no emoji unless the brand uses them.
- "format": one of "Single post", "Thread", "Carousel", "Short video", "Photo post", "Poll".
- "angle": a few words on the one point the post makes, e.g. "one clear security promise".

Vary the labels within a source. Learn from the recent posts: lean towards what did well. Never repeat or closely rephrase an idea already suggested.

Reply with one JSON object and nothing else, keyed by source id:
{"brand": [{"label": "...", "hook": "...", "format": "...", "angle": "..."}, ...], "post": [...]}"""


def idea_writer(model: str) -> Agent:
	return Agent(
		name=NAME,
		model=model,
		description="Suggests post ideas from the brand kit and recent posts.",
		instructions=INSTRUCTIONS,
		tools=[],
		max_iterations=2,
		session_retention_days=1,
	)


def agents() -> list[Agent]:
	model = writer.default_model()
	return [idea_writer(model)] if model else []


def ensure_agent() -> str:
	if not writer.usable(AGENT):
		default = writer.default_model()
		if not default:
			frappe.throw(_("Turn on AI in Frappe first."))
		writer.sync_on([idea_writer(default)], default)
	return AGENT


def _clip(text: str, limit: int) -> str:
	text = " ".join(str(text or "").split())
	return text if len(text) <= limit else text[: limit - 1].rsplit(" ", 1)[0] + "…"


def _post_text(content) -> str:
	data = frappe.parse_json(content) if isinstance(content, str) else (content or {})
	return util.remove_html_tags((data or {}).get("text") or "")


def _results(provider: str, metrics: dict) -> str:
	from frappe_social_media.core.overview import LIKES, VIEWS

	parts = []
	if provider in VIEWS:
		parts.append(f"{cint(metrics.get(VIEWS[provider])):,} views")
	if provider in LIKES:
		parts.append(f"{cint(metrics.get(LIKES[provider])):,} likes")
	return ", ".join(parts)


def recent_posts(limit: int = RECENT_POSTS) -> list[dict]:
	from frappe_social_media.core.overview import _provider_name, _score

	rows = frappe.db.sql(
		"""select p.name, p.content, p.metrics, p.created_at, a.provider
		from `tabSocial Imported Post` p join `tabSocial Account` a on a.name = p.account
		order by p.created_at desc limit %s""", limit, as_dict=True,
	)
	posts = []
	for row in rows:
		text = _post_text(row.content)
		if not text:
			continue
		metrics = frappe.parse_json(row.metrics or "{}") or {}
		posts.append({
			"name": row.name, "text": text, "provider": row.provider, "network": _provider_name(row.provider),
			"date": row.created_at, "results": _results(row.provider, metrics),
			"score": _score(row.provider, metrics) or 0,
		})
	return posts


def sources() -> list[dict]:
	kit = brand_kit.get_kit()
	found = []
	goal = kit.what_you_do or kit.audience
	if goal:
		found.append({"type": "Brand kit", "ref": "what_you_do" if kit.what_you_do else "audience",
			"text": _clip(goal, SOURCE_LIMIT)})
	best = max(recent_posts(30), key=lambda p: p["score"], default=None)
	if best and best["score"] > 0:
		found.append({"type": "Post", "ref": str(best["name"]), "text": _clip(best["text"], SOURCE_LIMIT),
			"meta": " · ".join(x for x in (best["network"], best["results"]) if x)})
	facts = [row for row in kit.memory if brand_kit.category_of(row.get("category")) == brand_kit.DEFAULT_CATEGORY]
	if facts:
		fact = max(facts, key=lambda row: str(row.added_on or ""))
		found.append({"type": "Memory", "ref": fact.name, "text": _clip(fact.fact, SOURCE_LIMIT)})
	return found


def prompt(found: list[dict], posts: list[dict], hooks: list[str]) -> str:
	lines = ["BRAND KIT", brand_kit.digest(["voice", "posts", "memory"]), "", "RECENT POSTS (newest first)"]
	lines += [
		f"- {p['network']}, {p['date'].strftime('%b %d') if p.get('date') else ''}"
		f"{': ' + p['results'] if p['results'] else ''} | {_clip(p['text'], 160)}"
		for p in posts
	] or ["- none yet"]
	lines += ["", "SOURCES"]
	lines += [f'{SOURCES[s["type"]][0]}: ({s["type"]}) "{s["text"]}"' for s in found]
	lines += ["", "ALREADY SUGGESTED (do not repeat)"]
	lines += [f"- {h}" for h in hooks] or ["- none"]
	lines += ["", f"Reply with the JSON object for: {', '.join(SOURCES[s['type']][0] for s in found)}."]
	return "\n".join(lines)


class InvalidIdeas(ValueError):
	pass


def parse(text: str, keys: list[str]) -> dict[str, list[dict]]:
	text = (text or "").strip()
	fenced = re.search(r"```(?:json)?\s*(.*?)```", text, re.S)
	if fenced:
		text = fenced.group(1).strip()
	start, end = text.find("{"), text.rfind("}")
	if start < 0 or end < start:
		raise InvalidIdeas("The reply has no JSON object.")
	try:
		data = json.loads(text[start : end + 1])
	except json.JSONDecodeError as e:
		raise InvalidIdeas(f"The JSON does not parse: {e.msg} at character {e.pos}.") from e
	if not isinstance(data, dict):
		raise InvalidIdeas("The reply must be one JSON object keyed by source id.")
	result = {}
	for key in keys:
		items = data.get(key)
		if not isinstance(items, list) or not items:
			raise InvalidIdeas(f'"{key}" must be a list of {PER_SOURCE} ideas.')
		ideas = []
		for item in items[:PER_SOURCE]:
			if not isinstance(item, dict):
				raise InvalidIdeas(f'Each idea in "{key}" must be an object.')
			idea = {field: _clip(item.get(field), limit) for field, limit in TEXT_LIMITS.items()}
			if not idea["hook"]:
				raise InvalidIdeas(f'An idea in "{key}" has no hook.')
			ideas.append(idea)
		result[key] = ideas
	return result


def claim_first_run() -> bool:
	key = f"social_media_ideas_auto:{frappe.session.user}"
	if frappe.cache.get_value(key):
		return False
	frappe.cache.set_value(key, 1, expires_in_sec=24 * 60 * 60)
	return True


def is_updating() -> bool:
	return bool(frappe.cache.get_value(UPDATING_KEY))


def update():
	chat.check_enabled()
	if is_updating():
		return
	frappe.cache.set_value(UPDATING_KEY, "queued", expires_in_sec=UPDATING_SECONDS)
	frappe.enqueue(JOB, queue="short", job_id="social_media_ideas_update", deduplicate=True,
		enqueue_after_commit=True, user=frappe.session.user)


def generate_job(user: str | None = None):
	try:
		found = sources()
		if not found:
			_finish(user, error=_("Add what your business does in the Brand kit first."))
			return
		hooks = frappe.get_all(DOCTYPE, filters={"source_type": ["!=", "Own"]}, pluck="hook",
			order_by="creation desc", limit=KNOWN_HOOKS)
		message = prompt(found, recent_posts(), hooks)
		run = frappe.get_doc("Flow Agent", ensure_agent()).run(message, on_complete=ON_COMPLETE)
		frappe.cache.hset(PENDING_KEY, run.session, {"sources": found, "attempt": 1, "user": user})
		frappe.cache.set_value(UPDATING_KEY, run.session, expires_in_sec=UPDATING_SECONDS)
		if not frappe.flags.in_test:
			frappe.db.commit()  # nosemgrep
	except Exception as exc:
		if not frappe.flags.in_test:
			frappe.db.rollback()
		frappe.log_error(title="Social Media: ideas update failed")
		_finish(user, error=_failure_message(exc))


def _failure_message(exc: Exception) -> str:
	plain = chat.friendly_error(exc) if isinstance(exc, frappe.ValidationError) else None
	if plain:
		return plain
	if isinstance(exc, frappe.ValidationError) and str(exc).strip():
		return _("Ideas could not be updated: {0}").format(frappe.utils.strip_html(str(exc)).strip())
	return _("Ideas could not be updated. The reason is in Error Log, under \"Social Media: ideas update failed\".")


def on_complete(run):
	pending = frappe.cache.hget(PENDING_KEY, run.session)
	if not pending:
		return
	keys = [SOURCES[s["type"]][0] for s in pending["sources"]]
	if run.status != "Completed":
		frappe.cache.hdel(PENDING_KEY, run.session)
		_finish(pending.get("user"), error=_("The AI stopped before it wrote ideas."))
		return
	try:
		ideas = parse(run.output, keys)
	except InvalidIdeas as e:
		if pending["attempt"] >= 2:
			frappe.cache.hdel(PENDING_KEY, run.session)
			frappe.log_error(title="Social Media: ideas were not valid JSON", message=f"{e}\n\n{run.output}",
				reference_doctype="Flow Run", reference_name=run.name)
			_finish(pending.get("user"), error=_("The AI's ideas came back garbled. Try Update again."))
			return
		pending["attempt"] += 1
		frappe.cache.hset(PENDING_KEY, run.session, pending)
		session = frappe.get_doc("Flow Session", run.session)
		session.chat(f"{e} Reply again with only the JSON object for: {', '.join(keys)}.", on_complete=ON_COMPLETE)
		return
	frappe.cache.hdel(PENDING_KEY, run.session)
	save(pending["sources"], ideas)
	_finish(pending.get("user"))


def save(found: list[dict], ideas: dict[str, list[dict]]):
	frappe.db.sql(
		"""delete from `tabSocial Idea` where status = 'New' and ifnull(source_type, '') != 'Own'
		and ifnull(label, '') != 'Your angle'"""
	)
	for source in found:
		for idea in ideas.get(SOURCES[source["type"]][0], []):
			frappe.get_doc({
				"doctype": DOCTYPE, "status": "New", "source_type": source["type"], "source_ref": source["ref"],
				"source_text": source["text"], **idea,
			}).insert(ignore_permissions=True)


def _finish(user: str | None, error: str | None = None):
	frappe.cache.delete_value(UPDATING_KEY)
	frappe.publish_realtime(UPDATED_EVENT, {"error": error}, user=user, after_commit=True)


def _idea(row) -> dict:
	return {
		"id": row.name, "label": row.label, "hook": row.hook, "format": row.format, "angle": row.angle,
		"status": row.status, "session": row.session, "post": row.post, "own": row.label == "Your angle",
	}


def page() -> dict:
	rows = frappe.get_all(DOCTYPE, filters={"status": ["!=", "Dismissed"]},
		fields=["name", "source_type", "source_ref", "source_text", "label", "hook", "format", "angle", "status",
			"session", "post", "creation"], order_by="creation asc")
	posts = {}
	if sessions := [r.session for r in rows if r.session and not r.post]:
		for post in frappe.get_all("Social Post", filters={"ai_session": ["in", sessions]},
			fields=["name", "ai_session"], order_by="modified asc"):
			posts[post.ai_session] = post.name
	for row in rows:
		row.post = row.post or posts.get(row.session)

	live = sources()
	sections, by_key = [], {}

	def section(source_type, ref, text, meta=None):
		key = (source_type, ref or "", text or "")
		if key not in by_key:
			by_key[key] = {"key": f"{SOURCES[source_type][0]}-{len(sections)}", "type": source_type,
				"kind": SOURCES[source_type][0], "label": SOURCES[source_type][1], "ref": ref, "text": text,
				"meta": meta, "current": False, "ideas": []}
			sections.append(by_key[key])
		return by_key[key]

	for source in live:
		section(source["type"], source["ref"], source["text"], source.get("meta"))["current"] = True
	for row in rows:
		if row.source_type == "Own":
			continue
		section(row.source_type, row.source_ref, row.source_text)["ideas"].append(_idea(row))
	order = list(SOURCES)
	sections.sort(key=lambda s: (order.index(s["type"]), not s["current"]))
	sections = [s for s in sections if s["current"] or s["ideas"]]

	generated = [r.creation for r in rows if r.source_type != "Own" and r.label != "Your angle"]
	return {
		"sections": sections,
		"own": [_idea(r) for r in rows if r.source_type == "Own"],
		"updated_at": chat._iso(max(generated)) if generated else None,
		"updating": is_updating(),
		"networks": networks(),
	}


def networks() -> list[dict]:
	from frappe_social_media.core.overview import _provider_name

	result = {}
	for account in frappe.get_all("Social Account", filters={"authorized": 1}, fields=["name", "provider"],
		order_by="creation asc"):
		entry = result.setdefault(account.provider, {"provider": account.provider,
			"name": _provider_name(account.provider), "accounts": []})
		entry["accounts"].append(cint(account.name))
	return list(result.values())


def get(name: str):
	if not name or not frappe.db.exists(DOCTYPE, name):
		frappe.throw(_("That idea is gone."), frappe.DoesNotExistError)
	return frappe.get_doc(DOCTYPE, name)


def add(hook: str, source_type: str = "Own", source_ref: str | None = None, source_text: str | None = None) -> str:
	hook = _clip(hook, 500)
	if not hook:
		frappe.throw(_("Write your idea first."))
	if source_type not in SOURCES:
		frappe.throw(_("Unknown source."))
	own_angle = source_type != "Own"
	doc = frappe.get_doc({
		"doctype": DOCTYPE, "status": "New", "source_type": source_type,
		"source_ref": source_ref if own_angle else None,
		"source_text": _clip(source_text, SOURCE_LIMIT) if own_angle else None,
		"label": "Your angle" if own_angle else "Your idea", "hook": hook, "format": "Single post",
	}).insert(ignore_permissions=True)
	return doc.name


def set_status(name: str, status: str):
	if status not in STATUSES:
		frappe.throw(_("Unknown status."))
	get(name).db_set("status", status)


def brief(idea) -> str:
	lines = [f"Draft a post from this idea: {idea.hook}"]
	if idea.label and idea.label not in ("Your idea", "Your angle"):
		lines.append(f"Kind: {idea.label}")
	if idea.format:
		lines.append(f"Format: {idea.format}")
	if idea.angle:
		lines.append(f"Angle: {idea.angle}")
	if idea.source_text:
		lines.append(f'It grows from {ORIGINS.get(idea.source_type, "this")}: "{idea.source_text}"')
	return "\n".join(lines)


def draft(name: str, provider: str | None = None) -> dict:
	idea = get(name)
	accounts = next((n["accounts"] for n in networks() if n["provider"] == provider), None) if provider else None
	if chat.is_enabled() and chat.can_chat():
		session = chat.start(brief(idea), accounts=accounts)
		idea.db_set({"status": "Drafted", "session": session})
		return {"session": session}
	idea.db_set("status", "Drafted")
	return {"body": idea.hook}
