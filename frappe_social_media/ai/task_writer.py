# Copyright (c) 2026, Abraham Kalungi
# License: AGPL-3.0. See license.txt

import json
import re

import frappe
from frappe import _
from frappe.flow import Agent
from frappe.utils import cint

from frappe_social_media.ai import agent as writer
from frappe_social_media.ai import brand_kit

NAME = "task_writer"
AGENT = f"frappe_social_media/{NAME}"
ON_COMPLETE = "frappe_social_media.ai.task_writer.on_complete"
PENDING_KEY = "social_task_writer_pending"
PREVIEW_KEY = "social_task_preview::"
PREVIEW_SECONDS = 15 * 60
TEXT_LIMIT = 5000

INSTRUCTIONS = """You write one social media post for a business, from something that just happened in its system. You reply with JSON only.

The message gives the brand notes, the accounts the post goes to, the task's instructions and rules, and FACTS: label: value lines about what happened. Use only those facts. Never invent prices, dates, stock, names or links.

Reply with one JSON object and nothing else:
{{"text": "the post", "versions": [{{"account_id": 1, "text": "..."}}], "label": ""}}
- "text": the post for every account. Plain text: no markdown, no quotes around it.
- "versions": only for accounts that need different text (a lower character limit, no links). Usually [].
- "label": one of the listed labels that fits, else "".
- Character limits: {limits}. {no_links}: no clickable links, write "link in bio". Hashtags: X and LinkedIn 1-3, Instagram up to 5, others 0-3.
- The task's rules and the brand's rules override these defaults."""


def instructions() -> str:
	return INSTRUCTIONS.format(limits=writer._limits(), no_links=" and ".join(writer.NO_LINKS))


def task_writer(model: str) -> Agent:
	return Agent(
		name=NAME,
		model=model,
		description="Writes a post from an event a Social Task watches, in the brand's voice.",
		instructions=instructions(),
		tools=[],
		max_iterations=2,
		session_retention_days=1,
	)


def agents() -> list[Agent]:
	model = writer.default_model()
	return [task_writer(model)] if model else []


def ensure_agent() -> str:
	if not writer.usable(AGENT):
		default = writer.default_model()
		if not default:
			frappe.throw(_("Turn on AI in Frappe first."))
		writer.sync_on([task_writer(default)], default)
	return AGENT


def _accounts(ids: list[int]) -> list[str]:
	from frappe_social_media.core.resources import ACCOUNT_FIELDS, account_resource

	lines = []
	for row in frappe.get_all("Social Account", filters={"name": ["in", ids or [0]]}, fields=ACCOUNT_FIELDS):
		account = account_resource(row)
		limit = account["post_configs"]["text_char_limit"]["max"]["default"]
		lines.append(f"- {account['id']} {account['provider_name']} · {account['name']} · max {limit}")
	return lines


def prompt(task, facts: list[tuple[str, str]], context: dict) -> str:
	from frappe_social_media.core import social_tasks

	lines = ["BRAND KIT", brand_kit.digest(["voice", "posts", "memory"]), "", "ACCOUNTS"]
	lines += _accounts(social_tasks.account_ids(task)) or ["- none chosen yet: write one text for all networks"]
	labels = frappe.get_all("Social Tag", order_by="tag_name asc", pluck="tag_name")
	lines += ["", f"LABELS: {', '.join(labels) if labels else 'none'}", ""]
	lines += ["TASK", " ".join((task.instructions or _("Write a post about this.")).split())]
	rules = [r.strip(" -•\t") for r in (task.rules or "").splitlines() if r.strip(" -•\t")]
	if rules:
		lines += ["", "TASK RULES"] + [f"- {r}" for r in rules]
	source = {
		"record": f"{context.get('doctype')} {context.get('name')}, {str(context.get('event') or '').lower()}",
		"feed": "a new feed item", "webhook": "an event from another system", "schedule": "the schedule",
	}.get(context.get("source"), "")
	lines += ["", f"FACTS ({source})" if source else "FACTS"]
	lines += [f"{label}: {value}" for label, value in facts] or ["- none: write from the task alone"]
	lines += ["", "Reply with the JSON object."]
	return "\n".join(lines)


