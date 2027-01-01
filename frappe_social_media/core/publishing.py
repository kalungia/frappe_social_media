# Copyright (c) 2026, Abraham Kalungi
# License: AGPL-3.0. See license.txt

import html
import re
import time

import frappe
from frappe.utils import cint

from frappe_social_media.core import models, util
from frappe_social_media.core.providers import get_provider_class
from frappe_social_media.core.providers.base import ERROR, ConnectionLost, ProviderResponse

JOB = "frappe_social_media.core.publishing.account_publish_post_job"
QUEUE = "long"
JOB_TIMEOUT = 25 * 60
RETRY_UNTIL = 24 * 60 * 60
RELEASE = "publish_release"
LAST_SCHEDULE_RUN = "social_media_last_schedule_run"
UNEXPECTED_ERROR = "An unexpected error interrupted the publishing."

ROW_FIELDS = ["name", "parent", "account", "provider_post_id", "data", "errors", "idx"]


def _json(value):
	if value in (None, ""):
		return None
	return frappe.parse_json(value) if isinstance(value, str) else value


def _rows(post_name: str, for_update: bool = False) -> list[dict]:
	return frappe.db.sql(
		f"""select name, parent, account, provider_post_id, data, errors, idx
		from `tabSocial Post Account` where parent=%s and parenttype='Social Post'
		order by idx asc {'for update' if for_update else ''}""",
		post_name, as_dict=True,
	)


def _row(post_name: str, account_id) -> dict | None:
	rows = frappe.get_all("Social Post Account", fields=ROW_FIELDS,
		filters={"parent": post_name, "parenttype": "Social Post", "account": cint(account_id)}, limit=1)
	return rows[0] if rows else None


def _update_row(row_name: str, values: dict):
	frappe.db.set_value("Social Post Account", row_name, values, update_modified=False)


def set_schedule_processing(post_name: str):
	frappe.db.set_value("Social Post", post_name, "schedule_status", models.PROCESSING)


def set_published(post_name: str):
	frappe.db.set_value("Social Post", post_name, {
		"status": models.PUBLISHED,
		"published_at": util.utc_now().replace(tzinfo=None, microsecond=0),
		"schedule_status": models.PROCESSED,
	})


def set_failed(post_name: str):
	frappe.db.set_value("Social Post", post_name, {"status": models.FAILED, "schedule_status": models.PROCESSED})


def insert_provider_data(row: dict, response: ProviderResponse):
	data = response.data
	_update_row(row["name"], {
		"provider_post_id": str(response.id) if response.id is not None else None,
		"data": frappe.as_json(data) if data else None,
		"errors": None,
	})


def insert_errors(row: dict, errors):
	_update_row(row["name"], {"errors": frappe.as_json(errors)})


def reset_publish_results(post_name: str):
	for row in _rows(post_name):
		_update_row(row["name"], {"provider_post_id": None, "data": None, "errors": None})


def has_errors(post_name: str) -> bool:
	return any(row.get("errors") for row in _rows(post_name))


def is_published_on(row: dict | None) -> bool:
	return bool(row and row.get("provider_post_id"))


def publish_state(row: dict) -> dict:
	return (_json(row.get("data")) or {}).get("publish_state") or {}


def store_publish_state(row: dict, state: dict):
	data = {"publish_state": state}
	release = (_json(row.get("data")) or {}).get(RELEASE)
	if release:
		data[RELEASE] = release
	_update_row(row["name"], {"data": frappe.as_json(data)})
	row["data"] = frappe.as_json(data)


def _release(row: dict, delay: int):
	data = _json(frappe.db.get_value("Social Post Account", row["name"], "data")) or {}
	previous = data.get(RELEASE) or {}
	now = int(time.time())
	data[RELEASE] = {"at": now + max(0, int(delay or 0)), "since": previous.get("since") or row.get("_started") or now}
	_update_row(row["name"], {"data": frappe.as_json(data)})


def _take_release(row: dict) -> dict | None:
	data = _json(row.get("data")) or {}
	release = data.pop(RELEASE, None)
	if release is not None:
		_update_row(row["name"], {"data": frappe.as_json(data) if data else None})
		row["data"] = frappe.as_json(data) if data else None
	return release


