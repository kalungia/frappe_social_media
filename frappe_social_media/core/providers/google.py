# Copyright (c) 2026, Abraham Kalungi
# License: AGPL-3.0. See license.txt

import time

from frappe_social_media.core.providers.base import (
	ERROR,
	OK,
	ConnectionLost,
	PostConfigs,
	http,
	parse_time,
)
from frappe_social_media.core.providers.media import PublicUrlRequired
from frappe_social_media.core.providers.oauth2 import OAuth2Provider

UPLOAD_CHUNK = 8 * 1024 * 1024
QUOTA_RETRY_AFTER = 60 * 60
QUOTA_REASONS = ("quotaExceeded", "rateLimitExceeded", "userRateLimitExceeded", "uploadLimitExceeded",
	"RATE_LIMIT_EXCEEDED", "RESOURCE_EXHAUSTED")


class GoogleProvider(OAuth2Provider):
	service_name = "google"
	authorize_url = "https://accounts.google.com/o/oauth2/v2/auth"
	token_url = "https://oauth2.googleapis.com/token"
	use_pkce = True

	def auth_params(self) -> dict:
		return {"access_type": "offline", "prompt": "consent", "include_granted_scopes": "true"}

	@staticmethod
	def _errors(body) -> list[dict]:
		error = body.get("error") if isinstance(body, dict) else None
		if not isinstance(error, dict):
			return []
		return [*(error.get("errors") or []), *(error.get("details") or [])]

	def is_rate_limited(self, response, body) -> bool:
		if response.status_code == 429:
			return True
		if response.status_code != 403:
			return False
		error = body.get("error") if isinstance(body, dict) else None
		status = error.get("status") if isinstance(error, dict) else None
		return status in QUOTA_REASONS or any(e.get("reason") in QUOTA_REASONS for e in self._errors(body))

	def rate_limit_retry_after(self, response, body) -> int:
		return QUOTA_RETRY_AFTER if response.status_code == 403 else super().rate_limit_retry_after(response, body)

	def revoke_token(self):
		token = self.get_access_token()
		value = token.get("refresh_token") or token.get("access_token")
		if value:
			http("POST", "https://oauth2.googleapis.com/revoke", data={"token": value})


YOUTUBE_URL = "https://www.googleapis.com/youtube/v3/"


