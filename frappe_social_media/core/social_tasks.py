# Copyright (c) 2026, Abraham Kalungi
# License: AGPL-3.0. See license.txt

import hashlib
import json
from datetime import datetime, timedelta

import frappe
from frappe import _
from frappe.utils import cint, flt, getdate, get_datetime, now_datetime

from frappe_social_media.core import models, util
from frappe_social_media.core import task_sources as sources

DOCTYPE = "Social Task"
RUN = "Social Task Run"
MODULE = "Frappe Social Media"
JOB = "frappe_social_media.core.social_tasks.run_job"
MAP_KEY = "social_task_doctype_map"

RECORD, SCHEDULE, FEED, WEBHOOK = "Record event", "Schedule", "Feed", "Webhook"
TRIGGERS = (RECORD, SCHEDULE, FEED, WEBHOOK)
CREATED, UPDATED, CHANGED, SUBMITTED, CANCELLED, DELETED = (
	"Created", "Updated", "Field changes", "Submitted", "Cancelled", "Deleted")
EVENTS = (CREATED, UPDATED, CHANGED, SUBMITTED, CANCELLED, DELETED)
DRAFT, SCHEDULE_POST, POST_NOW = "Draft", "Schedule", "Post now"
NEXT_SLOT, AFTER_HOURS, FROM_FIELD, TIME_OF_DAY = (
	"Next free slot", "Hours after the event", "From a date field", "Time of day")
QUEUED, SKIPPED, DRAFTED, SCHEDULED, POSTED, FAILED = "Queued", "Skipped", "Drafted", "Scheduled", "Posted", "Failed"
MADE = (QUEUED, DRAFTED, SCHEDULED, POSTED)

OPERATORS = ("=", "!=", ">", ">=", "<", "<=", "is set", "is not set", "contains", "in")
NUMERIC = ("Int", "Float", "Currency", "Percent", "Check", "Rating", "Duration")
DATES = ("Date", "Datetime")
TABLES = ("Table", "Table MultiSelect")
NO_VALUE = ("Section Break", "Column Break", "Tab Break", "HTML", "Button", "Fold", "Heading", "Image")
IMAGE_TYPES = ("Attach Image", "Attach")
DEFAULT_FIELDS = 6
VALUE_LIMIT = 300
KEEP_RUNS_DAYS = 90


def app_doctypes() -> set[str]:
	return set(frappe.get_all("DocType", filters={"module": MODULE}, pluck="name"))


def _build_map() -> dict[str, list[str]]:
	own = app_doctypes()
	result: dict[str, list[str]] = {}
	for row in frappe.get_all(DOCTYPE, filters={"enabled": 1, "trigger_type": RECORD},
		fields=["name", "ref_doctype"], order_by="creation asc"):
		if row.ref_doctype and row.ref_doctype not in own:
			result.setdefault(row.ref_doctype, []).append(row.name)
	return result


def _cache():
	return frappe.client_cache or frappe.cache


def task_map() -> dict[str, list[str]]:
	return _cache().get_value(MAP_KEY, generator=_build_map) or {}


def clear_map():
	_cache().delete_value(MAP_KEY)


def _events(doc, method: str) -> tuple[str, ...]:
	if method == "after_insert":
		return (CREATED,)
	if method == "on_update":
		if doc.flags.in_insert or getattr(doc, "_action", "save") != "save":
			return ()
		return (UPDATED, CHANGED)
	if method == "on_update_after_submit":
		return (UPDATED, CHANGED)
	return {"on_submit": (SUBMITTED,), "on_cancel": (CANCELLED,), "on_trash": (DELETED,)}.get(method, ())


def on_doc_event(doc, method=None):
	flags = frappe.flags
	if flags.in_migrate or flags.in_install or flags.in_patch or flags.in_uninstall:
		return
	names = task_map().get(doc.doctype)
	if not names:
		return
	events = _events(doc, method)
	if not events:
		return
	try:
		for name in names:
			task = frappe.get_cached_doc(DOCTYPE, name)
			if task.enabled and task.event in events and matches(task, doc):
				enqueue(task, record_context(task, doc))
	except Exception:
		frappe.log_error(title=f"Social Media: task check failed on {doc.doctype}")


