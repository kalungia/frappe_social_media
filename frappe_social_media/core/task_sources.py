# Copyright (c) 2026, Abraham Kalungi
# License: AGPL-3.0. See license.txt

import hashlib
import hmac
import ipaddress
import json
import socket
from datetime import datetime, timedelta
from urllib.parse import urljoin, urlparse
from xml.etree import ElementTree
from zoneinfo import ZoneInfo

import frappe
import requests
from croniter import croniter
from frappe import _
from frappe.rate_limiter import rate_limit
from frappe.utils import cint

from frappe_social_media.core import util

DOCTYPE = "Social Task"
SCHEDULE, FEED, WEBHOOK = "Schedule", "Feed", "Webhook"
FEED_EVERY = {"15 minutes": 15, "Hourly": 60, "Daily": 24 * 60}
WEEKDAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
SEEN_LIMIT = 300
NEW_PER_CHECK = 5
FETCH_LIMIT = 5 * 1024 * 1024
TIMEOUT = 15
ITEM_TEXT = 1000
WEBHOOK_BODY_LIMIT = 20 * 1024


class SourceError(Exception):
	pass


def cron_expression(task) -> str | None:
	at = _time(task.run_time)
	if task.frequency == "Cron":
		return (task.cron or "").strip() or None
	if task.frequency == "Daily":
		return f"{at.minute} {at.hour} * * *"
	if task.frequency == "Monthly":
		day = min(max(cint(task.month_day) or 1, 1), 28)
		return f"{at.minute} {at.hour} {day} * *"
	days = [d for d in (task.weekdays or "").lower().replace(" ", "").split(",") if d in WEEKDAYS] or ["mon"]
	return f"{at.minute} {at.hour} * * {','.join(days)}"


def _time(value):
	if not value:
		return datetime.min.replace(hour=9).time()
	if isinstance(value, timedelta):
		return (datetime.min + value).time()
	text = str(value)
	parts = [cint(p) for p in text.split(":")[:2]] + [0]
	return datetime.min.replace(hour=parts[0] % 24, minute=parts[1] % 60).time()


def valid_cron(expression: str) -> bool:
	return bool(expression) and croniter.is_valid(expression)


def next_run(task, after: datetime | None = None) -> datetime | None:
	after = util.as_utc(after) if after else util.utc_now()
	if task.trigger_type == FEED:
		return (after + timedelta(minutes=FEED_EVERY.get(task.feed_interval, 60))).replace(tzinfo=None, microsecond=0)
	if task.trigger_type != SCHEDULE:
		return None
	expression = cron_expression(task)
	if not valid_cron(expression):
		return None
	local = croniter(expression, after.astimezone(util.tz())).get_next(datetime)
	return local.astimezone(ZoneInfo("UTC")).replace(tzinfo=None)


def run_due():
	now = util.utc_now().replace(tzinfo=None)
	due = frappe.get_all(DOCTYPE, filters={
		"enabled": 1, "trigger_type": ["in", [SCHEDULE, FEED]], "next_run_at": ["<=", now],
	}, fields=["name", "next_run_at"], limit=50)
	for row in due:
		task = frappe.get_doc(DOCTYPE, row.name)
		task.db_set("next_run_at", next_run(task, now), update_modified=False)
		frappe.enqueue("frappe_social_media.core.task_sources.due_job", queue="default", task=row.name,
			due=str(row.next_run_at), job_id=f"social_task_due::{row.name}", deduplicate=True,
			enqueue_after_commit=True)


def due_job(task: str, due: str | None = None):
	from frappe_social_media.core import social_tasks

	frappe.set_user("Administrator")
	doc = frappe.get_doc(DOCTYPE, task)
	if not doc.enabled:
		return
	try:
		if doc.trigger_type == FEED:
			check_feed(doc)
		else:
			social_tasks.run_schedule(doc, due or str(util.utc_now().replace(tzinfo=None)))
	except SourceError as e:
		social_tasks.record_failure(doc, str(e), trigger=doc.trigger_type)
	except Exception:
		frappe.log_error(title=f"Social Media: task {doc.task_name} failed")
		social_tasks.record_failure(doc, _("Something went wrong. The error has been logged."), trigger=doc.trigger_type)