class InvalidPost(ValueError):
	pass


def parse(text: str) -> dict:
	text = (text or "").strip()
	fenced = re.search(r"```(?:json)?\s*(.*?)```", text, re.S)
	if fenced:
		text = fenced.group(1).strip()
	start, end = text.find("{"), text.rfind("}")
	if start < 0 or end < start:
		raise InvalidPost("The reply has no JSON object.")
	try:
		data = json.loads(text[start : end + 1])
	except json.JSONDecodeError as e:
		raise InvalidPost(f"The JSON does not parse: {e.msg} at character {e.pos}.") from e
	if not isinstance(data, dict) or not str(data.get("text") or "").strip():
		raise InvalidPost('The object needs a non-empty "text".')
	versions = []
	for item in data.get("versions") or []:
		if isinstance(item, dict) and cint(item.get("account_id")) and str(item.get("text") or "").strip():
			versions.append({"account_id": cint(item["account_id"]), "text": str(item["text"])[:TEXT_LIMIT]})
	return {"text": str(data["text"]).strip()[:TEXT_LIMIT], "versions": versions,
		"label": str(data.get("label") or "").strip()[:140]}


def start(task, facts, context: dict, run: str | None = None, preview: str | None = None):
	message = prompt(task, facts, context)
	flow_run = frappe.get_doc("Flow Agent", ensure_agent()).run(message, on_complete=ON_COMPLETE,
		reference_doctype="Social Task Run" if run else None, reference_name=run)
	frappe.cache.hset(PENDING_KEY, flow_run.session, {
		"task": task.name, "run": run, "preview": preview, "context": context, "attempt": 1,
	})
	return flow_run.session


def _tokens(run) -> int:
	usage = frappe.parse_json(run.usage) if run.get("usage") else {}
	if not isinstance(usage, dict):
		return 0
	return cint(usage.get("input_tokens")) + cint(usage.get("output_tokens"))


def on_complete(run):
	from frappe_social_media.core import social_tasks

	pending = frappe.cache.hget(PENDING_KEY, run.session)
	if not pending:
		return
	frappe.set_user("Administrator")
	pending["tokens"] = cint(pending.get("tokens")) + _tokens(run)
	try:
		if run.status != "Completed":
			raise ValueError(_("The AI stopped before it wrote the post."))
		try:
			draft = parse(run.output)
		except InvalidPost as e:
			if pending["attempt"] >= 2:
				raise ValueError(_("The AI's post came back garbled twice.")) from e
			pending["attempt"] += 1
			frappe.cache.hset(PENDING_KEY, run.session, pending)
			frappe.get_doc("Flow Session", run.session).chat(
				f"{e} Reply again with only the JSON object.", on_complete=ON_COMPLETE)
			return
	except Exception as e:
		frappe.cache.hdel(PENDING_KEY, run.session)
		if pending.get("preview"):
			set_preview(pending["preview"], {"status": "failed", "error": str(e)})
		elif pending.get("run"):
			task = frappe.get_doc("Social Task", pending["task"])
			social_tasks.fail(task, frappe.get_doc("Social Task Run", pending["run"]), e)
		return
	frappe.cache.hdel(PENDING_KEY, run.session)
	if pending.get("preview"):
		set_preview(pending["preview"], {"status": "done", "draft": draft, "ai_calls": pending["attempt"],
			"tokens": pending["tokens"]})
		return
	task = frappe.get_doc("Social Task", pending["task"])
	task_run = frappe.get_doc("Social Task Run", pending["run"])
	context = pending["context"]
	try:
		record = social_tasks.load_record(context)
		social_tasks.finish(task, task_run, draft, context, record, ai_calls=pending["attempt"], tokens=pending["tokens"])
	except social_tasks.Skip as e:
		social_tasks._set_run(task_run, social_tasks.SKIPPED, reason=str(e))
	except Exception as e:
		social_tasks.fail(task, task_run, e)


def set_preview(token: str, value: dict):
	frappe.cache.set_value(PREVIEW_KEY + token, value, expires_in_sec=PREVIEW_SECONDS)


def get_preview(token: str) -> dict | None:
	return frappe.cache.get_value(PREVIEW_KEY + token)