def record_context(task, doc) -> dict:
	stamp = str(doc.get("modified") or now_datetime())
	context = {
		"source": "record", "doctype": doc.doctype, "name": doc.name, "event": task.event,
		"key": f"{doc.doctype}:{doc.name}:{task.event}:{stamp}", "title": record_title(doc),
	}
	if task.event == DELETED:
		context["snapshot"] = {f: _plain(doc.get(f)) for f in [*selected_fields(task, doc.meta), *_list(task.image_fields)]}
	return context


def enqueue(task, context: dict):
	frappe.enqueue(JOB, queue="default", task=task.name, context=context, enqueue_after_commit=True)


def _plain(value):
	if isinstance(value, datetime | timedelta) or hasattr(value, "isoformat"):
		return str(value)
	if isinstance(value, list):
		return [row.as_dict(no_default_fields=True) if hasattr(row, "as_dict") else row for row in value]
	return value


def _list(value) -> list:
	if not value:
		return []
	if isinstance(value, str):
		try:
			value = json.loads(value)
		except ValueError:
			return [v.strip() for v in value.split(",") if v.strip()]
	return list(value) if isinstance(value, list | tuple) else []


def matches(task, doc, before=None, use_before=True) -> bool:
	if task.record_scope == "Specific records" and doc.name not in [str(n) for n in _list(task.records)]:
		return False
	if use_before and before is None and hasattr(doc, "get_doc_before_save"):
		before = doc.get_doc_before_save()
	if task.event == CHANGED:
		watched = _list(task.watch_fields)
		if not before or not watched or all(_same(doc.get(f), before.get(f)) for f in watched):
			return False
	if not condition_true(task, doc):
		return False
	if task.becomes_true and before is not None and condition_true(task, before):
		return False
	return True


def _same(a, b) -> bool:
	if a in (None, "") and b in (None, ""):
		return True
	if isinstance(a, int | float) or isinstance(b, int | float):
		return flt(a) == flt(b)
	return str(a) == str(b)


def condition_true(task, doc) -> bool:
	meta = frappe.get_meta(doc.doctype) if getattr(doc, "doctype", None) and frappe.db.exists("DocType", doc.doctype) else None
	for row in task.get("conditions") or []:
		df = meta.get_field(row.fieldname) if meta else None
		if not compare(_get(doc, row.fieldname), row.operator, row.value, df.fieldtype if df else None):
			return False
	expression = (task.condition_expression or "").strip()
	if expression:
		return bool(evaluate(expression, doc))
	return True


def _get(doc, path: str):
	if hasattr(doc, "get") and "." not in (path or ""):
		return doc.get(path)
	return sources.dig(doc if isinstance(doc, dict) else doc.as_dict(), path)


def evaluate(expression: str, doc):
	from frappe.utils.safe_exec import expression_safe_globals

	return frappe.safe_eval(expression, None, {
		"doc": doc if not isinstance(doc, dict) else frappe._dict(doc),
		"frappe": expression_safe_globals().get("frappe"),
	})


def compare(actual, operator: str, expected, fieldtype: str | None = None) -> bool:
	empty = actual in (None, "") or (isinstance(actual, list) and not actual)
	if operator == "is set":
		return not empty
	if operator == "is not set":
		return empty
	if operator == "contains":
		return str(expected or "").casefold() in str(actual or "").casefold()
	if operator == "in":
		options = [o.strip().casefold() for o in str(expected or "").split(",") if o.strip()]
		return str(actual if actual is not None else "").strip().casefold() in options
	numeric = fieldtype in NUMERIC or (fieldtype is None and isinstance(actual, int | float) and not isinstance(actual, bool))
	if fieldtype is None and not numeric and _is_number(actual) and _is_number(expected) and operator in ("<", "<=", ">", ">="):
		numeric = True
	if numeric:
		left, right = flt(actual), flt(expected)
	elif fieldtype in DATES:
		if empty:
			return operator == "!="
		left, right = get_datetime(actual), get_datetime(_today(expected))
	else:
		left, right = str(actual if actual is not None else ""), str(expected if expected is not None else "")
	return {
		"=": left == right, "!=": left != right, ">": left > right, ">=": left >= right,
		"<": left < right, "<=": left <= right,
	}.get(operator, False)