def _public_host(host: str) -> bool:
	try:
		infos = socket.getaddrinfo(host, None)
	except socket.gaierror:
		raise SourceError(_("The address {0} could not be found.").format(host)) from None
	return all(ipaddress.ip_address(info[4][0]).is_global for info in infos)


def check_url(url: str) -> str:
	url = (url or "").strip()
	parsed = urlparse(url)
	if parsed.scheme not in ("http", "https") or not parsed.hostname:
		raise SourceError(_("The link must be a full web address, like https://example.com/feed."))
	if not util.is_public_domain_url(url) or not _public_host(parsed.hostname):
		raise SourceError(_("The link must point to a public website."))
	return url


def fetch(url: str) -> bytes:
	for _hop in range(4):
		check_url(url)
		try:
			response = requests.get(url, timeout=TIMEOUT, stream=True, allow_redirects=False,
				headers={"User-Agent": "FrappeSocialMedia/1.0 (+feed reader)",
					"Accept": "application/rss+xml, application/atom+xml, application/json, text/xml, */*"})
		except requests.RequestException as e:
			raise SourceError(_("The link could not be reached: {0}").format(type(e).__name__)) from None
		if response.status_code in (301, 302, 303, 307, 308) and response.headers.get("Location"):
			url = urljoin(url, response.headers["Location"])
			continue
		if not response.ok:
			raise SourceError(_("The link answered with error {0}.").format(response.status_code))
		content = b""
		for chunk in response.iter_content(64 * 1024):
			content += chunk
			if len(content) > FETCH_LIMIT:
				raise SourceError(_("The feed is larger than 5 MB."))
		return content
	raise SourceError(_("The link redirects too many times."))


def _clip(text, limit: int = ITEM_TEXT) -> str:
	text = " ".join(util.remove_html_tags(str(text or "")).split())
	return text if len(text) <= limit else text[: limit - 1].rsplit(" ", 1)[0] + "…"


def _local(tag: str) -> str:
	return tag.rsplit("}", 1)[-1].lower() if isinstance(tag, str) else ""


def _child(node, *names):
	for child in node:
		if _local(child.tag) in names:
			return child
	return None


def _text(node, *names) -> str:
	child = _child(node, *names)
	return (child.text or "").strip() if child is not None and child.text else ""


def parse_xml_feed(content: bytes) -> list[dict]:
	head = content[:4096].lower()
	if b"<!entity" in head:
		raise SourceError(_("The feed uses XML entities, which are not allowed."))
	try:
		root = ElementTree.fromstring(content)
	except ElementTree.ParseError as e:
		raise SourceError(_("The feed is not valid RSS or Atom: {0}").format(e)) from None
	nodes = [n for n in root.iter() if _local(n.tag) in ("item", "entry")]
	items = []
	for node in nodes:
		link = _text(node, "link")
		if not link:
			anchor = next((c for c in node if _local(c.tag) == "link" and c.get("rel", "alternate") == "alternate"), None)
			link = anchor.get("href", "") if anchor is not None else ""
		image = ""
		for child in node.iter():
			name = _local(child.tag)
			if name in ("enclosure", "content", "thumbnail") and (child.get("type", "") or "image").startswith("image") and child.get("url"):
				image = child.get("url")
				break
		item = {
			"id": _text(node, "guid", "id") or link or _text(node, "title"),
			"title": _clip(_text(node, "title"), 300),
			"summary": _clip(_text(node, "description", "summary", "encoded", "content")),
			"link": link,
			"published": _text(node, "pubdate", "published", "updated", "date"),
			"image": image,
		}
		if item["id"]:
			items.append(item)
	return items


def dig(data, path: str | None):
	current = data
	for part in [p for p in (path or "").split(".") if p]:
		if isinstance(current, dict):
			current = current.get(part)
		elif isinstance(current, list) and part.isdigit() and int(part) < len(current):
			current = current[int(part)]
		else:
			return None
	return current


def parse_json_feed(content: bytes, items_path: str | None, id_field: str | None) -> list[dict]:
	try:
		data = json.loads(content)
	except ValueError:
		raise SourceError(_("The link did not answer with JSON.")) from None
	rows = dig(data, items_path)
	if rows is None and not items_path and isinstance(data, dict):
		rows = data.get("items")
	if not isinstance(rows, list):
		raise SourceError(_("No list of items at “{0}” in the JSON.").format(items_path or "(top level)"))
	items = []
	for row in rows:
		if not isinstance(row, dict):
			continue
		key = dig(row, id_field) if id_field else None
		key = key or row.get("id") or row.get("guid") or row.get("url") or row.get("link")
		if not key:
			key = hashlib.sha1(json.dumps(row, sort_keys=True, default=str).encode()).hexdigest()
		items.append({**row, "id": str(key)})
	return items


