# Copyright (c) 2026, Abraham Kalungi
# License: AGPL-3.0. See license.txt

import json
import time
from datetime import UTC, datetime, timedelta

import frappe
from frappe.utils import cint

from frappe_social_media.core.providers.base import ERROR, ConnectionLost, ProviderResponse
from frappe_social_media.core.publishing import (
	RETRY_UNTIL,
	_account_is_service_active,
	rate_limit_expiration,
	store_rate_limit_exceeded,
)

QUEUE = "long"
JOB_TIMEOUT = 25 * 60
RUNNER = "frappe_social_media.core.imports.run_import_job"
RELEASES = "social_media_import_releases"
ACCOUNT_FIELDS = ["name", "provider", "provider_id", "account_name", "username", "data", "authorized"]

POSTS_PERIOD_DAYS = 90
MASTODON_PAGE_SIZE = 40

FACEBOOK_INSIGHT_TYPES = {
	"page_engaged_users": 1,
	"page_post_engagements": 2,
	"page_posts_impressions": 3,
	"page_media_view": 4,
}

METRIC_KEYS = {
	"twitter": ["likes", "replies", "retweets", "impressions"],
	"mastodon": ["replies", "reblogs", "favourites"],
	"pixelfed": ["replies", "reblogs", "favourites"],
	"bluesky": ["likes", "reposts", "replies", "quotes"],
}


def _utc_now() -> datetime:
	return datetime.now(UTC)


def _parse_utc(value) -> datetime:
	from dateutil import parser

	parsed = parser.isoparse(str(value)) if "T" in str(value) else parser.parse(str(value))
	if parsed.tzinfo is None:
		parsed = parsed.replace(tzinfo=UTC)
	return parsed.astimezone(UTC)


def _within_period(created_at) -> bool:
	return _parse_utc(created_at) > _utc_now() - timedelta(days=POSTS_PERIOD_DAYS)


def _dumps(value) -> str:
	return json.dumps(value, separators=(",", ":"))


def _lock_account(account_id: int):
	frappe.db.sql("select name from `tabSocial Account` where name = %s for update", account_id)


def _upsert(doctype: str, rows: list[dict], unique_by: list[str], update: list[str]):
	if not rows:
		return
	account_id = rows[0]["account"]
	_lock_account(account_id)
	lookup = unique_by[1]
	existing = {}
	for record in frappe.get_all(doctype, filters={"account": account_id, lookup: ["in", list({r[lookup] for r in rows})]},
		fields=["name", *unique_by]):
		existing[tuple(str(record[k]) for k in unique_by)] = record["name"]
	for row in rows:
		key = tuple(str(row[k]) for k in unique_by)
		if name := existing.get(key):
			frappe.db.set_value(doctype, name, {f: row[f] for f in update})
		else:
			doc = frappe.get_doc({"doctype": doctype, **row}).insert(ignore_permissions=True)
			existing[key] = doc.name


def _update_or_create_audience(account_id: int, total):
	_upsert("Social Account Audience", [{
		"account": account_id, "date": _utc_now().date().isoformat(), "total": cint(total),
	}], ["account", "date"], ["total"])


def _store_posts(account: dict, posts: list[dict]):
	_upsert("Social Imported Post", [{"account": account["name"], **p} for p in posts],
		["account", "provider_post_id"], ["content", "metrics"])
	from frappe_social_media.core.overview import record_views

	record_views(account["name"], account["provider"])


def _twitter_posts_fetch(provider, account, params):
	if provider.get_tier() == "free":
		return None
	return provider.get_user_tweet_timeline(account["provider_id"], params.get("pagination_next_token") or "")


