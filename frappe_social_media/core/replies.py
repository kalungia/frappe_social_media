# Copyright (c) 2026, Abraham Kalungi
# License: AGPL-3.0. See license.txt

import json
from datetime import timedelta

import frappe
from frappe import _
from frappe.utils import cint

from frappe_social_media.core import util
from frappe_social_media.core.providers import get_provider_class
from frappe_social_media.core.providers.base import ConnectionLost, ProviderResponse, parse_time
from frappe_social_media.core.publishing import (
	_account_is_service_active,
	rate_limit_expiration,
	store_rate_limit_exceeded,
)

DOCTYPE = "Social Reply"
SYNC = "Social Reply Sync"
SETTINGS = "Social Media Settings"
AUTO_DRAFT_FIELD = "draft_replies_automatically"

TO_ANSWER, ANSWERED, SKIPPED = "To answer", "Answered", "Skipped"
STATUSES = (TO_ANSWER, ANSWERED, SKIPPED)
WINDOW_DAYS = 30
RANGES = {"24h": 1, "48h": 2, "7d": 7, "30d": 30}
DEFAULT_RANGE = "7d"
PAGE_LIMIT = 300
TEXT_LIMIT = 5000

QUEUE = "long"
JOB_TIMEOUT = 20 * 60
JOB = "frappe_social_media.core.replies.fetch_job"
JOB_ID = "social-replies-fetch"
RUNNING_KEY = "social_replies_fetching"
ACCOUNT_FIELDS = ["name", "provider", "provider_id", "account_name", "username", "data", "authorized", "media"]
REPLY_FIELDS = [
	"name", "account", "provider", "post", "provider_post_id", "post_text", "post_url", "post_created_at",
	"comment_id", "parent_comment_id", "author_name", "author_handle", "author_avatar", "comment_text",
	"commented_at", "status", "draft_status", "drafted_reply", "suggest_skip", "skip_reason", "posted_reply",
	"posted_at", "error",
]


def _commit():
	if not frappe.flags.in_test:
		frappe.db.commit()  # nosemgrep


def auto_draft() -> bool:
	value = frappe.db.sql("select value from tabSingles where doctype=%s and field=%s", (SETTINGS, AUTO_DRAFT_FIELD))
	return True if not value or value[0][0] in (None, "") else bool(cint(value[0][0]))


def set_auto_draft(on: bool):
	frappe.db.set_single_value(SETTINGS, AUTO_DRAFT_FIELD, 1 if on else 0)


def to_answer_count() -> int:
	since = (util.utc_now() - timedelta(days=WINDOW_DAYS)).replace(tzinfo=None)
	return frappe.db.count(DOCTYPE, {"status": TO_ANSWER, "commented_at": [">=", since]})


def unavailable_reason(provider: str) -> str | None:
	provider_class = get_provider_class(provider)
	if not provider_class:
		return _("Replies aren't available for this network.")
	return provider_class.replies_unavailable


def _provider(account: dict):
	from frappe_social_media.core.providers.manager import connect_account

	return connect_account(account)


def _account(name) -> dict:
	row = frappe.db.get_value("Social Account", cint(name), ACCOUNT_FIELDS, as_dict=True)
	if not row:
		frappe.throw(_("The account was removed."), frappe.DoesNotExistError)
	return row


def _network(account: dict) -> str:
	provider_class = get_provider_class(account["provider"])
	return provider_class.name() if provider_class else account["provider"]


def error_message(response: ProviderResponse) -> str:
	context = response.context
	candidates = []
	if isinstance(context, dict):
		error = context.get("error")
		if isinstance(error, dict):
			candidates += [error.get("error_user_msg"), error.get("message")]
		candidates += [error if isinstance(error, str) else None, context.get("message"), context.get("error_description")]
	elif isinstance(context, list):
		candidates += [item for item in context if isinstance(item, str)]
	message = next((str(c) for c in candidates if c), "")
	if message in ("access_token_expired", ""):
		return ""
	return util.str_limit(message, 300)