def _is_number(value) -> bool:
	try:
		float(value)
		return value not in (None, "") and not isinstance(value, bool)
	except (TypeError, ValueError):
		return False


def _today(value):
	return now_datetime() if str(value).strip().lower() in ("today", "now", "") else value


def record_title(doc) -> str:
	meta = frappe.get_meta(doc.doctype)
	title = doc.get(meta.title_field) if meta.title_field else None
	return str(title or doc.name)[:140]


def default_fields(meta) -> list[str]:
	picked = []
	if meta.title_field and meta.get_field(meta.title_field):
		picked.append(meta.title_field)
	for df in meta.fields:
		if len(picked) >= DEFAULT_FIELDS:
			break
		if df.fieldtype in NO_VALUE or df.fieldtype in TABLES or df.fieldtype in IMAGE_TYPES or df.hidden:
			continue
		if df.fieldtype in ("Password", "Code", "JSON", "Signature", "Geolocation", "Check", "Read Only"):
			continue
		if (df.in_list_view or df.bold or df.in_standard_filter or df.reqd) and df.fieldname not in picked:
			picked.append(df.fieldname)
	return picked


def selected_fields(task, meta) -> list[str]:
	return [f for f in _list(task.include_fields) if f] or default_fields(meta)


def _format(value, df) -> str:
	from frappe.utils import fmt_money, formatdate, format_datetime

	if value in (None, ""):
		return ""
	fieldtype = df.fieldtype if df else None
	if fieldtype == "Check":
		return _("Yes") if cint(value) else _("No")
	if fieldtype == "Date":
		return formatdate(value)
	if fieldtype == "Datetime":
		return format_datetime(value)
	if fieldtype == "Currency":
		return fmt_money(value)
	if fieldtype in ("Text Editor", "HTML Editor", "Markdown Editor", "Small Text", "Text", "Long Text"):
		return sources._clip(value, VALUE_LIMIT)
	if isinstance(value, float):
		return f"{value:g}"
	return sources._clip(value, VALUE_LIMIT)


def _summarise_table(rows, child_doctype: str) -> str:
	meta = frappe.get_meta(child_doctype)
	shown = [df for df in meta.fields if df.in_list_view and df.fieldtype not in NO_VALUE][:3]
	lines = []
	for row in (rows or [])[:5]:
		get = row.get if hasattr(row, "get") else dict(row).get
		parts = [_format(get(df.fieldname), df) for df in shown]
		lines.append(" / ".join(p for p in parts if p))
	more = f" (+{len(rows) - 5} more)" if len(rows or []) > 5 else ""
	return f"{len(rows or [])} rows: " + "; ".join(lines) + more if rows else ""


def record_facts(task, doc) -> list[tuple[str, str]]:
	meta = frappe.get_meta(doc.doctype)
	facts = []
	for fieldname in selected_fields(task, meta):
		if fieldname == "name":
			facts.append((_("ID"), str(doc.name)))
			continue
		df = meta.get_field(fieldname)
		if df and df.fieldtype in TABLES:
			if task.include_children:
				summary = _summarise_table(doc.get(fieldname), df.options)
				if summary:
					facts.append((_(df.label or fieldname), summary))
			continue
		value = _format(doc.get(fieldname), df)
		if value:
			facts.append((_(df.label) if df and df.label else fieldname.replace("_", " ").title(), value))
	return facts