def _twitter_posts_store(account, response):
	posts = []
	for item in response.get("data") or []:
		m = item.get("public_metrics") or {}
		posts.append({
			"provider_post_id": str(item["id"]),
			"content": _dumps({"text": item.get("text") or ""}),
			"metrics": _dumps({
				"user_profile_clicks": cint(m.get("user_profile_clicks")),
				"impressions": cint(m.get("impression_count")),
				"likes": cint(m.get("like_count")),
				"replies": cint(m.get("reply_count")),
				"retweets": cint(m.get("retweet_count")),
			}),
			"created_at": _parse_utc(item["created_at"]).replace(tzinfo=None, microsecond=0),
		})
	_store_posts(account, posts)
	if token := response.get("meta.next_token"):
		return {"pagination_next_token": token}, 60
	return None


def _statuses_fetch(provider, account, params):
	return provider.get_user_statuses(account["provider_id"], params.get("max_id") or "")


def _statuses_store(account, response):
	statuses = [s for s in (response.get("data") or []) if _within_period(s["created_at"])]
	_store_posts(account, [{
		"provider_post_id": str(s["id"]),
		"content": _dumps({"text": s.get("content") or ""}),
		"metrics": _dumps({
			"replies": cint(s.get("replies_count")),
			"reblogs": cint(s.get("reblogs_count")),
			"favourites": cint(s.get("favourites_count")),
		}),
		"created_at": _parse_utc(s["created_at"]).date(),
	} for s in statuses])
	if len(statuses) >= MASTODON_PAGE_SIZE:
		return {"max_id": str(statuses[-1]["id"])}, 15 * 60
	return None


def _bluesky_posts_fetch(provider, account, params):
	return provider.get_author_feed(params.get("cursor") or "")


def _bluesky_posts_store(account, response):
	feed = response.get("feed") or []
	posts = [i for i in feed if not i.get("reason") and ((i.get("post") or {}).get("record") or {}).get("createdAt")
		and _within_period(i["post"]["record"]["createdAt"])]
	_store_posts(account, [{
		"provider_post_id": i["post"]["uri"],
		"content": _dumps({"text": i["post"]["record"].get("text") or ""}),
		"metrics": _dumps({
			"likes": cint(i["post"].get("likeCount")),
			"reposts": cint(i["post"].get("repostCount")),
			"replies": cint(i["post"].get("replyCount")),
			"quotes": cint(i["post"].get("quoteCount")),
		}),
		"created_at": _parse_utc(i["post"]["record"]["createdAt"]).date(),
	} for i in posts])
	cursor = response.get("cursor")
	if cursor and feed and len(posts) == len(feed):
		return {"cursor": cursor}, 60
	return None


def _facebook_insights_fetch(provider, account, params):
	return provider.get_page_insights()


def _facebook_insights_store(account, response):
	rows = []
	for insight in response.get("data") or []:
		insight_type = FACEBOOK_INSIGHT_TYPES.get(str(insight.get("name") or "").lower())
		if insight_type is None:
			continue
		for item in insight.get("values") or []:
			value = item.get("value")
			rows.append({
				"account": account["name"],
				"type": insight_type,
				"date": _parse_utc(item["end_time"]).date().isoformat(),
				"value": sum(cint(v) for v in value.values()) if isinstance(value, dict) else cint(value),
			})
	for insight_type in {r["type"] for r in rows}:
		_upsert("Social Facebook Insight", [r for r in rows if r["type"] == insight_type],
			["account", "date", "type"], ["value"])
	return None


def _metrics_fetch(provider, account, params):
	return provider.get_account_metrics()


def _page_audience_fetch(provider, account, params):
	return provider.get_page_audience()


def _audience_store(key: str):
	def store(account, response):
		_update_or_create_audience(account["name"], response.get(key))
	return store