class YoutubeProvider(GoogleProvider):
	key = "youtube"
	display_name = "YouTube"
	scopes = (
		"https://www.googleapis.com/auth/youtube.upload",
		"https://www.googleapis.com/auth/youtube.readonly",
		"https://www.googleapis.com/auth/youtube.force-ssl",
	)
	replies_unavailable = None
	reply_videos = 25

	def lacks_reply_permission(self) -> bool:
		granted = (self.get_access_token() or {}).get("scope")
		return bool(granted) and "youtube.force-ssl" not in granted

	def get_replies(self, since, state):
		if prepared := self.prepare_request():
			return prepared
		uploads = state.get("uploads")
		if not uploads:
			channel = self.build_response(self.api("GET", f"{YOUTUBE_URL}channels", params={"part": "contentDetails", "mine": "true"}))
			if not channel.is_ok():
				return channel
			uploads = (((channel.get("items") or [{}])[0].get("contentDetails") or {}).get("relatedPlaylists") or {}).get("uploads")
			if not uploads:
				return self.response(OK, {"posts": [], "comments": [], "state": state})
			state["uploads"] = uploads
		items = self.build_response(self.api("GET", f"{YOUTUBE_URL}playlistItems", params={
			"part": "snippet,contentDetails", "playlistId": uploads, "maxResults": self.reply_videos,
		}))
		if not items.is_ok():
			return items
		me = str(self.values.get("provider_id"))
		result = {"posts": [], "comments": [], "state": state}
		for item in items.get("items") or []:
			snippet = item.get("snippet") or {}
			video_id = (item.get("contentDetails") or {}).get("videoId") or (snippet.get("resourceId") or {}).get("videoId")
			published = (item.get("contentDetails") or {}).get("videoPublishedAt") or snippet.get("publishedAt")
			if not video_id or (parse_time(published) or since) < since:
				continue
			result["posts"].append({"id": video_id, "text": snippet.get("title") or "",
				"url": f"https://www.youtube.com/watch?v={video_id}", "created_at": published})
			threads = self.build_response(self.api("GET", f"{YOUTUBE_URL}commentThreads", params={
				"part": "snippet,replies", "videoId": video_id, "maxResults": 100, "order": "time", "textFormat": "plainText",
			}))
			if not threads.is_ok():
				if "disabled" in str(threads.context).lower():
					continue
				if result["comments"] or threads.has_exceeded_rate_limit():
					break
				return threads
			for thread in threads.get("items") or []:
				top = ((thread.get("snippet") or {}).get("topLevelComment") or {})
				data = top.get("snippet") or {}
				author = (data.get("authorChannelId") or {}).get("value")
				if author == me:
					continue
				ours = [r for r in (thread.get("replies") or {}).get("comments") or []
					if ((r.get("snippet") or {}).get("authorChannelId") or {}).get("value") == me]
				answer = ours[-1] if ours else None
				result["comments"].append({
					"id": top.get("id") or thread["id"],
					"post_id": video_id,
					"parent_id": None,
					"author_id": author,
					"author_name": data.get("authorDisplayName") or "YouTube user",
					"author_handle": (data.get("authorDisplayName") or "").lstrip("@") if (data.get("authorDisplayName") or "").startswith("@") else "",
					"author_avatar": data.get("authorProfileImageUrl"),
					"text": data.get("textOriginal") or data.get("textDisplay") or "",
					"created_at": data.get("publishedAt"),
					"answered": bool(answer),
					"answer": {"id": answer["id"], "text": (answer.get("snippet") or {}).get("textOriginal") or "",
						"created_at": parse_time((answer.get("snippet") or {}).get("publishedAt"))} if answer else None,
				})
		return self.response(OK, result)

	def post_reply(self, comment, text):
		if prepared := self.prepare_request():
			return prepared
		response = self.api("POST", f"{YOUTUBE_URL}comments", params={"part": "snippet"},
			json={"snippet": {"parentId": comment["comment_id"], "textOriginal": text}})
		return self.build_response(response, lambda body: {"id": body["id"]})

	@classmethod
	def post_configs(cls, account_data=None):
		configs = PostConfigs().configure(simultaneous=True, min_text=0, max_text=5000, min_media=1,
			max_photos=0, max_videos=1, max_gifs=0, allow_mixing=False, text_operator="and")
		return configs

	@classmethod
	def external_post_url(cls, account, provider_post_id):
		return f"https://www.youtube.com/watch?v={provider_post_id}"

	@classmethod
	def external_account_url(cls, account):
		return f"https://www.youtube.com/channel/{account.get('provider_id')}"

	def get_account(self):
		if prepared := self.prepare_request():
			return prepared
		response = self.api("GET", "https://www.googleapis.com/youtube/v3/channels", params={"part": "snippet", "mine": "true"})
		result = self.build_response(response)
		if not result.is_ok():
			return result
		items = result.get("items") or []
		if not items:
			return self.response(ERROR, ["This Google account has no YouTube channel."])
		channel = items[0]
		snippet = channel.get("snippet") or {}
		thumbnails = snippet.get("thumbnails") or {}
		return self.response(OK, {
			"id": channel["id"],
			"name": snippet.get("title") or "",
			"username": (snippet.get("customUrl") or "").lstrip("@"),
			"image": ((thumbnails.get("high") or thumbnails.get("medium") or thumbnails.get("default")) or {}).get("url"),
		})

	def get_account_metrics(self):
		if prepared := self.prepare_request():
			return prepared
		response = self.api("GET", "https://www.googleapis.com/youtube/v3/channels", params={"part": "statistics", "mine": "true"})
		return self.build_response(response, lambda body: {
			"followers_count": int((((body.get("items") or [{}])[0]).get("statistics") or {}).get("subscriberCount") or 0),
		})

	@staticmethod
	def video_title(text: str, title: str | None) -> str:
		title = (title or "").strip() or next((line.strip() for line in (text or "").splitlines() if line.strip()), "")
		title = title.replace("<", "").replace(">", "")
		return (title[:100] or "Untitled").strip()

	def publish_post(self, text, media, params=None):
		if prepared := self.prepare_request():
			return prepared
		params = params or {}
		state = dict(params.get("resume") or {})
		videos = [m for m in media if m.is_video()]
		if len(videos) != 1:
			return self.response(ERROR, ["YouTube needs one video."])
		video = videos[0]
		try:
			if not state.get("session_url"):
				privacy = params.get("privacy_status") if params.get("privacy_status") in ("public", "unlisted", "private") else "public"
				session = self.api("POST", "https://www.googleapis.com/upload/youtube/v3/videos", params={
					"uploadType": "resumable", "part": "snippet,status",
				}, headers={
					"X-Upload-Content-Length": str(video.size),
					"X-Upload-Content-Type": video.mime_type or "video/*",
				}, json={
					"snippet": {"title": self.video_title(text, params.get("title")), "description": text, "categoryId": "22"},
					"status": {"privacyStatus": privacy, "selfDeclaredMadeForKids": bool(params.get("made_for_kids"))},
				})
				started = self.build_response(session)
				if not started.is_ok():
					return started
				if not session.headers.get("location"):
					return self.response(ERROR, ["YouTube did not start the upload."])
				state = {"session_url": session.headers["location"], "offset": 0}
			return self.upload(video, state)
		except ConnectionLost:
			return self.retry_lost_connection(state)

	def upload(self, video, state: dict):
		size = video.size
		offset = int(state.get("offset") or 0)
		if state.get("lost_connections") or state.get("ask_offset"):
			status = self.api("PUT", state["session_url"], headers={"Content-Range": f"bytes */{size}"}, data=b"")
			if status.status_code in (200, 201):
				return self._uploaded(status)
			if status.status_code == 404:
				return self.response(ERROR, ["The YouTube upload session expired. Publish the post again."])
			offset = self._next_offset(status)
		started = time.monotonic()
		with video.open() as f:
			while offset < size:
				if self.upload_budget_exhausted(started):
					return self.pending_response({"session_url": state["session_url"], "offset": offset, "ask_offset": True})
				f.seek(offset)
				chunk = f.read(UPLOAD_CHUNK)
				end = offset + len(chunk) - 1
				response = self.api("PUT", state["session_url"], data=chunk, headers={
					"Content-Length": str(len(chunk)),
					"Content-Range": f"bytes {offset}-{end}/{size}",
				}, timeout=300)
				if response.status_code in (200, 201):
					return self._uploaded(response)
				if response.status_code != 308:
					result = self.build_response(response)
					resume = {"session_url": state["session_url"], "offset": offset, "ask_offset": True}
					return result.with_resume_state(resume) if result.has_exceeded_rate_limit() else result
				offset = self._next_offset(response)
		return self.pending_response({"session_url": state["session_url"], "offset": offset, "ask_offset": True}, 30)

	@staticmethod
	def _next_offset(response) -> int:
		received = response.headers.get("range")
		return int(received.rsplit("-", 1)[-1]) + 1 if received else 0

	def _uploaded(self, response):
		return self.build_response(response, lambda body: {"id": body["id"]})


