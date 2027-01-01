# Copyright (c) 2026, Abraham Kalungi
# License: AGPL-3.0. See license.txt

import json

import frappe
from frappe import _
from frappe.utils import cint, now_datetime

from frappe_social_media.core import social_tasks as engine
from frappe_social_media.core import task_sources as sources
from frappe_social_media.core import util
from frappe_social_media.core.resources import all_accounts, all_tags
from frappe_social_media.inertia import Back, Json, Page, Redirect, ValidationError, abort
from frappe_social_media.inertia.routes import PREFIX

DOCTYPE = engine.DOCTYPE
RUNS_PER_PAGE = 30

FIELDS = (
	"task_name", "enabled", "trigger_type", "ref_doctype", "event", "frequency", "run_time", "weekdays",
	"month_day", "cron", "pick_records", "pick_count", "pick_order", "feed_url", "feed_format", "json_items_path",
	"json_id_field", "feed_interval", "condition_expression", "becomes_true", "record_scope", "use_ai",
	"instructions", "rules", "include_children", "brand_logo", "template", "output_mode", "schedule_mode",
	"delay_hours", "date_field", "date_offset_hours", "time_of_day", "daily_cap", "cooldown_days", "max_failures",
)
LISTS = ("watch_fields", "records", "include_fields", "image_fields", "accounts", "labels", "notify_users")
CHECKS = ("enabled", "pick_records", "becomes_true", "use_ai", "include_children", "brand_logo")

STARTER_DEFAULTS = {
	"enabled": 1, "trigger_type": engine.RECORD, "event": engine.CREATED, "frequency": "Weekly", "run_time": "09:00",
	"weekdays": "mon", "month_day": 1, "pick_count": 1, "pick_order": "Newest first", "feed_format": "RSS or Atom",
	"feed_interval": "Hourly", "record_scope": "All matching", "use_ai": 1, "output_mode": engine.DRAFT,
	"schedule_mode": engine.NEXT_SLOT, "delay_hours": 2, "date_offset_hours": -24, "time_of_day": "09:00",
	"daily_cap": 5, "cooldown_days": 7, "max_failures": 3, "conditions": [],
	**{field: [] for field in LISTS},
}


def _first_doctype(*names):
	return next((n for n in names if frappe.db.exists("DocType", n)), None)


def starters() -> list[dict]:
	stock = _first_doctype("Bin", "Item")
	item = _first_doctype("Item", "Website Item")
	return [
		{"key": "back_in_stock", "title": "Back in stock", "icon": "box",
			"description": "When a product's stock goes from none to some, draft a post saying it's back.",
			"task": {"task_name": "Back in stock", "trigger_type": engine.RECORD, "ref_doctype": stock,
				"event": engine.UPDATED, "becomes_true": 1,
				"conditions": [{"fieldname": "actual_qty", "operator": ">", "value": "0"}] if stock == "Bin" else [],
				"instructions": "Announce that it's back in stock. Friendly, short, mention the price if given.",
				"rules": "Never promise how long the stock will last", "cooldown_days": 7}},
		{"key": "new_product", "title": "New product added", "icon": "sparkles",
			"description": "Each new product gets a launch post written from its name, description and price.",
			"task": {"task_name": "New product", "trigger_type": engine.RECORD, "ref_doctype": item,
				"event": engine.CREATED,
				"instructions": "Introduce the new product: what it is and who it's for. End with a call to action."}},
		{"key": "weekly_tip", "title": "Every Monday tip", "icon": "calendar",
			"description": "Every Monday at 9:00, a practical tip in your brand's voice, scheduled for the next free slot.",
			"task": {"task_name": "Monday tip", "trigger_type": engine.SCHEDULE, "frequency": "Weekly",
				"weekdays": "mon", "run_time": "09:00", "output_mode": engine.SCHEDULE_POST,
				"instructions": "Share one practical, specific tip our audience can use this week. No sales pitch.",
				"template": "Tip of the week: …"}},
		{"key": "rss", "title": "New blog or RSS item", "icon": "rss",
			"description": "Watch a feed; each new article becomes a post that shares it.",
			"task": {"task_name": "New article", "trigger_type": engine.FEED, "feed_interval": "Hourly",
				"instructions": "Share the new article: one line on why it's worth reading, then the link.",
				"template": "{{ item.title }}\n{{ item.link }}", "cooldown_days": 0}},
		{"key": "event_reminder", "title": "Event reminder from a date field", "icon": "clock",
			"description": "When an event is added, schedule a reminder post the day before it starts.",
			"task": {"task_name": "Event reminder", "trigger_type": engine.RECORD,
				"ref_doctype": _first_doctype("Event"), "event": engine.CREATED,
				"output_mode": engine.SCHEDULE_POST, "schedule_mode": engine.FROM_FIELD,
				"date_field": "starts_on", "date_offset_hours": -24,
				"include_fields": ["subject", "starts_on", "description"],
				"instructions": "Remind people the event is tomorrow. Say when and what it is, warmly.",
				"template": "Tomorrow: {{ doc.subject }}"}},
		{"key": "webhook", "title": "Webhook from another system", "icon": "link",
			"description": "Other systems post JSON to a private link; each call becomes a draft.",
			"task": {"task_name": "From another system", "trigger_type": engine.WEBHOOK, "cooldown_days": 0,
				"instructions": "Write a short post announcing this.", "template": "{{ item.title }}"}},
	]