def read_feed(task) -> list[dict]:
	content = fetch(task.feed_url)
	if task.feed_format == "JSON":
		return parse_json_feed(content, task.json_items_path, task.json_id_field)
	return parse_xml_feed(content)


def item_title(item: dict) -> str:
	return _clip(item.get("title") or item.get("name") or item.get("subject") or item.get("id"), 140)


def check_feed(task):
	from frappe_social_media.core import social_tasks

	items = read_feed(task)
	seen_before = task.feed_seen
	seen = json.loads(seen_before) if seen_before else []
	known = set(seen)
	fresh = [item for item in items if item["id"] not in known]
	seen = [item["id"] for item in items] + [key for key in seen if key not in {i["id"] for i in items}]
	task.db_set("feed_seen", json.dumps(seen[:SEEN_LIMIT]), update_modified=False)
	if task.failure_count:
		task.db_set("failure_count", 0, update_modified=False)
	if seen_before is None or seen_before == "":
		return []
	for item in list(reversed(fresh))[-NEW_PER_CHECK:]:
		social_tasks.execute(task.name, {
			"source": "feed", "key": f"feed:{item['id']}", "item": item, "title": item_title(item),
			"link": item.get("link") or item.get("url"),
		})
	return fresh


def webhook_url(task_name: str) -> str:
	return frappe.utils.get_url(f"/api/method/frappe_social_media.core.task_sources.webhook?task={task_name}")


def _body() -> dict:
	request = frappe.request
	raw = request.get_data(cache=True) if request else b""
	if len(raw or b"") > WEBHOOK_BODY_LIMIT:
		frappe.throw(_("The body is larger than 20 KB."), frappe.ValidationError)
	if raw:
		try:
			data = json.loads(raw)
		except ValueError:
			data = None
		if isinstance(data, dict):
			return data
		if isinstance(data, list):
			return {"items": data}
	return {k: v for k, v in frappe.form_dict.items() if k not in ("cmd", "task", "token")}


def token_matches(task_name: str | None, token: str | None) -> bool:
	if not task_name or not token or not isinstance(task_name, str):
		return False
	row = frappe.db.get_value(DOCTYPE, task_name, ["trigger_type", "enabled"], as_dict=True)
	from frappe.utils.password import get_decrypted_password

	secret = get_decrypted_password(DOCTYPE, task_name, "webhook_token", raise_exception=False) if row else None
	ok = hmac.compare_digest((secret or "-" * 32).encode(), str(token).encode())
	return bool(ok and row and row.trigger_type == WEBHOOK)


@frappe.whitelist(allow_guest=True, methods=["POST"])
@rate_limit(limit=60, seconds=60)
def webhook(task: str | None = None, token: str | None = None):
	args = frappe.request.args if frappe.request else {}
	task = task or args.get("task")
	token = (frappe.get_request_header("X-Task-Token") or token or args.get("token") or "").strip()
	if not token_matches(task, token):
		frappe.throw(_("Not permitted"), frappe.PermissionError)
	if not frappe.db.get_value(DOCTYPE, task, "enabled"):
		return {"ok": False, "message": "The task is paused."}
	body = _body()
	key = body.get("id") or body.get("event_id") or hashlib.sha1(
		json.dumps(body, sort_keys=True, default=str).encode()).hexdigest()
	frappe.enqueue("frappe_social_media.core.social_tasks.run_job", queue="default", task=task, context={
		"source": "webhook", "key": f"webhook:{key}", "item": body, "title": item_title(body) if body else "",
		"link": body.get("link") or body.get("url"),
	}, enqueue_after_commit=True)
	return {"ok": True}


def new_token() -> str:
	return frappe.generate_hash(length=32)


def to_utc_naive(local: datetime) -> datetime:
	if local.tzinfo is None:
		local = local.replace(tzinfo=util.tz())
	return local.astimezone(ZoneInfo("UTC")).replace(tzinfo=None, microsecond=0)
