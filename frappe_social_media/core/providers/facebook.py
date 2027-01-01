# Copyright (c) 2026, Abraham Kalungi
# License: AGPL-3.0. See license.txt

import json
import time
from concurrent.futures import ThreadPoolExecutor

from frappe_social_media.core.providers.oauth import OAuthCodeChallenge
from frappe_social_media.core.providers.base import (
	DEFAULT_RETRY_AFTER,
	ERROR,
	EXCEEDED_RATE_LIMIT,
	NO_CONTENT,
	OK,
	UNAUTHORIZED,
	ConnectionLost,
	SocialProvider,
	build_url,
	http,
	json_or_none,
	parse_time,
)

API_URL = "https://graph.facebook.com"
PERMISSION_CODES = {3, 10, 200, 210, 230, 299}
REPLY_PAGES = 4
RATE_LIMIT_CODES = {4, 613, 80000, 80004, 80003, 80002, 80005, 80006, 32, 80001, 17, 80008, 80014, 80009}


def api_version() -> str:
	from frappe_social_media.core.services import FACEBOOK_VERSIONS, ServiceManager

	version = ServiceManager.get("facebook", "configuration.api_version")
	return version if version in FACEBOOK_VERSIONS else FACEBOOK_VERSIONS[0]


class MetaProvider(SocialProvider):
	service_name = "facebook"
	callback_response_keys = ["code"]

	def __init__(self, *args, **kwargs):
		super().__init__(*args, **kwargs)
		self.api_version = api_version()
		self.scope = ",".join(self.get_supported_scope_list())

	def get_supported_scope_list(self) -> list[str]:
		scopes = [
			"business_management",
			"pages_show_list",
			"read_insights",
			"pages_manage_posts",
			"pages_read_engagement",
			"pages_manage_engagement",
			"pages_read_user_content",
		]
		return scopes[1:] if self.api_version == "v16.0" else scopes

	def graph_url(self, path: str) -> str:
		return f"{API_URL}/{self.api_version}/{path}"


	def request_access_token(self, params: dict) -> dict:
		response = json_or_none(http("POST", self.graph_url("oauth/access_token"), json={
			"grant_type": "authorization_code",
			"client_id": self.client_id,
			"client_secret": self.client_secret,
			"code": params.get("code"),
			"redirect_uri": self.redirect_url,
		})) or {}
		if "error" in response:
			return {"error": (response["error"] or {}).get("message")}
		return self.request_long_lived_access_token(response.get("access_token"))

	def request_long_lived_access_token(self, short_lived: str = "") -> dict:
		response = json_or_none(http("POST", self.graph_url("oauth/access_token"), json={
			"grant_type": "fb_exchange_token",
			"client_id": self.client_id,
			"client_secret": self.client_secret,
			"fb_exchange_token": short_lived or self.get_access_token().get("access_token"),
		})) or {}
		if "error" in response:
			return {"error": (response.get("error") or {}).get("message") or "Could not get a long-lived access token."}
		return response


	@staticmethod
	def _header_json(value):
		if not value:
			return None
		try:
			return json.loads(value)
		except ValueError:
			return None

	def get_app_usage(self, headers) -> dict:
		usage = self._header_json(headers.get("x-app-usage")) or {}
		return {
			"call_count": usage.get("call_count", 0),
			"total_cputime": usage.get("total_cputime", 0),
			"total_time": usage.get("total_time", 0),
			"retry_after": 60 * 60,
		}

	def get_business_usage(self, headers) -> dict | None:
		if not self.values.get("provider_id"):
			return None
		usage = self._header_json(headers.get("x-business-use-case-usage")) or {}
		entry = (usage.get(str(self.values["provider_id"])) or [None])[0] or {}
		return {
			"type": entry.get("type"),
			"call_count": entry.get("call_count", 0),
			"total_cputime": entry.get("total_cputime", 0),
			"total_time": entry.get("total_time", 0),
			"retry_after": int(entry.get("estimated_time_to_regain_access", 0) or 0) * 60,
		}

	def build_response(self, response, ok_result=None):
		app = self.get_app_usage(response.headers)
		business = self.get_business_usage(response.headers)
		about, retry_after, app_level = False, 0, False

		if app["call_count"] > 90 or app["total_time"] > 90 or app["total_cputime"] > 90:
			about, retry_after, app_level = True, app["retry_after"], True
		if (not app_level and business and business["retry_after"] > 0
			and (business["call_count"] > 90 or business["total_time"] > 90 or business["total_cputime"] > 90)):
			about, retry_after = True, business["retry_after"]

		data = json_or_none(response)
		if not isinstance(data, dict):
			data = {} if response.ok else {"error": {
				"code": response.status_code,
				"message": f"Facebook answered with HTTP {response.status_code}.",
			}}

		if "error" not in data:
			return self.response(OK, ok_result(data) if ok_result else data, about, retry_after, app_level)

		error = data.get("error") or {}
		code = error.get("code")
		if code in RATE_LIMIT_CODES:
			retry_after = retry_after or DEFAULT_RETRY_AFTER
			return self.response(EXCEEDED_RATE_LIMIT, self.rate_limit_exceed_context(retry_after, error.get("message")),
				about, retry_after, app_level)
		if code == 190:
			return self.response(UNAUTHORIZED, ["access_token_expired"])
		return self.response(ERROR, data, about, retry_after, app_level)

	def is_permission_error(self, response) -> bool:
		code = response.get("error.code")
		return response.has_error() and (code in PERMISSION_CODES or (isinstance(code, int) and 200 <= code < 300))

	def follow_pages(self, url: str, params: dict | None, pages: int):
		items, response = [], None
		for _ in range(pages):
			response = self.build_response(http("GET", url, params=params))
			if not response.is_ok():
				if not items:
					return response
				break
			items += response.get("data") or []
			url, params = response.get("paging.next"), None
			if not url or response.rate_limit_about_to_be_exceeded:
				break
		return self.response(OK, {"data": items}, response.rate_limit_about_to_be_exceeded, response.retry_after,
			response.app_level)


	def get_user_account(self):
		response = http("GET", self.graph_url("me"), params={
			"fields": "id,name", "access_token": self.get_access_token().get("access_token"),
		})
		return self.build_response(response, lambda data: {
			"id": data["id"],
			"name": data["name"],
			"username": "",
			"image": f"{API_URL}/{self.api_version}/{data['id']}/picture?normal",
		})

	def get_account(self):
		return self.get_user_account()

	def publish_post(self, text, media, params=None):
		return self.response(NO_CONTENT, [])