JOBS = {
	"twitter_posts": (_twitter_posts_fetch, _twitter_posts_store),
	"facebook_insights": (_facebook_insights_fetch, _facebook_insights_store),
	"mastodon_posts": (_statuses_fetch, _statuses_store),
	"pixelfed_posts": (_statuses_fetch, _statuses_store),
	"bluesky_posts": (_bluesky_posts_fetch, _bluesky_posts_store),
	"twitter_followers": (_metrics_fetch, _audience_store("followers_count")),
	"facebook_page_followers": (_page_audience_fetch, _audience_store("followers_count")),
	"mastodon_followers": (_metrics_fetch, _audience_store("followers_count")),
	"pixelfed_followers": (_metrics_fetch, _audience_store("followers_count")),
	"bluesky_followers": (_metrics_fetch, _audience_store("followers")),
	"instagram_followers": (_metrics_fetch, _audience_store("followers_count")),
	"threads_followers": (_metrics_fetch, _audience_store("followers_count")),
	"linkedin_page_followers": (_metrics_fetch, _audience_store("followers_count")),
	"tiktok_followers": (_metrics_fetch, _audience_store("follower_count")),
	"youtube_followers": (_metrics_fetch, _audience_store("followers_count")),
}

DATA_JOBS = {
	"twitter": "twitter_posts",
	"facebook_page": "facebook_insights",
	"mastodon": "mastodon_posts",
	"pixelfed": "pixelfed_posts",
	"bluesky": "bluesky_posts",
}
AUDIENCE_JOBS = {
	"twitter": "twitter_followers",
	"facebook_page": "facebook_page_followers",
	"mastodon": "mastodon_followers",
	"pixelfed": "pixelfed_followers",
	"bluesky": "bluesky_followers",
	"instagram": "instagram_followers",
	"threads": "threads_followers",
	"linkedin_page": "linkedin_page_followers",
	"tiktok": "tiktok_followers",
	"youtube": "youtube_followers",
}


def _job_id(job: str, account_id: int, params: dict | None) -> str:
	suffix = ""
	if params:
		import hashlib

		suffix = "::" + hashlib.sha1(_dumps(params).encode()).hexdigest()[:16]
	return f"social_media_import::{job}::{account_id}{suffix}"


def dispatch(job: str, account_id, params: dict | None = None, delay: int = 0, since: int | None = None):
	account_id = cint(account_id)
	params = params or {}
	job_id = _job_id(job, account_id, params)
	if delay and delay > 0:
		frappe.cache.hset(RELEASES, job_id, {
			"job": job, "account": account_id, "params": params,
			"at": int(time.time()) + int(delay), "since": since,
		})
		return
	frappe.enqueue(RUNNER, queue=QUEUE, timeout=JOB_TIMEOUT, job_id=job_id, deduplicate=True,
		enqueue_after_commit=True, job=job, account=account_id, params=params, since=since)


def _capture(job: str, account_id: int, response: ProviderResponse):
	frappe.log_error(title=f"Social Media: import {job} failed", message=frappe.as_json({
		"account": account_id, "status": response.status, "context": response.context,
	}), reference_doctype="Social Account", reference_name=str(account_id))


def run_import_job(job: str, account, params: dict | None = None, since: int | None = None):
	account_id = cint(account)
	try:
		_run(job, account_id, params or {}, since)
		frappe.db.commit()  # nosemgrep
		_clear_overview()
	except Exception:
		frappe.db.rollback()
		frappe.log_error(title=f"Social Media: import {job} failed", reference_doctype="Social Account",
			reference_name=str(account_id))