def item_facts(task, item: dict) -> list[tuple[str, str]]:
	keys = [k for k in _list(task.include_fields) if k]
	if not keys:
		keys = ["title", "summary", "link", "published"] if task.trigger_type == FEED else [
			k for k, v in item.items() if not isinstance(v, dict | list)][:8]
	facts = []
	for key in keys:
		value = sources.dig(item, key)
		if isinstance(value, dict | list):
			value = json.dumps(value, default=str)
		value = sources._clip(value, VALUE_LIMIT)
		if value:
			facts.append((key.replace("_", " ").replace(".", " ").strip().capitalize(), value))
	return facts


class Skip(Exception):
	pass


def run_job(task: str, context: dict):
	frappe.set_user("Administrator")
	execute(task, context)


def _dedupe_key(task_name: str, key: str) -> str:
	return f"{task_name}:{hashlib.sha1(str(key).encode()).hexdigest()[:24]}"


def execute(task_name: str, context: dict) -> str | None:
	task = frappe.get_doc(DOCTYPE, task_name)
	if not task.enabled:
		return None
	run = frappe.get_doc({
		"doctype": RUN, "task": task.name, "status": QUEUED, "trigger_type": task.trigger_type,
		"ref_doctype": context.get("doctype"), "ref_name": context.get("name"),
		"item_title": (context.get("title") or "")[:140], "item_link": context.get("link"),
		"dedupe_key": _dedupe_key(task.name, context.get("key") or frappe.generate_hash()),
	})
	try:
		run.insert(ignore_permissions=True, ignore_links=True)
	except (frappe.UniqueValidationError, frappe.DuplicateEntryError):
		return None
	try:
		if reason := limit_reason(task, run):
			raise Skip(reason)
		record = load_record(context)
		facts = facts_for(task, context, record)
		if use_ai(task):
			from frappe_social_media.ai import task_writer

			task_writer.start(task, facts, context, run=run.name)
			_touch(task, QUEUED)
			return run.name
		finish(task, run, {"text": render(task, context, record, facts)}, context, record)
	except Skip as e:
		_set_run(run, SKIPPED, reason=str(e))
		_touch(task, SKIPPED)
	except Exception as e:
		fail(task, run, e)
	return run.name


def load_record(context: dict):
	if context.get("source") != "record" and not context.get("doctype"):
		return None
	if context.get("snapshot") is not None and not frappe.db.exists(context["doctype"], context["name"]):
		return frappe._dict({**context["snapshot"], "doctype": context["doctype"], "name": context["name"]})
	if not frappe.db.exists(context["doctype"], context["name"]):
		raise Skip(_("{0} {1} no longer exists.").format(_(context["doctype"]), context["name"]))
	return frappe.get_doc(context["doctype"], context["name"])


def facts_for(task, context: dict, record) -> list[tuple[str, str]]:
	if record is not None:
		if isinstance(record, dict):
			return _snapshot_facts(task, record)
		return record_facts(task, record)
	if context.get("item") is not None:
		return item_facts(task, context["item"])
	return []


def _snapshot_facts(task, record: dict) -> list[tuple[str, str]]:
	meta = frappe.get_meta(record["doctype"])
	facts = []
	for fieldname in selected_fields(task, meta):
		df = meta.get_field(fieldname)
		value = _format(record.get(fieldname), df) if not (df and df.fieldtype in TABLES) else ""
		if value:
			facts.append((_(df.label) if df else fieldname, value))
	return facts


def use_ai(task) -> bool:
	if not cint(task.use_ai):
		return False
	from frappe_social_media.ai.chat import is_enabled

	return is_enabled()