def _json_list(value) -> list:
	return engine._list(value)


def _time_text(value) -> str:
	if not value:
		return ""
	at = sources._time(value)
	return at.strftime("%H:%M")


def payload(doc) -> dict:
	data = {field: doc.get(field) for field in FIELDS}
	for field in CHECKS:
		data[field] = cint(data[field])
	for field in ("run_time", "time_of_day"):
		data[field] = _time_text(data[field])
	for field in LISTS:
		data[field] = _json_list(doc.get(field))
	data["conditions"] = [{"fieldname": r.fieldname, "operator": r.operator, "value": r.value or ""}
		for r in doc.get("conditions") or []]
	data["id"] = doc.name if not doc.is_new() else None
	return data


def _field_labels(doctype: str | None) -> dict:
	if not doctype or not frappe.db.exists("DocType", doctype):
		return {}
	meta = frappe.get_meta(doctype)
	labels = {df.fieldname: _(df.label) for df in meta.fields if df.label}
	labels["name"] = _("ID")
	return labels


def card(doc) -> dict:
	return {
		**payload(doc),
		"field_labels": _field_labels(doc.ref_doctype),
		"paused_reason": doc.paused_reason,
		"failure_count": cint(doc.failure_count),
		"posts_count": cint(doc.posts_count),
		"last_status": doc.last_status,
		"last_run_at": _human(doc.last_run_at),
		"next_run_at": _local_human(doc.next_run_at) if doc.enabled else None,
	}


def _human(value) -> str | None:
	return frappe.utils.pretty_date(value) if value else None


def _local_human(utc_value) -> str | None:
	return util.date_time_format(utc_value) if utc_value else None


def _page_meta() -> dict:
	from frappe_social_media.ai.chat import is_enabled

	return {
		"accounts": all_accounts("asc"),
		"tags": all_tags(),
		"ai_enabled": is_enabled(),
	}


def index(request):
	docs = [frappe.get_doc(DOCTYPE, n) for n in frappe.get_all(DOCTYPE, pluck="name", order_by="creation desc")]
	return Page("Tasks/Index", {
		"tasks": [card(d) for d in docs],
		"starters": starters(),
		**_page_meta(),
	})


def _get(request):
	name = request.route("task")
	if not name or not frappe.db.exists(DOCTYPE, name):
		abort(404, _("That task is gone."))
	return frappe.get_doc(DOCTYPE, name)


def _editor(task: dict, doc=None) -> Page:
	return Page("Tasks/Edit", {
		"task": task,
		"fields": fields_of(task.get("ref_doctype")),
		"users": users(),
		"webhook": _webhook(doc) if doc else None,
		"starters": [{"key": s["key"], "title": s["title"]} for s in starters()],
		**_page_meta(),
	})


def create(request):
	task = dict(STARTER_DEFAULTS, task_name="")
	key = request.input("starter")
	starter = next((s for s in starters() if s["key"] == key), None)
	if starter:
		task.update({k: v for k, v in starter["task"].items() if v is not None})
	if doctype := request.input("doctype"):
		task["ref_doctype"] = doctype
	task["id"] = None
	return _editor(task)


def edit(request):
	doc = _get(request)
	return _editor(payload(doc), doc)


