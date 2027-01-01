# Copyright (c) 2026, Abraham Kalungi
# License: AGPL-3.0. See license.txt

from dataclasses import dataclass, field
from typing import Any

from frappe_social_media.core.settings import Settings  # noqa: F401

PROVIDER_OPTIONS = {
	"twitter": {"simultaneous": False, "chars": 280, "photos": 4, "videos": 1, "gifs": 1, "mix": False},
	"facebook_page": {"simultaneous": True, "chars": 5000, "photos": 10, "videos": 1, "gifs": 1, "mix": False},
	"mastodon": {"simultaneous": True, "chars": 500, "photos": 4, "videos": 1, "gifs": 1, "mix": False},
	"bluesky": {"simultaneous": True, "chars": 300, "photos": 4, "videos": 1, "gifs": 1, "mix": False},
	"pixelfed": {"simultaneous": True, "chars": 2000, "media": 20, "mix": True},
}


class PostConfigs:

	def __init__(self):
		self.simultaneous = True
		self.min_text = {"default": 0}
		self.max_text = {"default": 500}
		self.min_photos = {"default": 0}
		self.max_photos = {"default": 4}
		self.min_videos = {"default": 0}
		self.max_videos = {"default": 1}
		self.min_gifs = {"default": 0}
		self.max_gifs = {"default": 1}
		self.allow_mixing = {"default": False}
		self.text_operator = {"default": "or"}

	@staticmethod
	def _set(target: dict, value, kind="default"):
		target[kind] = value if value is not None else target["default"]

	def configure(self, *, simultaneous=None, min_text=None, max_text=None, min_media=None, max_photos=None,
		max_videos=None, max_gifs=None, allow_mixing=None, text_operator=None):
		if simultaneous is not None:
			self.simultaneous = simultaneous
		for attr, value in (("min_text", min_text), ("max_text", max_text), ("max_photos", max_photos),
			("max_videos", max_videos), ("max_gifs", max_gifs), ("allow_mixing", allow_mixing),
			("text_operator", text_operator)):
			if value is not None:
				self._set(getattr(self, attr), value)
		if min_media is not None:
			for attr in ("min_photos", "min_videos", "min_gifs"):
				self._set(getattr(self, attr), min_media)
		return self

	def as_dict(self) -> dict:
		return {
			"simultaneous_posting": self.simultaneous,
			"text_char_limit": {"min": self.min_text, "max": self.max_text},
			"media_limit": {
				"min": {"photos": self.min_photos, "videos": self.min_videos, "gifs": self.min_gifs},
				"max": {
					"photos": self.max_photos,
					"videos": self.max_videos,
					"gifs": self.max_gifs,
					"allow_mixing": self.allow_mixing,
				},
			},
			"media_text_requirement_operator": self.text_operator,
		}


def standard_post_configs(provider: str) -> PostConfigs:
	o = PROVIDER_OPTIONS[provider]
	return PostConfigs().configure(
		simultaneous=o["simultaneous"], min_text=1, max_text=o["chars"], min_media=1,
		max_photos=o["photos"], max_videos=o["videos"], max_gifs=o["gifs"], allow_mixing=o["mix"],
	)


OK = "ok"
ERROR = "error"
UNAUTHORIZED = "unauthorized"
EXCEEDED_RATE_LIMIT = "exceeded_rate_limit"
NO_CONTENT = "no_content"
PENDING = "pending"


def _dig(data, key: str):
	current = data
	for part in str(key).split("."):
		if isinstance(current, dict) and part in current:
			current = current[part]
		elif isinstance(current, list) and part.isdigit() and int(part) < len(current):
			current = current[int(part)]
		else:
			return None
	return current


def _wrap(context) -> dict | list:
	if context is None:
		return []
	if isinstance(context, dict | list):
		return context
	return [context]


@dataclass
class ProviderResponse:

	status: str = OK
	context: Any = field(default_factory=dict)
	retry_after: int = 0
	rate_limit_about_to_be_exceeded: bool = False
	app_level: bool = False
	resume_state: dict = field(default_factory=dict)

	def get(self, key: str, default=None):
		value = _dig(self.context, key)
		return default if value is None else value

	@property
	def id(self):
		return self.get("id")

	@property
	def data(self):
		return self.get("data")

	def is_ok(self) -> bool:
		return self.status == OK

	def is_pending(self) -> bool:
		return self.status == PENDING

	def has_error(self) -> bool:
		return not self.is_ok() and not self.is_pending()

	def is_unauthorized(self) -> bool:
		return self.status == UNAUTHORIZED

	def has_exceeded_rate_limit(self) -> bool:
		return self.status == EXCEEDED_RATE_LIMIT

	def is_app_level(self) -> bool:
		return self.app_level

	def with_resume_state(self, state: dict):
		self.resume_state = state or {}
		return self

	def use_context(self, value):
		self.context = value
		return self

	@classmethod
	def ok(cls, context=None):
		return cls(OK, _wrap(context) if context is not None else {})

	@classmethod
	def error(cls, context=None):
		return cls(ERROR, _wrap(context))

	@classmethod
	def unauthorized(cls, context=None):
		return cls(UNAUTHORIZED, _wrap(context if context is not None else ["access_token_expired"]))

	@classmethod
	def exceeded_rate_limit(cls, retry_after: int = 0, context=None):
		return cls(EXCEEDED_RATE_LIMIT, _wrap(context), retry_after)