def _run(job: str, account_id: int, params: dict, since: int | None):
	fetch, store = JOBS[job]
	account = frappe.db.get_value("Social Account", account_id, ACCOUNT_FIELDS, as_dict=True)
	if not account:
		return

	started = since or int(time.time())
	if time.time() - started > RETRY_UNTIL:
		frappe.log_error(title=f"Social Media: import {job} gave up",
			message=f"Account {account_id}: still rate limited 24 hours after the first attempt.",
			reference_doctype="Social Account", reference_name=str(account_id))
		return

	if not account.authorized:
		return
	if not _account_is_service_active(account):
		return

	if retry_after := rate_limit_expiration(account):
		dispatch(job, account_id, params, retry_after, started)
		return

	from frappe_social_media.core.providers.manager import connect_account

	try:
		response = fetch(connect_account(account), account, params)
	except ConnectionLost:
		response = ProviderResponse(ERROR, ["The connection to the social network was lost."])
	if response is None:
		return

	if response.is_unauthorized():
		from frappe_social_media.core.accounts import set_unauthorized

		set_unauthorized(account.name)
		_capture(job, account_id, response)
		return

	if response.has_exceeded_rate_limit():
		store_rate_limit_exceeded(account, response.retry_after, response.is_app_level())
		dispatch(job, account_id, params, response.retry_after or 1, started)
		return

	if response.rate_limit_about_to_be_exceeded:
		store_rate_limit_exceeded(account, response.retry_after, response.is_app_level())

	if response.has_error():
		_capture(job, account_id, response)
		return

	if next_page := store(account, response):
		next_params, delay = next_page
		dispatch(job, account_id, next_params, delay)


def _clear_overview():
	from frappe_social_media.core.overview import clear_cache

	clear_cache()


def process_metrics_job(account):
	account_id = cint(account)
	try:
		_process_metrics(account_id)
		frappe.db.commit()  # nosemgrep
		_clear_overview()
	except Exception:
		frappe.db.rollback()
		frappe.log_error(title="Social Media: processing metrics failed", reference_doctype="Social Account",
			reference_name=str(account_id))


def _process_metrics(account_id: int):
	provider = frappe.db.get_value("Social Account", account_id, "provider")
	keys = METRIC_KEYS.get(provider)
	if not keys:
		return
	sums = ", ".join(f"sum(json_extract(metrics, '$.{k}')) as `{k}`" for k in keys)
	items = frappe.db.sql(
		f"""select date(created_at) as date, {sums} from `tabSocial Imported Post`
		where account = %s and created_at is not null group by date(created_at)""",
		account_id, as_dict=True,
	)
	_upsert("Social Account Metric", [{
		"account": account_id,
		"date": str(item.date),
		"data": _dumps({k: cint(item.get(k)) for k in keys}),
	} for item in items], ["account", "date"], ["data"])


def _accounts(accounts=None) -> list[dict]:
	filters = {}
	if accounts not in (None, "", []):
		ids = accounts if isinstance(accounts, list | tuple) else str(accounts).split(",")
		filters["name"] = ["in", [cint(i) for i in ids]]
	return frappe.get_all("Social Account", filters=filters, fields=["name", "provider"], order_by="name asc")


def import_account_data(accounts=None, now: bool = False):
	for account in _accounts(accounts):
		if job := DATA_JOBS.get(account.provider):
			run_import_job(job, account.name) if now else dispatch(job, account.name)


def import_account_audience(accounts=None, now: bool = False):
	for account in _accounts(accounts):
		if job := AUDIENCE_JOBS.get(account.provider):
			run_import_job(job, account.name) if now else dispatch(job, account.name)


def process_metrics(accounts=None, now: bool = False):
	for account in _accounts(accounts):
		if account.provider not in METRIC_KEYS:
			continue
		if now:
			process_metrics_job(account.name)
		else:
			frappe.enqueue("frappe_social_media.core.imports.process_metrics_job", queue=QUEUE, timeout=JOB_TIMEOUT,
				job_id=f"social_media_process_metrics::{cint(account.name)}", deduplicate=True,
				enqueue_after_commit=True, account=cint(account.name))


def handle_account_imports(account):
	import_account_audience(account, now=True)
	import_account_data(account, now=True)
	process_metrics(account, now=True)


def dispatch_released_jobs():
	try:
		releases = frappe.cache.hgetall(RELEASES)
	except Exception:
		return
	now = int(time.time())
	for key, release in releases.items():
		if int(release.get("at") or 0) > now:
			continue
		key = key.decode() if isinstance(key, bytes) else key
		frappe.cache.hdel(RELEASES, key)
		dispatch(release["job"], release["account"], release.get("params"), 0, release.get("since"))
	frappe.db.commit()  # nosemgrep