def _is_settled(row: dict) -> bool:
	if row.get("provider_post_id"):
		return True
	released = bool((_json(row.get("data")) or {}).get(RELEASE))
	return bool(row.get("errors")) and not released


def _platform(provider: str) -> str:
	return "meta" if provider == "facebook_page" else provider


def rate_limit_cache_key(account: dict, app_level: bool = False) -> str:
	if app_level:
		return f"social_media-{_platform(account['provider'])}-api-limit"
	return f"social_media-{account['name']}-api-limit"


def rate_limit_expiration(account: dict) -> int | None:
	for key in (rate_limit_cache_key(account, True), rate_limit_cache_key(account)):
		timestamp = frappe.cache.get_value(key)
		if timestamp and int(timestamp) > time.time():
			return int(timestamp) - int(time.time())
	return None


def store_rate_limit_exceeded(account: dict, seconds: int, app_level: bool = False):
	seconds = max(1, int(seconds or 0))
	frappe.cache.set_value(rate_limit_cache_key(account, app_level), int(time.time()) + seconds, expires_in_sec=seconds)


def version_content(post, account_id) -> list[dict]:
	versions = post.versions
	version = next((v for v in versions if cint(v.account_id) == cint(account_id) and not v.is_original), None) \
		or next((v for v in versions if cint(v.account_id) == cint(account_id)), None)
	if not version:
		version = next((v for v in versions if v.is_original), None)
		if not version:
			return []
	return _json(version.content) or []


def version_options(post, account_id, provider: str) -> dict:
	versions = post.versions
	version = next((v for v in versions if cint(v.account_id) == cint(account_id)), None) \
		or next((v for v in versions if v.is_original), None)
	if not version:
		return {}
	from frappe_social_media.core.resources import version_options as stored_options

	return stored_options({"content": version.content}).get(provider) or {}


def format_body(text: str | None) -> str:
	if not text:
		return ""
	result = re.sub(r"<div></div>", "\n", text, flags=re.I)
	result = re.sub(r"<div>", "\n", result, flags=re.I)
	result = re.sub(r"</div>", "", result, flags=re.I)
	if result.startswith("\n"):
		result = result[1:]
	return re.sub(r"<[^>]*>", "", html.unescape(result))


def publish_post(post_name: str):
	post = frappe.db.get_value("Social Post", post_name, ["name", "schedule_status"], as_dict=True, for_update=True)
	if not post or post.schedule_status == models.PROCESSING:
		return

	reset_publish_results(post_name)
	set_schedule_processing(post_name)

	rows = _rows(post_name)
	for row in rows:
		_dispatch(post_name, row["account"])
	if not rows:
		_finish(post_name)
	models.refetch()


def _job_id(post_name: str, account_id) -> str:
	return f"social_media_publish::{post_name}::{cint(account_id)}"


def _dispatch(post_name: str, account_id):
	frappe.enqueue(
		JOB,
		queue=QUEUE,
		timeout=JOB_TIMEOUT,
		job_id=_job_id(post_name, account_id),
		deduplicate=True,
		enqueue_after_commit=True,
		post_name=post_name,
		account_id=cint(account_id),
	)


def account_publish_post(account: dict, post, row: dict) -> ProviderResponse:
	from frappe_social_media.core.providers.media import format_media
	from frappe_social_media.core.providers.manager import connect_account

	content = version_content(post, account["name"])
	if not content:
		errors = ["This account version has no content."]
		insert_errors(row, errors)
		return ProviderResponse(ERROR, errors)

	first = content[0] or {}
	try:
		response = connect_account(account).publish_post(
			format_body(first.get("body")),
			format_media(first.get("media") or []),
			{**version_options(post, account["name"], account["provider"]), "resume": publish_state(row)},
		)
	except ConnectionLost:
		response = ProviderResponse(ERROR, ["The connection to the social network was lost."])

	if response.resume_state:
		store_publish_state(row, response.resume_state)

	if response.is_pending():
		return response

	if response.has_error():
		insert_errors(row, response.context)
		return response

	insert_provider_data(row, response)
	return response


def _account_is_service_active(account: dict) -> bool:
	provider_class = get_provider_class(account["provider"])
	if not provider_class:
		return False
	if account["provider"] in ("mastodon", "pixelfed"):
		return True
	return provider_class.is_service_active()


