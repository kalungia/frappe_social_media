# Copyright (c) 2026, Abraham Kalungi
# License: AGPL-3.0. See license.txt

import hashlib
import time

import frappe

from frappe_social_media.core.providers.base import (
	ERROR,
	EXCEEDED_RATE_LIMIT,
	OK,
	UNAUTHORIZED,
	MediaProcessingError,
	SocialProvider,
	build_url,
	http,
	json_or_none,
)
from frappe_social_media.core.providers.oauth import OAuthCodeChallenge, base64url
from frappe_social_media.inertia import ValidationError

AUTHORIZE_URL = "https://x.com/i/oauth2/authorize"
API_URL = "https://api.x.com/2/"
SCOPES = ["tweet.read", "tweet.write", "users.read", "media.write", "offline.access"]
CHUNK_SIZE = 4 * 1024 * 1024
MAX_PROCESSING_WAIT = 10 * 60


class TwitterProvider(OAuthCodeChallenge, SocialProvider):
	key = "twitter"
	display_name = "X"
	replies_unavailable = "Replies from X aren't available: X's free API plan can't read them."
	service_name = "twitter"
	callback_response_keys = ["code"]

	@classmethod
	def external_post_url(cls, account, provider_post_id):
		return f"https://twitter.com/{account.get('username')}/status/{provider_post_id}"

	@classmethod
	def external_account_url(cls, account):
		return f"https://x.com/{account.get('username')}"

	def get_tier(self) -> str:
		from frappe_social_media.core.services import ServiceManager

		return ServiceManager.get("twitter", "configuration.tier")


	def get_auth_url(self) -> str:
		if not self.client_id:
			raise ValidationError({"service_auth": "Could not start the X authorization. Check the X service credentials."})
		code_verifier = self.get_code_verifier()
		url = build_url(AUTHORIZE_URL, {
			"response_type": "code",
			"client_id": self.client_id,
			"redirect_uri": self.redirect_url,
			"scope": " ".join(SCOPES),
			"state": self.make_oauth_state(),
			"code_challenge": base64url(hashlib.sha256(code_verifier.encode()).digest()),
			"code_challenge_method": "S256",
		})
		self.set_code_verifier_session(code_verifier)
		return url

	def _token_request(self, fields: dict):
		auth = (self.client_id, self.client_secret) if self.client_secret else None
		if not auth:
			fields = {**fields, "client_id": self.client_id}
		return http("POST", f"{API_URL}oauth2/token", data=fields, auth=auth, timeout=60)

	@staticmethod
	def _oauth_error(response) -> tuple[str | None, str]:
		body = json_or_none(response) or {}
		code = body.get("error") if isinstance(body, dict) else None
		message = (body.get("error_description") or body.get("detail") or code) if isinstance(body, dict) else None
		return code, message or f"X answered with HTTP {response.status_code}."

	def request_access_token(self, params: dict) -> dict:
		code_verifier = self.get_code_verifier_session()
		state_is_valid = self.oauth_state_is_valid(params)
		self.clear_code_verifier_session()
		if not code_verifier or not state_is_valid:
			return {"error": "The page expired. Please try again."}
		try:
			response = self._token_request({
				"grant_type": "authorization_code",
				"code": params.get("code"),
				"redirect_uri": self.redirect_url,
				"code_verifier": code_verifier,
			})
		except Exception as e:
			return {"error": str(e)}
		if response.status_code != 200:
			return {"error": self._oauth_error(response)[1]}
		return self.token_to_array(response.json())

	def refresh_token(self, refresh_token: str | None = None):
		try:
			response = self._token_request({
				"grant_type": "refresh_token",
				"refresh_token": refresh_token or self.get_access_token().get("refresh_token"),
			})
		except Exception as e:
			return self.response(ERROR, [str(e)])
		if response.status_code != 200:
			code, message = self._oauth_error(response)
			if code in ("invalid_grant", "invalid_request") or response.status_code == 401:
				return self.response(UNAUTHORIZED, ["access_token_expired"])
			return self.response(ERROR, [message])
		return self.response(OK, self.token_to_array(response.json()))

	@staticmethod
	def token_to_array(token: dict) -> dict:
		expires = token.get("expires_in")
		return {
			"access_token": token.get("access_token"),
			"refresh_token": token.get("refresh_token"),
			"expires_in": int(time.time()) + int(expires) if expires else None,
			"scope": token.get("scope") or "",
		}

	def uses_legacy_token(self) -> bool:
		return "oauth_token" in (self.get_access_token() or {})

	def prepare_request(self):
		if self.uses_legacy_token():
			return self.response(ERROR, ["The X account uses an old OAuth 1.0a token. Reconnect the account."])
		return self.refresh_token_if_needed()


	def api(self, method: str, endpoint: str, **kwargs):
		headers = {"Authorization": f"Bearer {self.get_access_token().get('access_token')}", **kwargs.pop("headers", {})}
		kwargs.setdefault("timeout", 60)
		return http(method, f"{API_URL}{endpoint}", headers=headers, **kwargs)

	@staticmethod
	def get_rate_limit_usage(response) -> dict:
		h = response.headers
		limit, remaining, reset = h.get("x-rate-limit-limit"), h.get("x-rate-limit-remaining"), h.get("x-rate-limit-reset")
		if limit is None or remaining is None or reset is None:
			return {"limit": 100, "remaining": 99, "retry_after": 300}
		return {"limit": int(limit), "remaining": int(remaining), "retry_after": max(0, int(reset) - int(time.time()))}

	@staticmethod
	def problem(response) -> dict:
		body = json_or_none(response)
		if not isinstance(body, dict):
			return {}
		if "detail" in body or "title" in body:
			return body
		errors = body.get("errors") or []
		return errors[0] if errors and isinstance(errors[0], dict) else {}

	def build_response(self, response, ok_result=None):
		usage = self.get_rate_limit_usage(response)
		about = usage["remaining"] < 5
		status = response.status_code

		if status == 401:
			return self.response(UNAUTHORIZED, ["access_token_expired"])
		if status == 429:
			return self.response(EXCEEDED_RATE_LIMIT, self.rate_limit_exceed_context(usage["retry_after"]), about,
				usage["retry_after"])
		if status == 403:
			frappe.log_error(title="X API 403 error", message=response.text or "X API 403 error")
			return self.response(ERROR, {"detail": self.problem(response).get("detail")}, about, usage["retry_after"])

		body = json_or_none(response)
		if body is None and response.content:
			frappe.log_error(title="X API unreadable body", message=f"HTTP {status}")
			return self.response(ERROR, [], about, usage["retry_after"])
		body = body if body is not None else {}

		if 200 <= status < 300 and (not isinstance(body, dict) or "errors" not in body or "data" in body):
			return self.response(OK, ok_result(body) if ok_result else body, about, usage["retry_after"])

		frappe.log_error(title="X API error", message=response.text or "X API error")
		return self.response(ERROR, body, about, usage["retry_after"])


	def get_account(self):
		if prepared := self.prepare_request():
			return prepared
		response = self.api("GET", "users/me", params={"user.fields": "profile_image_url,created_at"})
		return self.build_response(response, lambda body: {
			"id": body["data"]["id"],
			"name": body["data"]["name"],
			"username": body["data"]["username"],
			"image": (body["data"].get("profile_image_url") or "").replace("normal", "400x400"),
		})

	def publish_post(self, text: str, media: list, params: dict | None = None):
		if prepared := self.prepare_request():
			return prepared
		try:
			media_result = self.upload_media(media)
		except Exception as e:
			return self.response(ERROR, [str(e)])
		if media_result["errors"]:
			return self.response(ERROR, media_result["errors"])

		payload = {"text": text}
		if media_result["ids"]:
			payload["media"] = {"media_ids": media_result["ids"]}

		response = self.api("POST", "tweets", json=payload)
		if response.status_code != 201:
			frappe.log_error(title="X: could not create the post", message=response.text)
			problem = self.problem(response)
			error = f"{problem.get('title') or ''}: {problem.get('detail') or problem.get('message') or ''}".strip(": ")
			if response.status_code == 401:
				return self.response(UNAUTHORIZED, ["access_token_expired"])
			if response.status_code == 429:
				return self.build_response(response)
			return self.response(ERROR, [error or "An error occurred while creating the post."])
		return self.build_response(response, lambda body: {"id": body["data"]["id"]})

	def upload_media(self, media: list) -> dict:
		ids, errors = [], []
		for item in media:
			try:
				ids.append(self.upload_media_item(item))
			except MediaProcessingError:
				errors.append(f"Failed to upload {item.name} file.")
		return {"ids": ids, "errors": errors}

	def _media_request(self, method: str, endpoint: str, **kwargs) -> dict:
		response = self.api(method, endpoint, **kwargs)
		if response.status_code >= 300:
			problem = self.problem(response)
			raise Exception(problem.get("detail") or problem.get("message") or f"X media upload failed (HTTP {response.status_code}).")
		return (json_or_none(response) or {}).get("data") or {}

	def upload_media_item(self, item) -> str:
		if item.is_image_gif():
			category = "tweet_gif"
		elif item.is_video():
			category = "tweet_video"
		else:
			category = "tweet_image"

		with item.open() as f:
			f.seek(0, 2)
			total = f.tell()
			f.seek(0)
			init = self._media_request("POST", "media/upload/initialize", json={
				"media_type": item.mime_type, "total_bytes": total, "media_category": category,
			})
			media_id = init.get("id")
			if not media_id:
				raise MediaProcessingError("X returned no media id.")
			segment = 0
			while chunk := f.read(CHUNK_SIZE):
				self._media_request("POST", f"media/upload/{media_id}/append",
					files={"media": (item.filename, chunk, "application/octet-stream")},
					data={"segment_index": str(segment)}, timeout=120)
				segment += 1

		finalized = self._media_request("POST", f"media/upload/{media_id}/finalize")
		self.wait_until_processed(media_id, finalized.get("processing_info"))
		return str(media_id)

	def wait_until_processed(self, media_id: str, info: dict | None):
		started = time.monotonic()
		while info and info.get("state") in ("pending", "in_progress"):
			if time.monotonic() - started > MAX_PROCESSING_WAIT:
				raise MediaProcessingError("X took too long to process the media.")
			time.sleep(max(1, int(info.get("check_after_secs") or 5)))
			status = self._media_request("GET", "media/upload", params={"command": "STATUS", "media_id": media_id})
			info = status.get("processing_info")
		if info and info.get("state") == "failed":
			raise MediaProcessingError((info.get("error") or {}).get("message") or "X could not process the media.")

	def get_account_metrics(self):
		if prepared := self.prepare_request():
			return prepared
		response = self.api("GET", "users/me", params={"user.fields": "public_metrics"})
		return self.build_response(response, lambda body: {
			k: body["data"]["public_metrics"][k] for k in ("followers_count", "following_count", "tweet_count", "listed_count")
		})

	def get_user_tweet_timeline(self, user_id: str, pagination_token: str = ""):
		if prepared := self.prepare_request():
			return prepared
		from datetime import UTC, datetime

		from dateutil.relativedelta import relativedelta

		start = (datetime.now(UTC) - relativedelta(months=3)).replace(hour=0, minute=0, second=0, microsecond=0)
		params = {
			"tweet.fields": "public_metrics,created_at,in_reply_to_user_id",
			"start_time": start.isoformat(),
			"exclude": "retweets,replies",
			"max_results": 100,
		}
		if pagination_token:
			params["pagination_token"] = pagination_token
		response = self.api("GET", f"users/{user_id}/tweets", params=params)
		return self.build_response(response, lambda body: {"data": body.get("data") or [], "meta": body.get("meta")})

	def delete_post(self, provider_post_id):
		return self.response(OK, [])