def limit_reason(task, run) -> str | None:
	cap = cint(task.daily_cap)
	if cap > 0:
		since = get_datetime(frappe.utils.nowdate())
		made = frappe.db.count(RUN, {"task": task.name, "status": ["in", MADE], "creation": [">=", since],
			"name": ["!=", run.name]})
		if made >= cap:
			return _("The daily limit of {0} posts is reached.").format(cap)
	days = cint(task.cooldown_days)
	if days > 0 and run.ref_doctype and run.ref_name:
		since = now_datetime() - timedelta(days=days)
		recent = frappe.db.get_value(RUN, {
			"task": task.name, "ref_doctype": run.ref_doctype, "ref_name": run.ref_name,
			"status": ["in", MADE], "creation": [">=", since], "name": ["!=", run.name],
		}, "creation", order_by="creation desc")
		if recent:
			return _("Already posted about this record {0}; the cooldown is {1} days.").format(
				frappe.utils.pretty_date(recent), days)
	return None


def template_context(task, context: dict, record, facts) -> dict:
	values = {"name": context.get("name")}
	if record is not None:
		meta = frappe.get_meta(context["doctype"])
		for fieldname in [*selected_fields(task, meta), *_list(task.image_fields)]:
			df = meta.get_field(fieldname)
			if df and df.fieldtype in TABLES:
				continue
			values[fieldname] = _plain(record.get(fieldname))
	return {
		"doc": frappe._dict(values), "item": frappe._dict(context.get("item") or {}),
		"fields": [{"label": label, "value": value} for label, value in facts],
		"task": frappe._dict({"name": task.task_name}),
	}


def default_template_text(facts, context: dict) -> str:
	lines = [value for _label, value in facts[:3]]
	if context.get("link") and context["link"] not in lines:
		lines.append(context["link"])
	return "\n".join(lines) or (context.get("title") or "")


def render(task, context: dict, record, facts) -> str:
	template = (task.template or "").strip()
	if not template:
		return default_template_text(facts, context)
	return render_template(template, template_context(task, context, record, facts)).strip()


def _jinja():
	from jinja2 import ChainableUndefined
	from jinja2.sandbox import ImmutableSandboxedEnvironment

	if not (env := getattr(frappe.local, "social_task_jinja", None)):
		env = ImmutableSandboxedEnvironment(undefined=ChainableUndefined, autoescape=False, cache_size=64)
		frappe.local.social_task_jinja = env
	return env


def check_template(template: str):
	from jinja2 import TemplateSyntaxError

	if "__" in template:
		frappe.throw(_("The template may not use names with two underscores."))
	try:
		_jinja().parse(template)
	except TemplateSyntaxError as e:
		frappe.throw(_("The template has an error on line {0}: {1}").format(e.lineno, e.message))


def render_template(template: str, context: dict) -> str:
	from jinja2 import TemplateError

	check_template(template)
	try:
		return _jinja().from_string(template).render(context)
	except TemplateError as e:
		frappe.throw(_("The template could not be filled in: {0}").format(e))


def account_ids(task) -> list[int]:
	wanted = [cint(a) for a in _list(task.accounts) if cint(a)]
	if not wanted:
		return []
	found = set(frappe.get_all("Social Account", filters={"name": ["in", wanted]}, pluck="name"))
	return [a for a in wanted if a in found]


def label_ids(task, extra: str | None = None) -> list[int]:
	ids = [cint(t) for t in _list(task.labels) if cint(t)]
	if extra:
		match = frappe.db.sql("select name from `tabSocial Tag` where lower(tag_name) = %s", extra.strip().lower())
		if match:
			ids.append(cint(match[0][0]))
	existing = set(frappe.get_all("Social Tag", filters={"name": ["in", ids or [0]]}, pluck="name"))
	return list(dict.fromkeys(i for i in ids if i in existing))


def image_urls(task, context: dict, record) -> list[str]:
	urls = []
	for field in _list(task.image_fields):
		if record is not None:
			value = record.get(field)
		else:
			value = sources.dig(context.get("item") or {}, field)
		if value and isinstance(value, str):
			urls.append(value.strip())
	if record is None and task.trigger_type == FEED and not _list(task.image_fields):
		image = (context.get("item") or {}).get("image")
		if image:
			urls.append(image)
	return list(dict.fromkeys(urls))[:4]