def _webhook(doc) -> dict | None:
	if doc.trigger_type != engine.WEBHOOK:
		return None
	return {"url": sources.webhook_url(doc.name), "token": doc.get_password("webhook_token", raise_exception=False)}


def show(request):
	doc = _get(request)
	status = request.input("status") or ""
	page = max(cint(request.input("page")) or 1, 1)
	filters = {"task": doc.name, **({"status": status} if status else {})}
	total = frappe.db.count(engine.RUN, filters)
	rows = frappe.get_all(engine.RUN, filters=filters, fields=[
		"name", "creation", "status", "trigger_type", "ref_doctype", "ref_name", "item_title", "item_link", "post",
		"reason", "ai_calls", "tokens"], order_by="creation desc", start=(page - 1) * RUNS_PER_PAGE,
		limit=RUNS_PER_PAGE)
	counts = dict(frappe.db.sql(f"select status, count(*) from `tab{engine.RUN}` where task=%s group by status", doc.name))
	return Page("Tasks/Show", {
		"task": card(doc),
		"webhook": _webhook(doc),
		"runs": [{
			**row, "id": row.name, "when": frappe.utils.pretty_date(row.creation),
			"at": frappe.utils.format_datetime(row.creation, "d MMM yyyy, HH:mm"),
			"record_url": f"/app/{frappe.scrub(row.ref_doctype).replace('_', '-')}/{row.ref_name}" if row.ref_doctype and row.ref_name else None,
		} for row in rows],
		"filter": {"status": status},
		"counts": counts,
		"page": page,
		"pages": max((total + RUNS_PER_PAGE - 1) // RUNS_PER_PAGE, 1),
		"total": total,
		**_page_meta(),
	})


def _apply(doc, data: dict):
	for field in FIELDS:
		if field in data:
			value = data[field]
			if field in CHECKS:
				value = 1 if value and str(value).lower() not in ("0", "false") else 0
			doc.set(field, value if value != "" else None)
	for field in LISTS:
		if field in data:
			items = [str(v) if field not in ("accounts", "labels") else cint(v) for v in (data[field] or []) if v not in (None, "")]
			doc.set(field, json.dumps(items) if items else None)
	if "conditions" in data:
		doc.set("conditions", [
			{"fieldname": (r.get("fieldname") or "").strip(), "operator": r.get("operator") or "=",
				"value": "" if r.get("value") is None else str(r.get("value"))}
			for r in data["conditions"] or [] if (r.get("fieldname") or "").strip()
		])
	if not (doc.task_name or "").strip():
		raise ValidationError({"task_name": _("Give the task a name.")})


def _save(doc, data: dict):
	_apply(doc, data)
	try:
		doc.save(ignore_permissions=True) if not doc.is_new() else doc.insert(ignore_permissions=True)
	except (frappe.ValidationError, frappe.PermissionError) as e:
		frappe.db.rollback()
		message = frappe.utils.strip_html(str(e)) or _("The task could not be saved.")
		raise ValidationError({"task": message}) from None
	frappe.db.commit()
	return Json({"id": doc.name, "url": f"/{PREFIX}/tasks/{doc.name}"})


def store(request):
	return _save(frappe.new_doc(DOCTYPE), request.input("task") or {})


def update(request):
	return _save(_get(request), request.input("task") or {})


def destroy(request):
	doc = _get(request)
	doc.delete(ignore_permissions=True)
	return Redirect(f"/{PREFIX}/tasks")


def toggle(request):
	doc = _get(request)
	doc.enabled = 0 if doc.enabled else 1
	try:
		doc.save(ignore_permissions=True)
	except frappe.ValidationError as e:
		return Back({"error": frappe.utils.strip_html(str(e))})
	return Back({"success": _("Task turned on.") if doc.enabled else _("Task paused.")})


def duplicate(request):
	source = _get(request)
	doc = frappe.copy_doc(source)
	doc.task_name = _("{0} (copy)").format(source.task_name)
	doc.enabled = 0
	doc.paused_reason = None
	if doc.trigger_type == engine.WEBHOOK:
		doc.webhook_token = sources.new_token()
	doc.insert(ignore_permissions=True)
	return Redirect(f"/{PREFIX}/tasks/{doc.name}/edit")


def regenerate_token(request):
	doc = _get(request)
	doc.webhook_token = sources.new_token()
	doc.save(ignore_permissions=True)
	return Back({"success": _("New webhook token made; the old one no longer works.")})


def run_now(request):
	doc = _get(request)
	if not doc.enabled:
		return Back({"error": _("Turn the task on first.")})
	stamp = now_datetime().strftime("%Y%m%d%H%M%S")
	if doc.trigger_type == engine.RECORD:
		picked = engine.pick_records(doc, 1)
		if not picked:
			return Back({"warning": _("No {0} matches the task's conditions right now.").format(_(doc.ref_doctype))})
		record = frappe.get_doc(doc.ref_doctype, picked[0])
		context = {**engine.record_context(doc, record), "key": f"manual:{stamp}:{record.name}"}
		context.pop("snapshot", None)
		frappe.enqueue(engine.JOB, queue="default", task=doc.name, context=context, enqueue_after_commit=True)
	elif doc.trigger_type in (engine.SCHEDULE, engine.FEED):
		frappe.enqueue("frappe_social_media.core.task_sources.due_job", queue="default", task=doc.name,
			due=f"manual:{stamp}", enqueue_after_commit=True)
	else:
		return Back({"warning": _("A webhook task runs when another system calls its link. Use Try it to test it.")})
	return Back({"success": _("Running now. The result shows in the history in a moment.")})


def try_it(request):
	data = request.input("task") or {}
	doc = frappe.new_doc(DOCTYPE)
	try:
		_apply(doc, {**data, "task_name": data.get("task_name") or "Try it"})
	except ValidationError:
		pass
	sample = request.input("sample") or {}
	result = {"facts": [], "condition": None, "sample": None, "images": [], "post_time": None}
	try:
		context, record = _sample(doc, sample, result)
		facts = engine.facts_for(doc, context, record)
		result["facts"] = [{"label": label, "value": value} for label, value in facts]
		result["images"] = engine.image_urls(doc, context, record)
		if doc.output_mode == engine.SCHEDULE_POST:
			when = engine.post_time(doc, context, record)
			result["post_time"] = util.date_time_format(when) if when else None
		if engine.use_ai(doc):
			from frappe_social_media.ai import task_writer

			token = frappe.generate_hash(length=16)
			task_writer.set_preview(token, {"status": "writing"})
			task_writer.start(doc, facts, context, preview=token)
			frappe.db.commit()
			result.update({"via": "ai", "pending": token})
			return Json(result)
		result.update({"via": "template", "draft": {"text": engine.render(doc, context, record, facts), "versions": []},
			"ai_off": cint(doc.use_ai) == 1})
	except sources.SourceError as e:
		raise ValidationError({"sample": str(e)}) from None
	except engine.Skip as e:
		raise ValidationError({"sample": str(e)}) from None
	except frappe.ValidationError as e:
		raise ValidationError({"sample": frappe.utils.strip_html(str(e))}) from None
	return Json(result)


def _sample(doc, sample: dict, result: dict):
	if doc.ref_doctype and (doc.trigger_type == engine.RECORD or cint(doc.pick_records)):
		if not frappe.has_permission(doc.ref_doctype, "read"):
			raise frappe.PermissionError
		name = sample.get("record")
		if name and not frappe.db.exists(doc.ref_doctype, name):
			raise engine.Skip(_("{0} {1} was not found.").format(_(doc.ref_doctype), name))
		if not name:
			found = frappe.get_list(doc.ref_doctype, pluck="name", order_by="modified desc", limit=1)
			if not found:
				raise engine.Skip(_("There is no {0} yet to try it on.").format(_(doc.ref_doctype)))
			name = found[0]
		record = frappe.get_doc(doc.ref_doctype, name)
		result["sample"] = {"name": record.name, "title": engine.record_title(record)}
		result["condition"] = bool(engine.condition_true(doc, record))
		context = {"source": "record", "doctype": doc.ref_doctype, "name": record.name, "event": doc.event,
			"title": engine.record_title(record)}
		return context, record
	if doc.trigger_type == engine.FEED:
		items = sources.read_feed(doc)
		if not items:
			raise engine.Skip(_("The feed has no items."))
		item = items[0]
		result["sample"] = {"name": item["id"], "title": sources.item_title(item)}
		result["condition"] = bool(engine.condition_true(doc, item))
		result["feed_count"] = len(items)
		return {"source": "feed", "item": item, "title": sources.item_title(item), "link": item.get("link")}, None
	if doc.trigger_type == engine.WEBHOOK:
		raw = sample.get("body") or "{}"
		try:
			body = json.loads(raw) if isinstance(raw, str) else raw
		except ValueError:
			raise engine.Skip(_("The sample body is not valid JSON.")) from None
		if not isinstance(body, dict):
			raise engine.Skip(_("The sample body must be a JSON object."))
		result["sample"] = {"name": "", "title": sources.item_title(body) if body else _("Sample body")}
		result["condition"] = bool(engine.condition_true(doc, body))
		return {"source": "webhook", "item": body, "title": sources.item_title(body) if body else ""}, None
	return {"source": "schedule", "title": _("Scheduled run")}, None


def preview(request):
	from frappe_social_media.ai import task_writer

	return Json(task_writer.get_preview(request.route("token")) or {"status": "missing"})


def doctypes(request):
	query = (request.input("q") or "").strip()
	filters = {"istable": 0, "issingle": 0, "module": ["!=", engine.MODULE]}
	if query:
		filters["name"] = ["like", f"%{query}%"]
	rows = frappe.get_all("DocType", filters=filters, fields=["name", "module", "is_submittable"],
		order_by="name asc", limit=60)
	if query:
		lowered = query.lower()
		rows.sort(key=lambda r: (not r.name.lower().startswith(lowered), len(r.name)))
	return Json([{"name": r.name, "module": r.module, "submittable": cint(r.is_submittable)}
		for r in rows if frappe.has_permission(r.name, "read")][:30])


def fields_of(doctype: str | None) -> dict | None:
	if not doctype or not frappe.db.exists("DocType", doctype):
		return None
	if not frappe.has_permission(doctype, "read"):
		return None
	meta = frappe.get_meta(doctype)
	fields = [{"fieldname": "name", "label": _("ID"), "fieldtype": "Data", "options": None}]
	for df in meta.fields:
		if df.fieldtype in engine.NO_VALUE or df.fieldtype in ("Password",):
			continue
		fields.append({"fieldname": df.fieldname, "label": _(df.label or df.fieldname), "fieldtype": df.fieldtype,
			"options": df.options if df.fieldtype in ("Select", "Link", "Table", "Table MultiSelect") else None})
	for fieldname, label, fieldtype in (("creation", "Created On", "Datetime"), ("modified", "Last Updated On", "Datetime"),
		("owner", "Created By", "Link")):
		fields.append({"fieldname": fieldname, "label": _(label), "fieldtype": fieldtype, "options": None})
	return {
		"doctype": doctype,
		"fields": fields,
		"defaults": engine.default_fields(meta),
		"title_field": meta.title_field,
		"submittable": cint(meta.is_submittable),
	}


def fields(request):
	result = fields_of(request.route("doctype"))
	if result is None:
		abort(404, _("Unknown DocType."))
	return Json(result)


def records(request):
	doctype = request.route("doctype")
	if not doctype or not frappe.db.exists("DocType", doctype) or not frappe.has_permission(doctype, "read"):
		abort(404, _("Unknown DocType."))
	meta = frappe.get_meta(doctype)
	query = (request.input("q") or "").strip()
	title = meta.title_field if meta.title_field and meta.get_field(meta.title_field) else None
	or_filters = None
	if query:
		or_filters = {"name": ["like", f"%{query}%"], **({title: ["like", f"%{query}%"]} if title else {})}
	rows = frappe.get_list(doctype, fields=["name", *([title] if title else [])], or_filters=or_filters,
		order_by="modified desc", limit=20)
	return Json([{"name": r.name, "title": str(r.get(title) or r.name) if title else r.name} for r in rows])


def users():
	from frappe_social_media.core.permissions import APP_ROLES

	names = frappe.get_all("Has Role", filters={"role": ["in", APP_ROLES], "parenttype": "User"}, pluck="parent",
		distinct=True)
	rows = frappe.get_all("User", filters={"name": ["in", names or [""]], "enabled": 1, "user_type": "System User"},
		fields=["name", "full_name"], order_by="full_name asc")
	return [{"id": r.name, "name": r.full_name or r.name} for r in rows if r.name not in ("Guest",)]


def attention_count() -> int:
	return frappe.db.count(DOCTYPE, {"enabled": 0, "paused_reason": ["is", "set"]})

