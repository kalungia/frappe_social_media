# Copyright (c) 2026, Abraham Kalungi
# License: AGPL-3.0. See license.txt

import time

from frappe_social_media.core.providers.base import (
	ERROR,
	OK,
	ConnectionLost,
	PostConfigs,
	http,
)
from frappe_social_media.core.providers.media import PublicUrlRequired
from frappe_social_media.core.providers.oauth2 import OAuth2Provider

API_URL = "https://open.tiktokapis.com/v2/"
SCOPES = ["user.info.basic", "user.info.profile", "user.info.stats", "video.publish", "video.upload"]
PRIVACY_LEVELS = ("PUBLIC_TO_EVERYONE", "MUTUAL_FOLLOW_FRIENDS", "FOLLOWER_OF_CREATOR", "SELF_ONLY")
SINGLE_CHUNK_LIMIT = 64 * 1024 * 1024
CHUNK_SIZE = 10 * 1024 * 1024
MAX_POLLS = 40
DAILY_CAP_RETRY = 60 * 60


class TiktokProvider(OAuth2Provider):
	key = "tiktok"
	display_name = "TikTok"
	replies_unavailable = "Replies from TikTok aren't available: TikTok's API doesn't share comments."
	service_name = "tiktok"
	authorize_url = "https://www.tiktok.com/v2/auth/authorize/"
	token_url = API_URL + "oauth/token/"
	scopes = SCOPES
	scope_separator = ","
	client_id_param = "client_key"

	@classmethod
	def post_configs(cls, account_data=None):
		return PostConfigs().configure(simultaneous=True, min_text=0, max_text=2200, min_media=1,
			max_photos=35, max_videos=1, max_gifs=0, allow_mixing=False, text_operator="and")

	@classmethod
	def external_post_url(cls, account, provider_post_id):
		username = account.get("username")
		if username and str(provider_post_id).isdigit():
			return f"https://www.tiktok.com/@{username}/video/{provider_post_id}"
		return cls.external_account_url(account)

	@classmethod
	def external_account_url(cls, account):
		return f"https://www.tiktok.com/@{account.get('username')}" if account.get("username") else ""


	def call(self, method: str, endpoint: str, **kwargs):
		headers = {"Content-Type": "application/json; charset=UTF-8", **kwargs.pop("headers", {})}
		return self.api(method, f"{API_URL}{endpoint}", headers=headers, **kwargs)

	@staticmethod
	def _error_code(body) -> str:
		error = body.get("error") if isinstance(body, dict) else None
		return str(error.get("code") or "") if isinstance(error, dict) else ""

	def has_body_error(self, body) -> bool:
		return self._error_code(body) not in ("", "ok")

	def is_unauthorized(self, response, body) -> bool:
		return response.status_code == 401 or self._error_code(body) in ("access_token_invalid", "token_not_authorized_for_specified_scope")

	def is_rate_limited(self, response, body) -> bool:
		return response.status_code == 429 or self._error_code(body) in ("rate_limit_exceeded", "spam_risk_too_many_posts",
			"spam_risk_too_many_pending_share")

	def rate_limit_retry_after(self, response, body) -> int:
		if self._error_code(body).startswith("spam_risk"):
			return DAILY_CAP_RETRY
		return super().rate_limit_retry_after(response, body)


	def get_account(self):
		if prepared := self.prepare_request():
			return prepared
		response = self.call("GET", "user/info/", params={
			"fields": "open_id,avatar_url,avatar_large_url,display_name,username",
		})
		return self.build_response(response, lambda body: {
			"id": body["data"]["user"]["open_id"],
			"name": body["data"]["user"].get("display_name") or body["data"]["user"].get("username") or "",
			"username": body["data"]["user"].get("username") or "",
			"image": body["data"]["user"].get("avatar_large_url") or body["data"]["user"].get("avatar_url"),
		})

	def get_account_metrics(self):
		if prepared := self.prepare_request():
			return prepared
		response = self.call("GET", "user/info/", params={"fields": "follower_count,following_count,likes_count,video_count"})
		return self.build_response(response, lambda body: (body.get("data") or {}).get("user") or {})

	def get_creator_info(self):
		return self.build_response(self.call("POST", "post/publish/creator_info/query/", json={}),
			lambda body: body.get("data") or {})


	def publish_post(self, text, media, params=None):
		if prepared := self.prepare_request():
			return prepared
		params = params or {}
		state = dict(params.get("resume") or {})
		if not media:
			return self.response(ERROR, ["TikTok needs a video or photos."])
		if any(m.is_video() for m in media) and len(media) > 1:
			return self.response(ERROR, ["A TikTok post takes one video, or photos only."])

		try:
			if not state.get("publish_id"):
				started = self.start_post(text, media, params)
				if not started.is_ok():
					return started
				state = started.resume_state
			if state.get("upload_url") and not state.get("uploaded"):
				uploaded = self.upload_video(media[0], state)
				if not uploaded.is_ok():
					return uploaded
				state = {**uploaded.resume_state, "uploaded": True, "upload_url": None}
			return self.fetch_status(state)
		except PublicUrlRequired as e:
			return self.response(ERROR, [str(e)])
		except ConnectionLost:
			return self.retry_lost_connection(state)

	def post_info(self, creator: dict, params: dict) -> dict | str:
		privacy = params.get("privacy_level")
		allowed = creator.get("privacy_level_options") or []
		if not privacy:
			return "Choose who can see the TikTok post in the TikTok options of the post."
		if privacy not in allowed:
			return f"TikTok does not allow this account to post as {privacy}. Allowed: {', '.join(allowed) or 'none'}."
		return {
			"privacy_level": privacy,
			"disable_comment": bool(creator.get("comment_disabled")) or not params.get("allow_comment", True),
			"disable_duet": bool(creator.get("duet_disabled")) or not params.get("allow_duet", True),
			"disable_stitch": bool(creator.get("stitch_disabled")) or not params.get("allow_stitch", True),
		}

	def start_post(self, text, media, params):
		creator = self.get_creator_info()
		if not creator.is_ok():
			return creator
		info = self.post_info(creator.context, params)
		if isinstance(info, str):
			return self.response(ERROR, [info])

		if media[0].is_video():
			video = media[0]
			max_seconds = creator.get("max_video_post_duration_sec")
			size = video.size
			chunk_size = size if size <= SINGLE_CHUNK_LIMIT else CHUNK_SIZE
			total_chunks = max(1, size // chunk_size)
			response = self.build_response(self.call("POST", "post/publish/video/init/", json={
				"post_info": {"title": text, **info, "video_cover_timestamp_ms": 1000},
				"source_info": {
					"source": "FILE_UPLOAD", "video_size": size, "chunk_size": chunk_size, "total_chunk_count": total_chunks,
				},
			}))
			if not response.is_ok():
				return response
			return self.response(OK, []).with_resume_state({
				"publish_id": response.get("data.publish_id"),
				"upload_url": response.get("data.upload_url"),
				"chunk_size": chunk_size,
				"total_chunks": total_chunks,
				"offset": 0,
				"max_seconds": max_seconds,
			})

		info.pop("disable_duet", None)
		info.pop("disable_stitch", None)
		response = self.build_response(self.call("POST", "post/publish/content/init/", json={
			"post_info": {"title": text[:90], "description": text, **info, "auto_add_music": True},
			"source_info": {
				"source": "PULL_FROM_URL",
				"photo_cover_index": 0,
				"photo_images": [item.public_url() for item in media],
			},
			"post_mode": "DIRECT_POST",
			"media_type": "PHOTO",
		}))
		if not response.is_ok():
			return response
		return self.response(OK, []).with_resume_state({"publish_id": response.get("data.publish_id"), "photo": True})

	def upload_video(self, video, state: dict):
		size = video.size
		chunk_size = int(state["chunk_size"])
		total_chunks = int(state["total_chunks"])
		started = time.monotonic()
		with video.open() as f:
			index = int(state.get("offset") or 0) // chunk_size
			while index < total_chunks:
				if self.upload_budget_exhausted(started):
					return self.pending_response({**state, "offset": index * chunk_size})
				start = index * chunk_size
				end = size if index == total_chunks - 1 else start + chunk_size
				f.seek(start)
				chunk = f.read(end - start)
				upload = http("PUT", state["upload_url"], data=chunk, headers={
					"Content-Type": video.mime_type or "video/mp4",
					"Content-Length": str(len(chunk)),
					"Content-Range": f"bytes {start}-{end - 1}/{size}",
				}, timeout=120)
				if upload.status_code not in (200, 201, 206):
					return self.response(ERROR, [f"File {video.name}: TikTok refused the upload (HTTP {upload.status_code})."])
				index += 1
		return self.response(OK, []).with_resume_state({**state, "offset": size})

	def fetch_status(self, state: dict):
		response = self.build_response(self.call("POST", "post/publish/status/fetch/", json={"publish_id": state["publish_id"]}))
		if not response.is_ok():
			return response.with_resume_state(state) if response.has_exceeded_rate_limit() else response
		status = response.get("data.status")
		if status == "PUBLISH_COMPLETE":
			ids = response.get("data.publicaly_available_post_id") or []
			post_id = str(ids[0]) if ids else str(state["publish_id"])
			return self.response(OK, {"id": post_id})
		if status == "FAILED":
			return self.response(ERROR, [f"TikTok could not publish the post: {response.get('data.fail_reason') or 'unknown reason'}."])
		return self.poll_again(state, MAX_POLLS) or self.response(ERROR, ["TikTok took too long to publish the post."])

	def revoke_token(self):
		token = self.get_access_token().get("access_token")
		if token:
			http("POST", API_URL + "oauth/revoke/", data={
				"client_key": self.client_id, "client_secret": self.client_secret, "token": token,
			})

	def delete_post(self, provider_post_id):
		return self.response(OK, [])