class FacebookPageProvider(OAuthCodeChallenge, MetaProvider):
	key = "facebook_page"
	callback_response_keys = ("code", "state")
	display_name = "Facebook"
	only_user_account = False

	@classmethod
	def external_post_url(cls, account, provider_post_id):
		return f"https://www.facebook.com/{provider_post_id}"

	@classmethod
	def external_account_url(cls, account):
		return f"https://www.facebook.com/{account.get('username') or account.get('provider_id')}"

	def page_token(self) -> str:
		return self.get_access_token().get("page_access_token")

	def page_url(self, edge: str) -> str:
		return self.graph_url(f"{self.values.get('provider_id')}/{edge}")

	def get_auth_url(self) -> str:
		return build_url(f"https://www.facebook.com/{self.api_version}/dialog/oauth", {
			"client_id": self.client_id,
			"redirect_uri": self.redirect_url,
			"scope": self.scope,
			"response_type": "code",
			"state": self.make_oauth_state(),
		})

	def request_access_token(self, params: dict) -> dict:
		if not self.oauth_state_is_valid(params):
			return {"error": "The page expired. Please try again."}
		return super().request_access_token(params)

	def get_account(self):
		response = http("GET", self.graph_url("me"), params={
			"fields": "id,name,username,picture{url}", "access_token": self.page_token(),
		})
		return self.build_response(response, lambda data: {
			"id": data["id"],
			"name": data["name"],
			"username": data.get("username") or "",
			"image": ((data.get("picture") or {}).get("data") or {}).get("url"),
		})

	def get_entities(self, with_access_token: bool = False):
		response = http("GET", self.graph_url("me/accounts"), params={
			"fields": "id,name,username,picture{url}" + (",access_token" if with_access_token else ""),
			"limit": 200,
		}, headers={"Authorization": f"Bearer {self.get_access_token().get('access_token')}"})

		def entities(data):
			items = []
			for item in data.get("data") or []:
				entity = {
					"id": item["id"],
					"name": item["name"],
					"username": item.get("username") or "",
					"image": ((item.get("picture") or {}).get("data") or {}).get("url"),
				}
				if with_access_token:
					entity["access_token"] = {"access_token": item.get("access_token")}
				items.append(entity)
			return items

		return self.build_response(response, entities)

	def get_page_audience(self):
		return self.build_response(http("GET", self.graph_url(str(self.values.get("provider_id"))), params={
			"fields": "fan_count,followers_count", "access_token": self.page_token(),
		}))

	def get_page_insights(self):
		from datetime import UTC, datetime, timedelta

		today = datetime.now(UTC).date()
		return self.build_response(http("GET", self.page_url("insights"), params={
			"access_token": self.page_token(),
			"metric": "page_post_engagements,page_media_view",
			"period": "day",
			"since": (today - timedelta(days=90)).isoformat(),
			"until": today.isoformat(),
		}))

	def delete_post(self, provider_post_id):
		return self.response(OK, [])


	replies_unavailable = None
	COMMENT_FIELDS = "id,message,created_time,from{id,name,picture},parent{id},comments.limit(25){from{id},message,id,created_time}"

	def get_replies(self, since, state):
		page_id = str(self.values.get("provider_id"))
		posts = self.follow_pages(self.page_url("posts"), {
			"fields": f"id,message,created_time,permalink_url,comments.limit(50).order(reverse_chronological)"
				f"{{{self.COMMENT_FIELDS}}}",
			"since": int(since.timestamp()),
			"limit": 25,
			"access_token": self.page_token(),
		}, REPLY_PAGES)
		if not posts.is_ok():
			return posts
		result = {"posts": [], "comments": [], "state": state}
		for post in posts.get("data") or []:
			result["posts"].append({
				"id": post["id"], "text": post.get("message") or "", "url": post.get("permalink_url"),
				"created_at": post.get("created_time"),
			})
			for comment in (post.get("comments") or {}).get("data") or []:
				author = comment.get("from") or {}
				if str(author.get("id")) == page_id:
					continue
				ours = [c for c in (comment.get("comments") or {}).get("data") or []
					if str((c.get("from") or {}).get("id")) == page_id]
				result["comments"].append({
					"id": comment["id"],
					"post_id": post["id"],
					"parent_id": (comment.get("parent") or {}).get("id"),
					"author_id": author.get("id"),
					"author_name": author.get("name") or "Facebook user",
					"author_handle": "",
					"author_avatar": ((author.get("picture") or {}).get("data") or {}).get("url"),
					"text": comment.get("message") or "",
					"created_at": comment.get("created_time"),
					"answered": bool(ours),
					"answer": _answer(ours[0], "message", "created_time") if ours else None,
				})
		return self.response(OK, result, posts.rate_limit_about_to_be_exceeded, posts.retry_after, posts.app_level)

	def post_reply(self, comment, text):
		response = http("POST", self.graph_url(f"{comment['comment_id']}/comments"),
			data={"message": text, "access_token": self.page_token()})
		return self.build_response(response, lambda data: {"id": data["id"]})


	def publish_post(self, text, media, params=None):
		state = (params or {}).get("resume") or {}
		if len(media) == 1 and media[0].is_video():
			return self.publish_video(text, media[0], state)
		return self.publish_feed_post(text, media, state)

	def publish_feed_post(self, text, media, state):
		photos = self.upload_photos([m for m in media if m.is_image()], state)
		if not photos.is_ok():
			return photos

		payload = {"message": text, "access_token": self.page_token()}
		ids = photos.get("ids") or []
		if ids:
			payload["attached_media"] = [{"media_fbid": i} for i in ids]

		response = http("POST", self.page_url("feed"), json=payload, timeout=60)
		result = self.build_response(response, lambda data: {"id": data["id"]})
		return result.with_resume_state({"photos": ids}) if result.has_exceeded_rate_limit() else result

	def upload_photos(self, photos: list, state: dict):
		ids = {int(k): v for k, v in (state.get("photos") or {}).items()} if isinstance(state.get("photos"), dict) \
			else dict(enumerate(state.get("photos") or []))
		started = time.monotonic()
		missing = [p for p in range(len(photos)) if p not in ids]

		for start in range(0, len(missing), 5):
			if self.upload_budget_exhausted(started):
				return self.pending_response({"photos": _ids_state(ids)})
			chunk = missing[start:start + 5]
			failure, lost = None, False
			for position, result in zip(chunk, self._send_photos([photos[p] for p in chunk]), strict=True):
				if isinstance(result, ConnectionLost):
					lost = True
					continue
				if isinstance(result, Exception):
					raise result
				response = self.build_response(result)
				if response.is_ok() and response.id:
					ids[position] = response.id
					continue
				failure = failure or self._photo_failure(photos[position], response)
			if failure:
				return failure.with_resume_state({"photos": _ids_state(ids)}) if failure.has_exceeded_rate_limit() else failure
			if lost:
				return self.retry_lost_connection({**state, "photos": _ids_state(ids)})

		return self.response(OK, {"ids": [ids[k] for k in sorted(ids)]})

	def _send_photos(self, photos: list) -> list:
		token = self.page_token()
		url = self.page_url("photos")
		payloads = []
		for photo in photos:
			try:
				payloads.append((photo, photo.read_bytes()))
			except Exception as e:
				payloads.append((photo, e))

		def send(payload):
			photo, contents = payload
			if isinstance(contents, Exception) or contents is None:
				return contents or FileNotFoundError(f"File {photo.name} could not be read.")
			try:
				return http("POST", url, data={"published": "false", "access_token": token},
					files={"source": (photo.filename, contents, photo.mime_type)}, timeout=120)
			except Exception as e:
				return e

		with ThreadPoolExecutor(max_workers=5) as pool:
			return list(pool.map(send, payloads))

	def _photo_failure(self, photo, result):
		if result.has_exceeded_rate_limit() or result.is_unauthorized():
			return result
		reason = result.get("error.error_user_msg") or result.get("error.message") or "upload failed"
		return self.response(ERROR, [f"File {photo.name}: {reason}"])

	def publish_video(self, text, video, state):
		if "finished" not in state:
			upload = self.upload_video(video, state)
			if not upload.is_ok():
				return upload
			return self.finish_video(text, video, upload.context)
		return self.resolve_video_post(state)

	def upload_video(self, video, state):
		if "upload_session_id" not in state:
			try:
				session = self.build_response(http("POST", self.page_url("videos"), json={
					"upload_phase": "start", "file_size": video.size, "access_token": self.page_token(),
				}))
			except ConnectionLost:
				return self.retry_lost_connection(state)
			if not session.is_ok():
				return session
			state = {k: session.context.get(k) for k in ("upload_session_id", "video_id", "start_offset", "end_offset")
				if k in session.context}

		if int(state["start_offset"]) == int(state["end_offset"]):
			return self.response(OK, state)

		started = time.monotonic()
		try:
			with video.open() as f:
				while int(state["start_offset"]) != int(state["end_offset"]):
					if self.upload_budget_exhausted(started):
						return self.pending_response(state)
					f.seek(int(state["start_offset"]))
					chunk = f.read(int(state["end_offset"]) - int(state["start_offset"]))
					response = self.build_response(http("POST", self.page_url("videos"), data={
						"upload_phase": "transfer",
						"upload_session_id": state["upload_session_id"],
						"start_offset": state["start_offset"],
						"access_token": self.page_token(),
					}, files={"video_file_chunk": (video.name, chunk, video.mime_type)}, timeout=120))
					if response.has_exceeded_rate_limit():
						return response.with_resume_state(state)
					if response.has_error():
						return response
					state = {**state, **{k: response.context[k] for k in ("start_offset", "end_offset") if k in response.context}}
					state.pop("lost_connections", None)
		except ConnectionLost:
			return self.retry_lost_connection(state)

		return self.response(OK, state)

	def finish_video(self, text, video, state):
		fields = {
			"upload_phase": "finish",
			"upload_session_id": state["upload_session_id"],
			"access_token": self.page_token(),
			"description": text,
		}
		files = {k: (None, str(v)) for k, v in fields.items()}
		thumb = video.read_bytes("thumb") if video.get_conversion("thumb") else None
		if thumb:
			files["thumb"] = ("thumb.jpg", thumb, "image/jpeg")
		try:
			response = self.build_response(http("POST", self.page_url("videos"), files=files, timeout=120))
		except ConnectionLost:
			return self.poll_again({"video_id": state["video_id"], "finished": False})

		if response.has_exceeded_rate_limit():
			return response.with_resume_state(state)
		if response.has_error():
			return response
		if not response.get("success"):
			return self.response(ERROR, ["Error uploading video file."])
		return self.poll_again({"video_id": state["video_id"], "finished": True})

	def resolve_video_post(self, state):
		video_id = state["video_id"]
		try:
			video = self.build_response(http("GET", self.graph_url(str(video_id)), params={
				"fields": "post_id,status", "access_token": self.page_token(),
			}))
		except ConnectionLost:
			video = self.pending_response({})

		if video.is_ok() and video.get("status.video_status") in ("error", "expired"):
			reason = video.get("status.processing_phase.errors.0.message") or "Facebook could not process the video."
			return self.response(ERROR, [reason])

		post_id = video.get("post_id") if video.is_ok() else None
		if post_id and video.get("status.publishing_phase.status") == "complete":
			return self._video_post(post_id)

		if pending := self.poll_again(state, max_polls=12):
			return pending

		if not post_id and not state.get("finished"):
			return self.response(ERROR, ["The connection to the social network was lost."])

		return self._video_post(post_id) if post_id else self.response(OK, {"id": video_id})

	def _video_post(self, post_id: str):
		post_id = str(post_id)
		return self.response(OK, {"id": post_id if "_" in post_id else f"{self.values.get('provider_id')}_{post_id}"})


def _ids_state(ids: dict) -> dict:
	return {str(k): v for k, v in ids.items()}


def _answer(item: dict, text_key: str, time_key: str) -> dict:
	return {"id": str(item.get("id") or ""), "text": item.get(text_key) or "", "created_at": parse_time(item.get(time_key))}