def schedule():
	enqueue_fetch()


def enqueue_fetch(notify: bool = False) -> bool:
	from frappe.utils.background_jobs import is_job_enqueued

	if is_job_enqueued(JOB_ID):
		return False
	frappe.cache.set_value(RUNNING_KEY, 1, expires_in_sec=JOB_TIMEOUT)
	frappe.enqueue(JOB, queue=QUEUE, job_id=JOB_ID, deduplicate=True, timeout=JOB_TIMEOUT, notify=notify)
	return True


def is_fetching() -> bool:
	return bool(frappe.cache.get_value(RUNNING_KEY))


def fetch_job(notify: bool = False):
	new = []
	try:
		new = fetch_accounts()
	finally:
		frappe.cache.delete_value(RUNNING_KEY)
		_commit()
		if new or notify:
			frappe.publish_realtime("social_media_refetch", {}, after_commit=False)
	if new and auto_draft():
		from frappe_social_media.ai import replies as ai_replies

		ai_replies.enqueue_drafts()


def fetch_accounts(names: list | None = None) -> list[str]:
	filters = {"authorized": 1}
	if names is not None:
		filters["name"] = ["in", names]
	new = []
	for account in frappe.get_all("Social Account", filters=filters, fields=ACCOUNT_FIELDS, order_by="creation asc"):
		if unavailable_reason(account["provider"]) or not _account_is_service_active(account):
			continue
		new += fetch_account(account)
		_commit()
	return new


def _sync(account_name) -> "frappe.model.document.Document":
	if frappe.db.exists(SYNC, str(account_name)):
		return frappe.get_doc(SYNC, str(account_name))
	return frappe.get_doc({"doctype": SYNC, "account": account_name, "state": "{}"})