class ConnectionLost(Exception):
	pass


class MediaProcessingError(Exception):
	pass


DEFAULT_RETRY_AFTER = 5 * 60
ACCESS_TOKEN_SESSION_NAME = "provider_access_token"


class SocialProvider:

	key: str = ""
	display_name: str = ""
	service_name: str | None = None

	only_user_account: bool = True
	callback_response_keys: list[str] = []
	refresh_lock_seconds: int = 30
	refresh_lead_time_minutes: int = 12

	def __init__(self, config: dict | None = None, values: dict | None = None, access_token: dict | None = None,
		request=None):
		self.config = config or {}
		self.client_id = self.config.get("client_id") or ""
		self.client_secret = self.config.get("client_secret") or ""
		self.redirect_url = self.config.get("redirect") or ""
		self.values = values or {}
		self.access_token = access_token or {}
		self.request = request

	@classmethod
	def name(cls) -> str:
		return cls.display_name

	@classmethod
	def post_configs(cls, account_data: dict | None = None) -> PostConfigs:
		return standard_post_configs(cls.key)

	@classmethod
	def external_post_url(cls, account: dict, provider_post_id: str) -> str:
		return "#"

	@classmethod
	def external_account_url(cls, account: dict) -> str:
		return ""

	@classmethod
	def is_service_active(cls) -> bool:
		from frappe_social_media.core.services import ServiceManager

		return ServiceManager.is_active(cls.service_name) if cls.service_name else True

	def identifier(self) -> str:
		return self.key

	def is_only_user_account(self) -> bool:
		return self.only_user_account

	def get_callback_response(self) -> dict:
		query = (self.request.all() if self.request else {}) or {}
		return {k: query[k] for k in self.callback_response_keys if k in query}

	@staticmethod
	def response(status: str, context=None, rate_limit_about_to_be_exceeded=False, retry_after: int = 0,
		app_level=False) -> ProviderResponse:
		return ProviderResponse(status, _wrap(context) if context is not None else [], int(retry_after or 0),
			bool(rate_limit_about_to_be_exceeded), bool(app_level))

	def pending_response(self, state: dict, retry_after: int = 0) -> ProviderResponse:
		return self.response(PENDING, [], retry_after=retry_after).with_resume_state(state)

	@staticmethod
	def rate_limit_exceed_context(retry_after: int, custom_text: str | None = None) -> dict:
		from datetime import timedelta

		from frappe_social_media.core.util import utc_now

		return {
			"rate_limit_exceed": True,
			"message": custom_text or "The rate limit has been exceeded",
			"next_attempt_at": (utc_now() + timedelta(seconds=int(retry_after or 0))).strftime("%Y-%m-%d %H:%M"),
		}

	@staticmethod
	def upload_budget_exhausted(started_at: float) -> bool:
		import time

		return time.monotonic() - started_at >= 120

	def retry_lost_connection(self, state: dict) -> ProviderResponse:
		lost = int(state.get("lost_connections") or 0) + 1
		if lost > 3:
			return self.response(ERROR, ["The connection to the social network was lost."])
		return self.pending_response({**state, "lost_connections": lost}, 30 * lost)

	def poll_again(self, state: dict, max_polls: int = 30) -> ProviderResponse | None:
		polls = int(state.get("polls") or 0) + 1
		if polls > max_polls:
			return None
		return self.pending_response({**state, "polls": polls}, min(15 * polls, 60))

	def set_access_token(self, token: dict | None = None):
		from frappe_social_media.core.providers import session

		self.access_token = token or {}
		session.put(ACCESS_TOKEN_SESSION_NAME, self.access_token)

	def get_access_token(self) -> dict:
		if self.access_token:
			return self.access_token
		from frappe_social_media.core.providers import session

		token = session.get(ACCESS_TOKEN_SESSION_NAME)
		if not token:
			raise Exception("Missing Access Token.")
		return token

	def use_access_token(self, token: dict | None = None):
		self.access_token = token or {}
		return self

	def forget_access_token(self):
		from frappe_social_media.core.providers import session

		self.access_token = {}
		session.forget(ACCESS_TOKEN_SESSION_NAME)

	def refresh_credential(self) -> str | None:
		return (self.get_access_token() or {}).get("refresh_token")

	def has_refresh_token(self) -> bool:
		return bool(self.refresh_credential())

	def token_is_about_to_expire(self) -> bool:
		import time

		expires = (self.get_access_token() or {}).get("expires_in")
		if not expires:
			return False
		return int(expires) <= int(time.time()) + self.refresh_lead_time_minutes * 60

	def update_token(self, new_token: dict):
		token = {**self.get_access_token(), **(new_token or {})}
		self.use_access_token(token)
		account_id = self.values.get("account_id")
		if account_id:
			from frappe_social_media.core.accounts import update_access_token

			update_access_token(account_id, token)

	def refresh_token(self, refresh_token: str | None = None) -> ProviderResponse:
		raise NotImplementedError

	def refresh_token_if_needed(self) -> ProviderResponse | None:
		if not self.has_refresh_token() or not self.token_is_about_to_expire():
			return None
		account_id = self.values.get("account_id")
		if not account_id:
			return self._refresh_access_token()

		from frappe.utils.synchronization import LockTimeoutError, filelock

		try:
			with filelock(f"social-refresh-token-{account_id}", timeout=self.refresh_lock_seconds):
				self._sync_token_from_database()
				if not self.token_is_about_to_expire():
					return None
				return self._refresh_access_token()
		except LockTimeoutError:
			self._sync_token_from_database()
			return None

	def _refresh_access_token(self) -> ProviderResponse | None:
		spent = self.refresh_credential()
		response = self.refresh_token()
		if response.has_error():
			self._sync_token_from_database()
			if self.refresh_credential() != spent:
				return None
			return response
		self.update_token(response.context)
		return None

	def _sync_token_from_database(self):
		account_id = self.values.get("account_id")
		if not account_id:
			return
		from frappe_social_media.core.accounts import stored_access_token

		token = stored_access_token(account_id)
		if token is not None:
			self.use_access_token(token)

	def get_auth_url(self) -> str:
		raise NotImplementedError

	def request_access_token(self, params: dict) -> dict:
		raise NotImplementedError

	def get_account(self) -> ProviderResponse:
		raise NotImplementedError

	def get_entities(self, with_access_token: bool = False) -> ProviderResponse:
		raise NotImplementedError

	def publish_post(self, text: str, media: list, params: dict | None = None) -> ProviderResponse:
		raise NotImplementedError

	def delete_post(self, provider_post_id: str) -> ProviderResponse:
		return self.response(OK, [])

	revoke_token = None

	replies_unavailable: str | None = "This network's API doesn't give access to replies."

	def get_replies(self, since, state: dict) -> ProviderResponse:
		return self.response(ERROR, [self.replies_unavailable])

	def post_reply(self, comment: dict, text: str) -> ProviderResponse:
		return self.response(ERROR, [self.replies_unavailable])

	def lacks_reply_permission(self) -> bool:
		return False

	def is_permission_error(self, response: ProviderResponse) -> bool:
		import json

		text = json.dumps(response.context, default=str).lower()
		return response.has_error() and ("insufficient" in text or "permission" in text or "scope" in text)