ACCOUNT_MANAGEMENT_URL = "https://mybusinessaccountmanagement.googleapis.com/v1/"
BUSINESS_INFORMATION_URL = "https://mybusinessbusinessinformation.googleapis.com/v1/"
MY_BUSINESS_URL = "https://mybusiness.googleapis.com/v4/"
CALL_TO_ACTIONS = ("BOOK", "ORDER", "SHOP", "LEARN_MORE", "SIGN_UP", "CALL")


class GoogleBusinessProvider(GoogleProvider):
	key = "gbp"
	display_name = "Google Business Profile"
	only_user_account = False
	scopes = ("https://www.googleapis.com/auth/business.manage",)

	@classmethod
	def post_configs(cls, account_data=None):
		return PostConfigs().configure(simultaneous=True, min_text=1, max_text=1500, min_media=1,
			max_photos=1, max_videos=0, max_gifs=0, allow_mixing=False)

	@classmethod
	def external_post_url(cls, account, provider_post_id):
		return cls.external_account_url(account)

	@classmethod
	def external_account_url(cls, account):
		return (account.get("data") or {}).get("maps_uri") or "https://business.google.com/"

	def location_name(self) -> str:
		data = self.values.get("data") or {}
		return f"{data.get('account')}/locations/{self.values.get('provider_id')}"

	@staticmethod
	def _location(location: dict, account: str) -> dict:
		location_id = location["name"].rsplit("/", 1)[-1]
		address = location.get("storefrontAddress") or {}
		return {
			"id": location_id,
			"name": location.get("title") or location_id,
			"username": address.get("locality") or "",
			"image": None,
			"data": {
				"account": account,
				"maps_uri": (location.get("metadata") or {}).get("mapsUri"),
				"suffix": {"value": ", ".join(filter(None, [*(address.get("addressLines") or [])[:1], address.get("locality")]))},
			},
		}

	def get_entities(self, with_access_token: bool = False):
		if prepared := self.prepare_request():
			return prepared
		accounts = self.build_response(self.api("GET", ACCOUNT_MANAGEMENT_URL + "accounts", params={"pageSize": 20}))
		if not accounts.is_ok():
			return accounts
		entities = []
		for account in accounts.get("accounts") or []:
			page_token = ""
			for _ in range(10):
				params = {"readMask": "name,title,storefrontAddress,metadata", "pageSize": 100}
				if page_token:
					params["pageToken"] = page_token
				locations = self.build_response(self.api("GET", f"{BUSINESS_INFORMATION_URL}{account['name']}/locations", params=params))
				if not locations.is_ok():
					return locations
				for location in locations.get("locations") or []:
					entity = self._location(location, account["name"])
					if with_access_token:
						entity["access_token"] = {}
					entities.append(entity)
				page_token = locations.get("nextPageToken")
				if not page_token:
					break
		return self.response(OK, entities)

	def get_account(self):
		if prepared := self.prepare_request():
			return prepared
		data = self.values.get("data") or {}
		response = self.api("GET", f"{BUSINESS_INFORMATION_URL}locations/{self.values.get('provider_id')}",
			params={"readMask": "name,title,storefrontAddress,metadata"})
		return self.build_response(response, lambda body: self._location(body, data.get("account")))

	def publish_post(self, text, media, params=None):
		if prepared := self.prepare_request():
			return prepared
		params = params or {}
		payload = {"languageCode": params.get("language") or "en", "summary": text, "topicType": "STANDARD"}
		photos = [m for m in media if m.is_image()]
		try:
			if photos:
				payload["media"] = [{"mediaFormat": "PHOTO", "sourceUrl": photos[0].public_url()}]
		except PublicUrlRequired as e:
			return self.response(ERROR, [str(e)])
		action = params.get("call_to_action")
		if action in CALL_TO_ACTIONS:
			payload["callToAction"] = {"actionType": action}
			if action != "CALL":
				if not params.get("call_to_action_url"):
					return self.response(ERROR, ["The Google Business Profile button needs a link."])
				payload["callToAction"]["url"] = params["call_to_action_url"]

		response = self.api("POST", f"{MY_BUSINESS_URL}{self.location_name()}/localPosts", json=payload)
		return self.build_response(response, lambda body: {
			"id": body["name"], "data": {"url": body.get("searchUrl")} if body.get("searchUrl") else None,
		})


	replies_unavailable = None
	REVIEWS_POST = "reviews"
	STARS = {"ONE": 1, "TWO": 2, "THREE": 3, "FOUR": 4, "FIVE": 5}

	def get_replies(self, since, state):
		if prepared := self.prepare_request():
			return prepared
		response = self.build_response(self.api("GET", f"{MY_BUSINESS_URL}{self.location_name()}/reviews",
			params={"pageSize": 50, "orderBy": "updateTime desc"}))
		if not response.is_ok():
			return response
		comments = []
		for review in response.get("reviews") or []:
			created = parse_time(review.get("createTime"))
			if created and created < since:
				continue
			reviewer = review.get("reviewer") or {}
			reply = review.get("reviewReply")
			stars = self.STARS.get(review.get("starRating"))
			comments.append({
				"id": review["name"],
				"post_id": self.REVIEWS_POST,
				"parent_id": None,
				"author_id": "",
				"author_name": reviewer.get("displayName") or "Google user",
				"author_handle": "",
				"author_avatar": reviewer.get("profilePhotoUrl"),
				"text": review.get("comment") or (f"{stars}-star rating, no text." if stars else ""),
				"created_at": review.get("createTime"),
				"answered": bool(reply),
				"answer": {"id": f"{review['name']}/reply", "text": reply.get("comment") or "",
					"created_at": parse_time(reply.get("updateTime"))} if reply else None,
				"data": {"stars": stars},
			})
		post = {"id": self.REVIEWS_POST, "text": f"Reviews of {self.values.get('name') or 'your Business Profile'} on Google",
			"url": (self.values.get("data") or {}).get("maps_uri"), "created_at": None}
		return self.response(OK, {"posts": [post] if comments else [], "comments": comments, "state": state})

	def post_reply(self, comment, text):
		if prepared := self.prepare_request():
			return prepared
		response = self.api("PUT", f"{MY_BUSINESS_URL}{comment['comment_id']}/reply", json={"comment": text})
		return self.build_response(response, lambda body: {"id": f"{comment['comment_id']}/reply"})

	def delete_post(self, provider_post_id):
		if prepared := self.prepare_request():
			return prepared
		response = self.api("DELETE", f"{MY_BUSINESS_URL}{provider_post_id}")
		return self.response(OK, []) if response.status_code in (200, 204, 404) else self.build_response(response)