def media_for(task, context: dict, record) -> list[int]:
	ids = []
	for url in image_urls(task, context, record):
		try:
			media = media_from_url(url)
		except Exception:
			frappe.log_error(title=f"Social Media: task {task.task_name} could not add a picture")
			media = None
		if media:
			ids.append(cint(media))
	if not ids and cint(task.brand_logo):
		from frappe_social_media.ai import brand_kit

		logo = brand_kit.get_kit().logo_primary
		if logo:
			ids.append(cint(logo))
	return ids


def media_from_url(url: str):
	from frappe_social_media.core.media import MediaUploader, default_conversions, is_image

	if url.startswith(("/files/", "/private/files/")):
		file = frappe.get_doc("File", {"file_url": url})
		content, name = file.get_content(), file.file_name or url.rsplit("/", 1)[-1]
	elif url.startswith(("http://", "https://")):
		content, name = sources.fetch(url), url.split("?", 1)[0].rsplit("/", 1)[-1] or "image"
	else:
		return None
	uploader = MediaUploader(content, name)
	if not is_image(uploader.mime_type):
		return None
	return uploader.conversions(default_conversions()).upload_and_insert().name


def post_time(task, context: dict, record) -> datetime | None:
	from frappe_social_media.core.posting_times import next_open_slot

	now = util.utc_now()
	mode = task.schedule_mode or NEXT_SLOT
	if mode == NEXT_SLOT:
		slot = next_open_slot()
		return sources.to_utc_naive(slot) if slot else None
	if mode == AFTER_HOURS:
		return (now + timedelta(hours=flt(task.delay_hours) or 1)).replace(tzinfo=None, microsecond=0, second=0)
	at = sources._time(task.time_of_day)
	if mode == TIME_OF_DAY:
		local = util.to_local(now)
		when = local.replace(hour=at.hour, minute=at.minute, second=0, microsecond=0)
		if when <= local + timedelta(minutes=5):
			when += timedelta(days=1)
		return sources.to_utc_naive(when)
	if mode == FROM_FIELD:
		value = record.get(task.date_field) if record is not None and task.date_field else None
		if value is None and context.get("item"):
			value = sources.dig(context["item"], task.date_field)
		if not value:
			return None
		try:
			if isinstance(value, str) and len(value) <= 10 or (hasattr(value, "year") and not hasattr(value, "hour")):
				day = getdate(value)
				local = datetime(day.year, day.month, day.day, at.hour, at.minute)
			else:
				local = get_datetime(value)
		except Exception:
			return None
		return sources.to_utc_naive(local + timedelta(hours=flt(task.date_offset_hours)))
	return None


def finish(task, run, draft: dict, context: dict, record, ai_calls: int = 0, tokens: int = 0) -> str:
	from frappe_social_media.ai.tools import _version

	text = (draft.get("text") or "").strip()
	if not text:
		raise ValueError(_("The post came out empty."))
	accounts = account_ids(task)
	media = media_for(task, context, record)
	versions = [_version(0, text, media, True)]
	for item in draft.get("versions") or []:
		account = cint(item.get("account_id"))
		body = (item.get("text") or "").strip()
		if account in accounts and body and account not in [v["account_id"] for v in versions]:
			versions.append(_version(account, body, media))
	post = models.create_post(accounts, versions, tags=label_ids(task, draft.get("label")))
	post.db_set("social_task", task.name, update_modified=False)

	status, reason = DRAFTED, None
	mode = task.output_mode or DRAFT
	if mode != DRAFT and not accounts:
		reason = _("No accounts are chosen, so it was kept as a draft.")
	elif mode == SCHEDULE_POST:
		when = post_time(task, context, record)
		if when and when > util.utc_now().replace(tzinfo=None):
			models.set_scheduled(post, when)
			post.save(ignore_permissions=True)
			status = SCHEDULED
		else:
			reason = _("The time to post had passed or could not be worked out, so it was kept as a draft.")
	elif mode == POST_NOW:
		from frappe_social_media.core.publishing import publish_post

		models.set_scheduled(post, util.utc_now().replace(tzinfo=None, microsecond=0))
		post.save(ignore_permissions=True)
		publish_post(post.name)
		status = POSTED

	_set_run(run, status, reason=reason, post=post.name, ai_calls=ai_calls, tokens=tokens)
	task.reload()
	task.db_set({"posts_count": cint(task.posts_count) + 1, "failure_count": 0, "last_run_at": now_datetime(),
		"last_status": status}, update_modified=False)
	notify(task, post.name, status)
	models.refetch()
	return post.name