def http(method: str, url: str, **kwargs):
	import requests

	kwargs.setdefault("timeout", 30)
	try:
		return requests.request(method, url, **kwargs)
	except (requests.ConnectionError, requests.Timeout) as e:
		raise ConnectionLost(str(e)) from e


def json_or_none(response):
	try:
		return response.json()
	except ValueError:
		return None


def random_string(length: int) -> str:
	import secrets
	import string

	alphabet = string.ascii_letters + string.digits
	return "".join(secrets.choice(alphabet) for _ in range(length))


def build_url(url: str, params: dict) -> str:
	from urllib.parse import urlencode

	return f"{url}?{urlencode(params)}"


def perform_task_with_delay(task, initial_delay: int = 15, max_delay: int = 60, max_attempts: int = 10):
	import random
	import time

	delay = initial_delay
	for _ in range(max_attempts):
		result = task()
		if result is not None:
			return result
		time.sleep(delay)
		delay = min(delay * 2, max_delay)
		jitter = int(delay * 0.1)
		delay += random.randint(-jitter, jitter) if jitter else 0
	return None


RECHECK_SECONDS = 2 * 60 * 60
FRESH_DAYS = 7


def parse_time(value):
	from datetime import UTC, datetime

	if value in (None, ""):
		return None
	try:
		if isinstance(value, int | float) or str(value).isdigit():
			return datetime.fromtimestamp(int(value), UTC)
		text = str(value).replace("Z", "+00:00")
		if len(text) > 5 and text[-5] in "+-" and text[-3] != ":":
			text = f"{text[:-2]}:{text[-2:]}"
		parsed = datetime.fromisoformat(text)
		return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)
	except ValueError:
		return None


def due_for_recheck(state: dict, post_id: str, created_at, now: float, count=None) -> bool:
	checked = state.setdefault("checked", {})
	counts = state.setdefault("counts", {})
	key = str(post_id)
	if count is not None and not count:
		counts[key] = 0
		return False
	created = parse_time(created_at)
	fresh = created is None or now - created.timestamp() < FRESH_DAYS * 86400
	moved = count is not None and counts.get(key) != count
	if not (fresh or moved or now - float(checked.get(key) or 0) >= RECHECK_SECONDS):
		return False
	checked[key] = now
	if count is not None:
		counts[key] = count
	return True


def prune_state(state: dict, keep: set[str]):
	for name in ("checked", "counts"):
		if isinstance(state.get(name), dict):
			state[name] = {k: v for k, v in state[name].items() if k in keep}
	return state
