# Copyright (c) 2026, Abraham Kalungi
# License: AGPL-3.0. See license.txt

import uuid

from frappe_social_media.core.providers.base import (
	ERROR,
	EXCEEDED_RATE_LIMIT,
	OK,
	PROVIDER_OPTIONS,
	UNAUTHORIZED,
	PostConfigs,
	http,
	json_or_none,
	perform_task_with_delay,
)
from frappe_social_media.core.providers.mastodon import MastodonProvider


class PixelfedProvider(MastodonProvider):

	key = "pixelfed"
	display_name = "Pixelfed"
	service_name = None

	@classmethod
	def post_configs(cls, account_data=None):
		account_data = account_data or {}
		o = PROVIDER_OPTIONS["pixelfed"]
		max_chars = account_data.get("max_chars") or o["chars"]
		max_media = account_data.get("max_media_count") or o["media"]
		return PostConfigs().configure(
			simultaneous=o["simultaneous"], min_text=0, max_text=max_chars, min_media=1,
			max_photos=max_media, max_videos=max_media, max_gifs=max_media,
			allow_mixing=o["mix"], text_operator="and",
		)

	@classmethod
	def external_post_url(cls, account, provider_post_id):
		server = (account.get("data") or {}).get("server", "undefined")
		return f"https://{server}/p/{account.get('username')}/{provider_post_id}"

	@classmethod
	def external_account_url(cls, account):
		server = (account.get("data") or {}).get("server")
		return f"https://{server}/{account.get('username')}" if server else ""

	status_filters = {"exclude_replies": "true", "only_media": "true"}


	def build_response(self, response, ok_result=None):
		status = response.status_code
		if status in (200, 201, 202):
			data = json_or_none(response)
			return self.response(OK, ok_result(data) if ok_result else (data if data is not None else []))
		if status == 429:
			retry_after = 5 * 60
			return self.response(EXCEEDED_RATE_LIMIT, self.rate_limit_exceed_context(retry_after), True, retry_after)
		if status == 401:
			return self.response(UNAUTHORIZED, ["access_token_expired"])
		data = json_or_none(response)
		return self.response(ERROR, data if data is not None else [])


	def get_account(self):
		response = http("GET", self.api_url("accounts/verify_credentials"), headers=self.auth_headers())

		def account(data):
			extra = {"server": (self.values.get("data") or {}).get("server"), **self.get_server_limits()}
			return {
				"id": data["id"],
				"name": data.get("display_name") or data["username"],
				"username": data["username"],
				"image": data["avatar"],
				"data": {k: v for k, v in extra.items() if v},
			}

		return self.build_response(response, account)

	def get_server_limits(self) -> dict:
		try:
			instance = json_or_none(http("GET", self.api_url("instance")))
		except Exception:
			return {}
		if not isinstance(instance, dict):
			return {}
		statuses = (instance.get("configuration") or {}).get("statuses") or {}
		limits = {
			"max_chars": int(statuses.get("max_characters") or 0),
			"max_media_count": int(statuses.get("max_media_attachments") or 0),
		}
		return {k: v for k, v in limits.items() if v}

	def publish_post(self, text, media, params=None):
		if not media:
			return self.response(ERROR, ["A Pixelfed post needs at least one photo or video."])

		media_response = self.upload_media(media)
		if media_response.has_error():
			return media_response

		response = http("POST", self.api_url("statuses"),
			headers=self.auth_headers(**{"Idempotency-Key": str(uuid.uuid4())}),
			json={"status": text, "media_ids": media_response.get("ids") or []})
		return self.build_response(response, lambda data: {"id": data["id"]})

	def upload_media(self, media, state=None):
		max_items = (self.values.get("data") or {}).get("max_media_count") or PROVIDER_OPTIONS["pixelfed"]["media"]
		ids = []
		for item in list(media)[:int(max_items)]:
			with item.open() as f:
				response = self.build_response(http("POST", self.api_url("media", "v2"), headers=self.auth_headers(),
					files={"file": (item.filename, f, item.mime_type)}, timeout=60 * 10))

			if response.has_exceeded_rate_limit():
				return response
			if response.has_error():
				return response.use_context([f"File {item.name}: {response.get('error')}"])
			if not response.id:
				return self.response(ERROR, ["upload_failed"])

			if not response.get("url"):
				def ready(media_id=response.id):
					media_response = self.get_media(media_id)
					return media_response if media_response.is_ok() and media_response.get("url") else None

				if not perform_task_with_delay(ready, 30):
					return self.response(ERROR, [f"File {item.name}: the server is still processing it. Try again later."])

			ids.append(response.id)

		return self.response(OK, {"ids": ids})

	def get_media(self, media_id: str):
		return self.build_response(http("GET", self.api_url(f"media/{media_id}"), headers=self.auth_headers()))

	def delete_post(self, provider_post_id):
		response = http("DELETE", self.api_url(f"statuses/{provider_post_id}"), headers=self.auth_headers())
		if response.status_code == 404:
			return self.response(OK, [])
		return self.build_response(response)