def notify(task, post: str, status: str):
	users = [u for u in _list(task.notify_users) if u and frappe.db.exists("User", u)]
	if not users:
		return
	from frappe.desk.doctype.notification_log.notification_log import enqueue_create_notification

	verb = {DRAFTED: _("drafted a post for you to approve"), SCHEDULED: _("scheduled a post"),
		POSTED: _("posted")}.get(status, status)
	enqueue_create_notification(users, {
		"type": "Alert", "document_type": "Social Post", "document_name": post, "from_user": "Administrator",
		"subject": _("Task {0} {1}").format(frappe.bold(task.task_name), verb),
		"link": f"/social/posts/{post}",
	})


def _set_run(run, status: str, **values):
	run.db_set({"status": status, **{k: v for k, v in values.items() if v is not None}}, update_modified=False)


def _touch(task, status: str):
	task.db_set({"last_run_at": now_datetime(), "last_status": status}, update_modified=False)


def fail(task, run, error):
	message = error_text(error)
	if run is not None:
		_set_run(run, FAILED, reason=message)
	record_failure(task, message, logged=True)


def error_text(error) -> str:
	if isinstance(error, frappe.ValidationError | sources.SourceError | ValueError):
		return frappe.utils.strip_html(str(error))[:500] or _("The task failed.")
	frappe.log_error(title="Social Media: task run failed")
	return _("Something went wrong while writing the post. The error has been logged.")


def record_failure(task, message: str, trigger: str | None = None, logged: bool = False):
	if not logged:
		frappe.get_doc({"doctype": RUN, "task": task.name, "status": FAILED, "trigger_type": trigger or task.trigger_type,
			"reason": message[:500], "dedupe_key": _dedupe_key(task.name, frappe.generate_hash())}).insert(
			ignore_permissions=True, ignore_links=True)
	task.reload()
	failures = cint(task.failure_count) + 1
	values = {"failure_count": failures, "last_run_at": now_datetime(), "last_status": FAILED}
	limit = cint(task.max_failures)
	if limit and failures >= limit:
		values.update({"enabled": 0, "paused_reason": _("Paused after {0} failures in a row. Last one: {1}").format(
			failures, message)[:1000]})
	task.db_set(values, update_modified=False)
	if values.get("enabled") == 0:
		clear_map()


def run_schedule(task, due: str):
	if not cint(task.pick_records) or not task.ref_doctype:
		execute(task.name, {"source": "schedule", "key": f"schedule:{due}", "title": _("Scheduled run")})
		return
	for name in pick_records(task):
		doc = frappe.get_doc(task.ref_doctype, name)
		execute(task.name, {"source": "record", "doctype": task.ref_doctype, "name": name, "event": "Schedule",
			"key": f"schedule:{due}:{name}", "title": record_title(doc)})


def pick_records(task, limit: int | None = None) -> list[str]:
	count = limit or max(cint(task.pick_count), 1)
	order = {"Oldest first": "creation asc", "Random": "rand()"}.get(task.pick_order, "creation desc")
	filters = [[task.ref_doctype, "name", "in", [str(n) for n in _list(task.records)]]] if (
		task.record_scope == "Specific records") else []
	recent = []
	if cint(task.cooldown_days) > 0:
		recent = frappe.get_all(RUN, filters={"task": task.name, "ref_doctype": task.ref_doctype, "status": ["in", MADE],
			"creation": [">=", now_datetime() - timedelta(days=cint(task.cooldown_days))]}, pluck="ref_name")
	if recent:
		filters.append([task.ref_doctype, "name", "not in", recent])
	picked = []
	for name in frappe.get_all(task.ref_doctype, filters=filters, pluck="name", order_by=order, limit=200):
		if condition_true(task, frappe.get_doc(task.ref_doctype, name)):
			picked.append(name)
			if len(picked) >= count:
				break
	return picked


