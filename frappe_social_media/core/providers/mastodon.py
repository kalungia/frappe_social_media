# Copyright (c) 2026, Abraham Kalungi
# License: AGPL-3.0. See license.txt

import hashlib
import html
import re
import time
import uuid

from frappe.utils import get_datetime

from frappe_social_media.core.providers.base import (
	DEFAULT_RETRY_AFTER,
	ERROR,
	EXCEEDED_RATE_LIMIT,
	OK,
	UNAUTHORIZED,
	ConnectionLost,
	SocialProvider,
	build_url,
	due_for_recheck,
	http,
	json_or_none,
	parse_time,
	prune_state,
)


class MastodonProvider(SocialProvider):
	key = "mastodon"
	display_name = "Mastodon"
	service_name = None
	callback_response_keys = ["code"]
	api_version = "v1"

	def __init__(self, *args, **kwargs):
		super().__init__(*args, **kwargs)
		self.server_url = f"https://{(self.values.get('data') or {}).get('server')}"

	@classmethod
	def external_post_url(cls, account, provider_post_id):
		server = (account.get("data") or {}).get("server", "undefined")
		return f"https://{server}/@{account.get('username')}/{provider_post_id}"

	@classmethod
	def external_account_url(cls, account):
		server = (account.get("data") or {}).get("server")
		return f"https://{server}/@{account.get('username')}" if server else ""

	def api_url(self, path: str, version: str | None = None) -> str:
		return f"{self.server_url}/api/{version or self.api_version}/{path}"

	def auth_headers(self, **extra) -> dict:
		return {"Authorization": f"Bearer {self.get_access_token().get('access_token')}", **extra}


	def get_auth_url(self) -> str:
		return build_url(f"{self.server_url}/oauth/authorize", {
			"client_id": self.client_id,
			"redirect_uri": self.redirect_url,
			"scope": "read write",
			"response_type": "code",
		})

	def request_access_token(self, params: dict) -> dict:
		result = json_or_none(http("POST", f"{self.server_url}/oauth/token", json={
			"client_id": self.client_id,
			"client_secret": self.client_secret,
			"redirect_uri": self.redirect_url,
			"grant_type": "authorization_code",
			"code": params.get("code"),
			"scope": "read write",
		})) or {}
		if not result.get("access_token"):
			return {"error": result.get("error_description") or result.get("error") or "The server did not grant access."}
		return {"access_token": result["access_token"]}


	@staticmethod
	def get_rate_limit_usage(headers) -> dict:
		remaining = headers.get("x-ratelimit-remaining")
		reset = headers.get("x-ratelimit-reset")
		retry_after = 0
		if reset:
			try:
				retry_after = max(0, int(get_datetime(reset).timestamp() - time.time()))
			except Exception:
				retry_after = 0
		return {
			"limit": int(headers.get("x-ratelimit-limit") or 0),
			"remaining": None if remaining is None else int(remaining),
			"retry_after": retry_after,
		}

	def build_response(self, response, ok_result=None):
		usage = self.get_rate_limit_usage(response.headers)
		about = usage["remaining"] is not None and usage["remaining"] < 5
		retry_after = 5 * 60 if about else usage["retry_after"]
		status = response.status_code

		if status in (200, 201, 202):
			data = json_or_none(response)
			return self.response(OK, ok_result(data) if ok_result else (data if data is not None else []), about, retry_after)
		if status == 429:
			retry_after = usage["retry_after"] or DEFAULT_RETRY_AFTER
			return self.response(EXCEEDED_RATE_LIMIT, self.rate_limit_exceed_context(retry_after), about, retry_after)
		if status == 401:
			return self.response(UNAUTHORIZED, ["access_token_expired"])
		data = json_or_none(response)
		return self.response(ERROR, data if data is not None else {"error": f"The server answered with HTTP {status}."},
			about, retry_after)


	def get_account(self):
		response = http("GET", self.api_url("accounts/verify_credentials"), headers=self.auth_headers())
		return self.build_response(response, lambda data: {
			"id": data["id"],
			"name": data["display_name"],
			"username": data["username"],
			"image": data["avatar"],
			"data": {"server": (self.values.get("data") or {}).get("server")},
		})

	def publish_post(self, text, media, params=None):
		state = dict((params or {}).get("resume") or {})
		state.setdefault("idempotency_key", str(uuid.uuid4()))

		media_response = self.upload_media(media, state)
		if not media_response.is_ok():
			return media_response

		ids = media_response.get("ids") or []
		state = {**state, "ids": ids, "processing": []}

		payload = {"status": text, "visibility": "public", "quote_approval_policy": "public"}
		if ids:
			payload["media_ids"] = ids

		try:
			response = http("POST", self.api_url("statuses"), json=payload,
				headers=self.auth_headers(**{"Idempotency-Key": state["idempotency_key"]}))
		except ConnectionLost:
			return self.retry_lost_connection(state)

		result = self.build_response(response, lambda data: {"id": data["id"]})
		return result.with_resume_state(state) if result.has_exceeded_rate_limit() else result

	def upload_media(self, media, state=None):
		state = {"ids": [], "processing": [], **(state or {})}
		started = time.monotonic()

		for item in list(media)[:4][len(state["ids"]):]:
			if self.upload_budget_exhausted(started):
				return self.pending_response(state)
			try:
				with item.open() as f:
					response = self.build_response(http("POST", self.api_url("media", "v2"), headers=self.auth_headers(),
						files={"file": (item.filename, f, item.mime_type)}, timeout=60 * 10))
			except ConnectionLost:
				return self.retry_lost_connection(state)

			if response.has_exceeded_rate_limit():
				return response.with_resume_state(state)
			if response.is_unauthorized():
				return response
			if response.has_error():
				return response.use_context([f"File {item.name}: {response.get('error')}"])
			if not response.id:
				return self.response(ERROR, ["upload_failed"])

			state["ids"] = [*state["ids"], response.id]
			state.pop("lost_connections", None)
			if not response.get("url"):
				state["processing"] = [*state["processing"], response.id]

		return self.settle_media(state)

	def settle_media(self, state):
		while state["processing"]:
			media = self.get_media(state["processing"][0])
			if media.has_exceeded_rate_limit():
				return media.with_resume_state(state)
			if media.has_error():
				return media
			if media.is_pending():
				return self.poll_again(state) or self.response(ERROR, ["The server took too long to process the media."])
			state["processing"] = state["processing"][1:]
		return self.response(OK, {"ids": state["ids"]})

	def get_media(self, media_id: str):
		try:
			response = http("GET", self.api_url(f"media/{media_id}"), headers=self.auth_headers())
		except ConnectionLost:
			return self.pending_response({})
		data = json_or_none(response) if response.status_code == 200 else None
		if response.status_code == 206 or response.status_code >= 500 or (
			response.status_code == 200 and not (data or {}).get("url")
		):
			return self.pending_response({})
		return self.build_response(response)

	def get_account_metrics(self):
		return self.build_response(http("GET", self.api_url("accounts/verify_credentials"), headers=self.auth_headers()))

	status_filters = {"exclude_replies": "true", "exclude_reblogs": "true"}

	def get_user_statuses(self, user_id: str, max_id: str = ""):
		params = {**self.status_filters, "limit": 40}
		if max_id:
			params["max_id"] = max_id
		response = http("GET", self.api_url(f"accounts/{user_id}/statuses"), headers=self.auth_headers(), params=params)
		return self.build_response(response, lambda data: {"data": data if isinstance(data, list) else []})

	def delete_post(self, provider_post_id):
		return self.response(OK, [])


	replies_unavailable = None
	reply_pages = 3

	def get_replies(self, since, state):
		me = str(self.values.get("provider_id"))
		statuses, max_id = [], ""
		for _ in range(self.reply_pages):
			page = self.get_user_statuses(me, max_id)
			if not page.is_ok():
				if not statuses:
					return page
				break
			items = page.get("data") or []
			statuses += [s for s in items if (parse_time(s.get("created_at")) or since) >= since]
			if len(items) < 40 or (parse_time(items[-1].get("created_at")) or since) < since:
				break
			max_id = str(items[-1]["id"])

		now = time.time()
		result = {"posts": [], "comments": [], "state": state}
		for status in statuses:
			post_id = str(status["id"])
			result["posts"].append({"id": post_id, "text": html_to_text(status.get("content")), "url": status.get("url"),
				"created_at": status.get("created_at")})
			if not due_for_recheck(state, post_id, status.get("created_at"), now, int(status.get("replies_count") or 0)):
				continue
			try:
				context = self.build_response(http("GET", self.api_url(f"statuses/{post_id}/context"), headers=self.auth_headers()))
			except ConnectionLost:
				context = self.response(ERROR, ["The connection to the server was lost."])
			if not context.is_ok():
				state["counts"].pop(post_id, None)
				if result["comments"] or context.has_exceeded_rate_limit():
					break
				return context
			result["comments"] += self._thread_replies(post_id, context.get("descendants") or [], me)
			if context.rate_limit_about_to_be_exceeded:
				break
		prune_state(state, {p["id"] for p in result["posts"]})
		return self.response(OK, result)

	def _thread_replies(self, post_id: str, descendants: list[dict], me: str) -> list[dict]:
		mine = {str(d["id"]) for d in descendants if str((d.get("account") or {}).get("id")) == me}
		answers = {}
		for d in descendants:
			if str(d["id"]) in mine:
				answers.setdefault(str(d.get("in_reply_to_id")), d)
		comments = []
		for d in descendants:
			parent = str(d.get("in_reply_to_id"))
			if str(d["id"]) in mine or (parent != post_id and parent not in mine):
				continue
			account = d.get("account") or {}
			answer = answers.get(str(d["id"]))
			comments.append({
				"id": str(d["id"]),
				"post_id": post_id,
				"parent_id": parent if parent != post_id else None,
				"author_id": str(account.get("id") or ""),
				"author_name": account.get("display_name") or account.get("username") or "",
				"author_handle": account.get("acct") or account.get("username") or "",
				"author_avatar": account.get("avatar"),
				"text": html_to_text(d.get("content")),
				"created_at": d.get("created_at"),
				"answered": bool(answer),
				"answer": {"id": str(answer["id"]), "text": html_to_text(answer.get("content")),
					"created_at": parse_time(answer.get("created_at"))} if answer else None,
				"data": {"visibility": d.get("visibility")},
			})
		return comments

	def post_reply(self, comment, text):
		handle = comment.get("author_handle") or ""
		if handle and f"@{handle}".lower() not in text.lower():
			text = f"@{handle} {text}"
		visibility = (comment.get("data") or {}).get("visibility")
		payload = {"status": text, "in_reply_to_id": comment["comment_id"],
			"visibility": visibility if visibility in ("public", "unlisted", "private") else "public"}
		response = http("POST", self.api_url("statuses"), json=payload,
			headers=self.auth_headers(**{"Idempotency-Key": hashlib.sha1(f"{comment['comment_id']}:{text}".encode()).hexdigest()}))
		return self.build_response(response, lambda data: {"id": str(data["id"])})


def html_to_text(value: str | None) -> str:
	if not value:
		return ""
	value = re.sub(r"<br\s*/?>", "\n", value, flags=re.I)
	value = re.sub(r"</p>\s*<p>", "\n\n", value, flags=re.I)
	return html.unescape(re.sub(r"<[^>]+>", "", value)).strip()