def fetch_account(account: dict) -> list[str]:
	sync = _sync(account["name"])
	if wait := rate_limit_expiration(account):
		sync.error = _("{0} asked us to slow down. Replies are read again in {1} minutes.").format(
			_network(account), max(1, wait // 60))
		sync.save(ignore_permissions=True)
		return []

	from frappe_social_media.core.accounts import stored_access_token

	if not stored_access_token(account["name"]):
		sync.update({"error": _("{0} has no sign-in. Reconnect it to read replies.").format(account["account_name"]),
			"needs_reconnect": 1})
		sync.save(ignore_permissions=True)
		return []

	state = frappe.parse_json(sync.state or "{}") or {}
	since = util.utc_now() - timedelta(days=WINDOW_DAYS)
	provider = None
	new, error, reconnect = [], None, False
	try:
		provider = _provider(account)
		response = provider.get_replies(since, state)
	except ConnectionLost:
		response, error = None, _("Couldn't reach {0}. Replies are read again in 15 minutes.").format(_network(account))
	except Exception:
		frappe.log_error(title=f"Replies: fetching {account['provider']} account {account['name']} failed")
		response, error = None, _("Something went wrong reading replies from {0}.").format(_network(account))

	if response is not None:
		if response.is_unauthorized():
			from frappe_social_media.core.accounts import set_unauthorized

			set_unauthorized(account["name"])
			error, reconnect = _("{0} signed this account out. Reconnect it to read replies.").format(_network(account)), True
		elif response.has_exceeded_rate_limit():
			store_rate_limit_exceeded(account, response.retry_after, response.is_app_level())
			error = _("{0} asked us to slow down. Replies are read again later.").format(_network(account))
		elif response.has_error():
			reconnect = provider.is_permission_error(response)
			error = (
				_("Reconnect this account so it may read and answer replies.") if reconnect
				else error_message(response) or _("{0} didn't answer as expected.").format(_network(account))
			)
		else:
			new = store(account, response.context)
			state = response.get("state") if isinstance(response.get("state"), dict) else state
			sync.last_fetched_at = util.utc_now().replace(tzinfo=None)
			if response.rate_limit_about_to_be_exceeded and response.retry_after:
				store_rate_limit_exceeded(account, response.retry_after, response.is_app_level())

	try:
		reconnect = reconnect or bool(provider and provider.lacks_reply_permission())
	except Exception:
		pass
	sync.update({"state": json.dumps(state), "error": error, "needs_reconnect": 1 if reconnect else 0})
	sync.save(ignore_permissions=True)
	return new


def _naive(value):
	parsed = parse_time(value) if not hasattr(value, "tzinfo") else value
	if not parsed:
		return None
	return util.as_utc(parsed).replace(tzinfo=None, microsecond=0)


def store(account: dict, context: dict) -> list[str]:
	posts = {str(p["id"]): p for p in context.get("posts") or []}
	comments = [c for c in context.get("comments") or [] if c.get("id")]
	if not comments:
		return []

	post_ids = list({str(c["post_id"]) for c in comments})
	app_posts = dict(frappe.get_all("Social Post Account", filters={
		"account": account["name"], "provider_post_id": ["in", post_ids], "parenttype": "Social Post",
	}, fields=["provider_post_id", "parent"], as_list=True))
	existing = {
		row.comment_id: row for row in frappe.get_all(DOCTYPE, filters={
			"account": account["name"], "comment_id": ["in", [str(c["id"]) for c in comments]],
		}, fields=["name", "comment_id", "status", "posted_reply"])
	}

	new = []
	for comment in comments:
		post = posts.get(str(comment["post_id"])) or {}
		values = {
			"provider": account["provider"],
			"provider_post_id": str(comment["post_id"]),
			"post": app_posts.get(str(comment["post_id"])),
			"post_text": util.str_limit(post.get("text") or "", TEXT_LIMIT),
			"post_url": post.get("url"),
			"post_created_at": _naive(post.get("created_at")),
			"parent_comment_id": comment.get("parent_id"),
			"author_id": util.str_limit(str(comment.get("author_id") or ""), 140, ""),
			"author_name": util.str_limit(comment.get("author_name") or "", 140, ""),
			"author_handle": util.str_limit(comment.get("author_handle") or "", 140, ""),
			"author_avatar": comment.get("author_avatar"),
			"comment_text": util.str_limit(comment.get("text") or "", TEXT_LIMIT),
			"commented_at": _naive(comment.get("created_at")) or util.utc_now().replace(tzinfo=None, microsecond=0),
			"network_data": json.dumps(comment.get("data") or {}),
		}
		answer = comment.get("answer") or {}
		row = existing.get(str(comment["id"]))
		if comment.get("answered") and (not row or row.status == TO_ANSWER):
			values["status"] = ANSWERED
			if not (row and row.posted_reply):
				values.update({
					"posted_reply": answer.get("text"),
					"posted_reply_id": answer.get("id"),
					"posted_at": _naive(answer.get("created_at")),
				})
		if row:
			frappe.db.set_value(DOCTYPE, row.name, values, update_modified=False)
			continue
		doc = frappe.get_doc({
			"doctype": DOCTYPE, "account": account["name"], "comment_id": str(comment["id"]),
			"status": values.pop("status", TO_ANSWER), **values,
		}).insert(ignore_permissions=True)
		if doc.status == TO_ANSWER:
			new.append(doc.name)
	return new


def get(name: str):
	if not frappe.db.exists(DOCTYPE, name):
		frappe.throw(_("This reply is gone. Use Update to read replies again."), frappe.DoesNotExistError)
	return frappe.get_doc(DOCTYPE, name)


def max_length(provider: str) -> int:
	provider_class = get_provider_class(provider)
	limit = provider_class.post_configs({}).max_text["default"] if provider_class else TEXT_LIMIT
	return {"youtube": 10000, "gbp": 4096, "instagram": 2200, "facebook_page": 8000}.get(provider, limit)


def post_reply(name: str, text: str) -> dict:
	text = (text or "").strip()
	if not text:
		frappe.throw(_("Write an answer first."))
	doc = get(name)
	if len(text) > max_length(doc.provider):
		frappe.throw(_("The answer is too long for {0}: {1} characters at most.").format(
			_network({"provider": doc.provider}), max_length(doc.provider)))
	from frappe.utils.synchronization import filelock

	with filelock(f"social-reply-{doc.name}", timeout=60):
		return _post(doc, text)


def _post(doc, text: str) -> dict:
	doc.reload()
	if doc.status == ANSWERED and doc.posted_reply_id:
		return {"ok": True, "reply": doc.name}

	account = _account(doc.account)
	comment = doc.as_dict()
	comment["data"] = frappe.parse_json(doc.network_data or "{}") or {}
	provider, error = None, None
	try:
		provider = _provider(account)
		response = provider.post_reply(comment, text)
	except ConnectionLost:
		response = None
		error = _("Couldn't reach {0}. Try again.").format(_network(account))
	except Exception:
		frappe.log_error(title=f"Replies: posting to {account['provider']} failed", reference_doctype=DOCTYPE,
			reference_name=doc.name)
		response, error = None, _("Something went wrong posting the answer.")

	if response is not None:
		error = _post_error(account, provider, response)
	if error:
		doc.db_set({"error": error, "drafted_reply": text}, update_modified=False)
		_commit()
		return {"ok": False, "error": error}
	doc.db_set({
		"status": ANSWERED,
		"drafted_reply": text,
		"posted_reply": text,
		"posted_reply_id": str(response.id or ""),
		"posted_at": util.utc_now().replace(tzinfo=None, microsecond=0),
		"error": None,
	})
	_commit()
	return {"ok": True, "reply": doc.name}


def _post_error(account: dict, provider, response: ProviderResponse) -> str | None:
	network = _network(account)
	if response.is_ok():
		return None
	if response.is_unauthorized():
		from frappe_social_media.core.accounts import set_unauthorized

		set_unauthorized(account["name"])
		return _("{0} signed this account out. Reconnect it in Accounts, then post again.").format(network)
	if response.has_exceeded_rate_limit():
		store_rate_limit_exceeded(account, response.retry_after, response.is_app_level())
		return _("{0} asked us to slow down. Try again in a few minutes.").format(network)
	if provider is not None and provider.is_permission_error(response):
		sync = _sync(account["name"])
		sync.needs_reconnect = 1
		sync.save(ignore_permissions=True)
		return _("This account was connected before answering was possible. Reconnect it in Accounts, then post again.")
	return error_message(response) or _("{0} didn't take the answer.").format(network)


def set_status(name: str, status: str):
	if status not in STATUSES:
		frappe.throw(_("Unknown status."))
	doc = get(name)
	if doc.status == ANSWERED and doc.posted_reply_id and status != ANSWERED:
		frappe.throw(_("This comment is already answered on the network."))
	doc.db_set({"status": status, "error": None})


def save_draft(name: str, text: str):
	get(name).db_set({"drafted_reply": util.str_limit((text or "").strip(), TEXT_LIMIT, ""), "suggest_skip": 0,
		"draft_status": "Drafted"})


def _range_start(key: str):
	return (util.utc_now() - timedelta(days=RANGES.get(key, RANGES[DEFAULT_RANGE]))).replace(tzinfo=None)


def counts(range_key: str) -> dict:
	rows = frappe.get_all(DOCTYPE, filters={"commented_at": [">=", _range_start(range_key)]},
		fields=["status", {"COUNT": "*", "as": "count"}], group_by="status")
	by_status = {row.status: row.count for row in rows}
	return {"to_answer": by_status.get(TO_ANSWER, 0), "answered": by_status.get(ANSWERED, 0),
		"skipped": by_status.get(SKIPPED, 0)}


def _iso(value) -> str | None:
	value = util.as_utc(value)
	return value.isoformat() if value else None


def reply_resource(row: dict) -> dict:
	return {
		"id": row["name"],
		"status": row["status"],
		"author": {"name": row["author_name"] or row["author_handle"] or _("Someone"), "handle": row["author_handle"],
			"avatar": row["author_avatar"]},
		"text": row["comment_text"] or "",
		"is_reply": bool(row.get("parent_comment_id")),
		"commented_at": _iso(row["commented_at"]),
		"draft": {
			"text": row["drafted_reply"] or "",
			"status": row["draft_status"] or "",
			"suggest_skip": bool(row["suggest_skip"]),
			"reason": row["skip_reason"] or "",
		},
		"posted": {"text": row["posted_reply"], "at": _iso(row["posted_at"])} if row["posted_reply"] else None,
		"error": row["error"],
		"max_length": max_length(row["provider"]),
	}


def groups(range_key: str, status: str) -> list[dict]:
	rows = frappe.get_all(DOCTYPE, filters={"status": status, "commented_at": [">=", _range_start(range_key)]},
		fields=REPLY_FIELDS, order_by="commented_at desc", limit=PAGE_LIMIT)
	if not rows:
		return []
	from frappe_social_media.core.resources import account_resource

	account_rows = frappe.get_all("Social Account", filters={"name": ["in", list({r.account for r in rows})]},
		fields=["name", "uuid", "account_name", "username", "provider", "provider_id", "media", "data", "authorized",
			"creation"])
	accounts = {str(a.name): account_resource(a) for a in account_rows}
	grouped: dict[tuple, dict] = {}
	for row in rows:
		account = accounts.get(str(row.account))
		if not account:
			continue
		key = (str(row.account), row.provider_post_id)
		group = grouped.get(key)
		if not group:
			group = grouped[key] = {
				"key": f"{row.account}:{row.provider_post_id}",
				"account": {k: account[k] for k in ("id", "name", "username", "image", "provider", "provider_name")},
				"post": row.post,
				"text": row.post_text or "",
				"url": row.post_url,
				"published_at": _iso(row.post_created_at),
				"is_reviews": row.provider == "gbp",
				"replies": [],
			}
		group["replies"].append(reply_resource(row))
	for group in grouped.values():
		group["replies"].reverse()
	return list(grouped.values())


def status_info() -> dict:
	syncs = {str(s.account): s for s in frappe.get_all(SYNC, fields=["account", "last_fetched_at", "error", "needs_reconnect"])}
	accounts = frappe.get_all("Social Account", fields=["name", "account_name", "provider", "authorized"], order_by="creation asc")
	unavailable, notices = {}, []
	for account in accounts:
		reason = unavailable_reason(account.provider)
		if reason:
			unavailable.setdefault(account.provider, reason)
			continue
		sync = syncs.get(str(account.name))
		network = _network(account)
		if not account.authorized:
			notices.append({"account": account.account_name, "network": network, "provider": account.provider,
				"kind": "reconnect", "message": _("{0} needs to be reconnected to read replies.").format(account.account_name)})
		elif sync and sync.needs_reconnect:
			notices.append({"account": account.account_name, "network": network, "provider": account.provider,
				"kind": "reconnect", "message": _("Reconnect {0} on {1} so it may read and answer replies.").format(
					account.account_name, network)})
		elif sync and sync.error:
			notices.append({"account": account.account_name, "network": network, "provider": account.provider,
				"kind": "error", "message": f"{account.account_name}: {sync.error}"})
	fetched = [s.last_fetched_at for s in syncs.values() if s.last_fetched_at]
	return {
		"updated_at": _iso(max(fetched)) if fetched else None,
		"fetching": is_fetching(),
		"notices": notices,
		"unavailable": [{"provider": p, "message": m} for p, m in unavailable.items()],
		"has_accounts": any(not unavailable_reason(a.provider) for a in accounts),
	}