def cleanup_runs():
	frappe.db.delete(RUN, {"creation": ["<", now_datetime() - timedelta(days=KEEP_RUNS_DAYS)]})


def validate_task(task):
	if task.trigger_type not in TRIGGERS:
		frappe.throw(_("Choose when the task runs."))
	if task.trigger_type == RECORD or (task.trigger_type == SCHEDULE and cint(task.pick_records)):
		if not task.ref_doctype:
			frappe.throw(_("Choose the kind of record the task watches."))
		if task.ref_doctype in app_doctypes():
			frappe.throw(_("A task cannot watch this app's own records."))
		meta = frappe.get_meta(task.ref_doctype)
		if meta.istable:
			frappe.throw(_("{0} is a table inside another record; choose the record itself.").format(task.ref_doctype))
		if task.has_value_changed("ref_doctype") or task.is_new():
			if not frappe.has_permission(task.ref_doctype, "read"):
				frappe.throw(_("You cannot read {0} records, so a task cannot watch them.").format(task.ref_doctype),
					frappe.PermissionError)
		if task.event in (SUBMITTED, CANCELLED) and not meta.is_submittable and task.trigger_type == RECORD:
			frappe.throw(_("{0} records are never submitted or cancelled.").format(task.ref_doctype))
		if task.event == CHANGED and task.trigger_type == RECORD and not _list(task.watch_fields):
			frappe.throw(_("Pick the fields to watch for changes."))
	if task.trigger_type == SCHEDULE and task.frequency == "Cron" and not sources.valid_cron((task.cron or "").strip()):
		frappe.throw(_("The cron expression is not valid."))
	if task.trigger_type == FEED:
		if not task.feed_url:
			frappe.throw(_("Give the link of the feed to watch."))
		try:
			sources.check_url(task.feed_url)
		except sources.SourceError as e:
			frappe.throw(str(e))
	if task.trigger_type == WEBHOOK and not task.get("webhook_token"):
		task.webhook_token = sources.new_token()
	for row in task.get("conditions") or []:
		if row.operator not in OPERATORS:
			frappe.throw(_("Unknown operator {0}.").format(row.operator))
	expression = (task.condition_expression or "").strip()
	if expression:
		if "__" in expression:
			frappe.throw(_("The condition may not use names with two underscores."))
		try:
			compile(expression, "<condition>", "eval")
		except SyntaxError as e:
			frappe.throw(_("The condition is not a valid expression: {0}").format(e.msg))
	if (task.template or "").strip():
		check_template(task.template)
	if task.output_mode == SCHEDULE_POST and task.schedule_mode == FROM_FIELD and not task.date_field:
		frappe.throw(_("Pick the date field the post's time comes from."))
	task.daily_cap = max(cint(task.daily_cap), 0)
	task.cooldown_days = max(cint(task.cooldown_days), 0)
	task.max_failures = max(cint(task.max_failures), 0)
	if task.enabled and task.has_value_changed("enabled"):
		task.paused_reason = None
		task.failure_count = 0
	if task.trigger_type in (SCHEDULE, FEED):
		if task.is_new() or task.has_value_changed("enabled") or any(task.has_value_changed(f) for f in (
			"trigger_type", "frequency", "run_time", "weekdays", "month_day", "cron", "feed_interval", "feed_url")):
			task.next_run_at = util.utc_now().replace(tzinfo=None, microsecond=0) if task.trigger_type == FEED else (
				sources.next_run(task))
		if task.has_value_changed("feed_url") and not task.is_new():
			task.feed_seen = None
	else:
		task.next_run_at = None