def account_publish_post_job(post_name: str, account_id: int):
	try:
		_handle(post_name, cint(account_id))
		frappe.db.commit()  # nosemgrep
	except Exception:
		frappe.db.rollback()
		frappe.log_error(title="Social Media: publishing failed")
		_failed(post_name, cint(account_id))
	_finish(post_name)


def _handle(post_name: str, account_id: int):
	if not frappe.db.exists("Social Post", post_name):
		return
	post = frappe.get_doc("Social Post", post_name)
	row = _row(post_name, account_id)
	account = frappe.db.get_value("Social Account", account_id,
		["name", "provider", "provider_id", "account_name", "username", "data", "authorized"], as_dict=True)
	if not row or not account:
		return

	if models.is_in_history(post):
		return

	if is_published_on(row):
		return

	release = _take_release(row)
	if release and release.get("since") and time.time() - int(release["since"]) > RETRY_UNTIL:
		insert_errors(row, [UNEXPECTED_ERROR])
		return
	row["_started"] = (release or {}).get("since") or int(time.time())

	if not _account_is_service_active(account):
		insert_errors(row, ["Service disabled"])
		return

	if not account.authorized:
		insert_errors(row, ["Access token expired"])
		return

	if retry_after := rate_limit_expiration(account):
		_release(row, retry_after)
		return

	response = account_publish_post(account, post, row)

	if response.is_unauthorized():
		from frappe_social_media.core.accounts import set_unauthorized

		set_unauthorized(account.name)
		return

	if response.has_exceeded_rate_limit():
		store_rate_limit_exceeded(account, response.retry_after, response.is_app_level())
		_release(row, response.retry_after)
		return

	if response.rate_limit_about_to_be_exceeded:
		store_rate_limit_exceeded(account, response.retry_after, response.is_app_level())

	if response.is_pending():
		_release(row, response.retry_after)
		return


def _failed(post_name: str, account_id: int):
	try:
		row = _row(post_name, account_id)
		if not row or is_published_on(row):
			return
		data = _json(row.get("data")) or {}
		data.pop(RELEASE, None)
		_update_row(row["name"], {"errors": frappe.as_json([UNEXPECTED_ERROR]), "data": frappe.as_json(data) if data else None})
		frappe.db.commit()  # nosemgrep
	except Exception:
		frappe.db.rollback()
		frappe.log_error(title="Social Media: could not record the publishing error")


def _finish(post_name: str):
	try:
		post = frappe.db.get_value("Social Post", post_name, ["name", "schedule_status"], as_dict=True, for_update=True)
		if not post or post.schedule_status != models.PROCESSING:
			frappe.db.commit()  # nosemgrep
			return
		rows = _rows(post_name, for_update=True)
		if not all(_is_settled(row) for row in rows):
			frappe.db.commit()  # nosemgrep
			return
		if any(row.get("errors") for row in rows):
			set_failed(post_name)
		else:
			set_published(post_name)
		models.refetch()
		frappe.db.commit()  # nosemgrep
	except Exception:
		frappe.db.rollback()
		frappe.log_error(title="Social Media: could not finish the publishing")


def run_scheduled_posts():
	frappe.cache.set_value(LAST_SCHEDULE_RUN, int(time.time()))

	now = util.utc_now().replace(tzinfo=None)
	for name in frappe.get_all("Social Post", pluck="name", order_by="scheduled_at asc", filters={
		"status": models.SCHEDULED,
		"schedule_status": models.PENDING,
		"scheduled_at": ["<=", now],
	}):
		publish_post(name)
		frappe.db.commit()  # nosemgrep

	dispatch_released_jobs()
	frappe.db.commit()  # nosemgrep


def dispatch_released_jobs():
	rows = frappe.db.sql(
		"""select pa.name, pa.parent, pa.account, pa.data
		from `tabSocial Post Account` pa
		join `tabSocial Post` p on p.name = pa.parent
		where pa.parenttype = 'Social Post' and p.schedule_status = %s and pa.data like %s""",
		(models.PROCESSING, f"%{RELEASE}%"), as_dict=True,
	)
	now = int(time.time())
	for row in rows:
		release = (_json(row["data"]) or {}).get(RELEASE) or {}
		if int(release.get("at") or 0) <= now:
			_dispatch(row["parent"], row["account"])
