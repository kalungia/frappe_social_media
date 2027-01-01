# Copyright (c) 2026, Abraham Kalungi
# License: AGPL-3.0. See license.txt

import time

from frappe_social_media.core.providers.base import (
	ERROR,
	OK,
	UNAUTHORIZED,
	ConnectionLost,
	PostConfigs,
	build_url,
	http,
	json_or_none,
)
from frappe_social_media.core.providers.facebook import API_URL as FACEBOOK_API_URL
from frappe_social_media.core.providers.facebook import REPLY_PAGES, MetaProvider, _answer
from frappe_social_media.core.providers.meta_containers import ContainerPublisher
from frappe_social_media.core.providers.oauth import OAuthCodeChallenge
from frappe_social_media.core.providers.oauth2 import PAGE_EXPIRED
from frappe_social_media.inertia import ValidationError

INSTAGRAM_API_URL = "https://graph.instagram.com"
INSTAGRAM_LOGIN = "instagram"
FACEBOOK_LOGIN = "facebook"
LOGINS = (INSTAGRAM_LOGIN, FACEBOOK_LOGIN)

INSTAGRAM_LOGIN_SCOPES = [
	"instagram_business_basic",
	"instagram_business_content_publish",
	"instagram_business_manage_insights",
	"instagram_business_manage_comments",
]
FACEBOOK_LOGIN_SCOPES = [
	"business_management",
	"pages_show_list",
	"pages_read_engagement",
	"instagram_basic",
	"instagram_content_publish",
	"instagram_manage_insights",
	"instagram_manage_comments",
]
POST_TYPES = ("post", "reel", "story")


class InstagramProvider(ContainerPublisher, OAuthCodeChallenge, MetaProvider):
	key = "instagram"
	display_name = "Instagram"
	service_name = "instagram"
	callback_response_keys = ("code", "state")
	refresh_lead_time_minutes = 7 * 24 * 60

	def __init__(self, *args, **kwargs):
		super().__init__(*args, **kwargs)
		login = (self.values.get("data") or {}).get("login") or self.config.get("login")
		self.login = login if login in LOGINS else INSTAGRAM_LOGIN

	@classmethod
	def credentials(cls) -> dict:
		from frappe_social_media.core.services import ServiceManager

		return dict(ServiceManager.configuration(cls.service_name) or {})

	@classmethod
	def post_configs(cls, account_data=None):
		return PostConfigs().configure(simultaneous=True, min_text=0, max_text=2200, min_media=1,
			max_photos=10, max_videos=10, max_gifs=0, allow_mixing=True, text_operator="and")

	@classmethod
	def external_post_url(cls, account, provider_post_id):
		return cls.external_account_url(account)

	@classmethod
	def external_account_url(cls, account):
		return f"https://www.instagram.com/{account.get('username')}/" if account.get("username") else ""

	def is_only_user_account(self) -> bool:
		return self.login == INSTAGRAM_LOGIN

	def get_supported_scope_list(self) -> list[str]:
		return FACEBOOK_LOGIN_SCOPES

	def graph_url(self, path: str) -> str:
		base = INSTAGRAM_API_URL if self.login == INSTAGRAM_LOGIN else FACEBOOK_API_URL
		return f"{base}/{self.api_version}/{path}"

	def token(self) -> str:
		token = self.get_access_token()
		return token.get("page_access_token") or token.get("access_token") or ""


	def get_auth_url(self) -> str:
		if not self.client_id:
			raise ValidationError({"service_auth": "Could not start the Instagram authorization. Check the Instagram service credentials."})
		if self.login == FACEBOOK_LOGIN:
			return build_url(f"https://www.facebook.com/{self.api_version}/dialog/oauth", {
				"client_id": self.client_id,
				"redirect_uri": self.redirect_url,
				"scope": ",".join(FACEBOOK_LOGIN_SCOPES),
				"response_type": "code",
				"state": self.make_oauth_state(),
			})
		return build_url("https://www.instagram.com/oauth/authorize", {
			"client_id": self.client_id,
			"redirect_uri": self.redirect_url,
			"scope": ",".join(INSTAGRAM_LOGIN_SCOPES),
			"response_type": "code",
			"enable_fb_login": 0,
			"force_reauth": "true",
			"state": self.make_oauth_state(),
		})

	def request_access_token(self, params: dict) -> dict:
		state_is_valid = self.oauth_state_is_valid(params)
		self.clear_code_verifier_session()
		if not state_is_valid:
			return {"error": PAGE_EXPIRED}
		if self.login == FACEBOOK_LOGIN:
			token = MetaProvider.request_access_token(self, params)
			return token if token.get("error") else {**token, "login": FACEBOOK_LOGIN}

		response = http("POST", "https://api.instagram.com/oauth/access_token", data={
			"client_id": self.client_id,
			"client_secret": self.client_secret,
			"grant_type": "authorization_code",
			"redirect_uri": self.redirect_url,
			"code": str(params.get("code") or "").removesuffix("#_"),
		}, timeout=60)
		body = json_or_none(response) or {}
		if isinstance(body.get("data"), list) and body["data"]:
			body = body["data"][0]
		if not body.get("access_token"):
			return {"error": body.get("error_message") or (body.get("error") or {}).get("message")
				or "Instagram did not grant access. Try again."}

		long_lived = json_or_none(http("GET", f"{INSTAGRAM_API_URL}/access_token", params={
			"grant_type": "ig_exchange_token",
			"client_secret": self.client_secret,
			"access_token": body["access_token"],
		})) or {}
		if not long_lived.get("access_token"):
			return {"error": (long_lived.get("error") or {}).get("message") or "Could not get a long-lived access token."}
		return self._token(long_lived)

	@staticmethod
	def _token(body: dict) -> dict:
		expires = body.get("expires_in")
		return {
			"access_token": body["access_token"],
			"expires_in": int(time.time()) + int(expires) if expires else None,
			"login": INSTAGRAM_LOGIN,
		}

	def refresh_credential(self):
		token = self.get_access_token() or {}
		return token.get("access_token") if self.login == INSTAGRAM_LOGIN else None

	def refresh_token(self, refresh_token=None):
		try:
			response = self.build_response(http("GET", f"{INSTAGRAM_API_URL}/refresh_access_token", params={
				"grant_type": "ig_refresh_token", "access_token": refresh_token or self.refresh_credential(),
			}))
		except ConnectionLost as e:
			return self.response(ERROR, [str(e)])
		if not response.is_ok():
			return response
		return self.response(OK, self._token(response.context))

	def prepare_request(self):
		return self.refresh_token_if_needed()


	def _profile(self, data: dict, extra: dict | None = None) -> dict:
		return {
			"id": str(data.get("user_id") or data["id"]),
			"name": data.get("name") or data.get("username") or "",
			"username": data.get("username") or "",
			"image": data.get("profile_picture_url"),
			"data": {"login": self.login, **(extra or {})},
		}

	def get_account(self):
		if prepared := self.prepare_request():
			return prepared
		fields = "id,username,name,profile_picture_url"
		if self.login == INSTAGRAM_LOGIN:
			response = http("GET", self.graph_url("me"), params={"fields": f"user_id,{fields}", "access_token": self.token()})
			return self.build_response(response, lambda data: self._profile(data))
		data = self.values.get("data") or {}
		response = http("GET", self.graph_url(str(self.values.get("provider_id"))), params={
			"fields": fields, "access_token": self.token(),
		})
		return self.build_response(response, lambda body: self._profile(body, {"page_id": data.get("page_id")}))

	def get_entities(self, with_access_token: bool = False):
		response = http("GET", self.graph_url("me/accounts"), params={
			"fields": "id,name,access_token,instagram_business_account{id,username,name,profile_picture_url}",
			"limit": 200,
		}, headers={"Authorization": f"Bearer {self.get_access_token().get('access_token')}"})

		def entities(body):
			items = []
			for page in body.get("data") or []:
				instagram = page.get("instagram_business_account")
				if not instagram:
					continue
				entity = {
					"id": str(instagram["id"]),
					"name": instagram.get("name") or instagram.get("username") or page.get("name"),
					"username": instagram.get("username") or "",
					"image": instagram.get("profile_picture_url"),
					"data": {"login": FACEBOOK_LOGIN, "page_id": str(page["id"]),
						"suffix": {"value": f"@{instagram['username']}" if instagram.get("username") else page.get("name")}},
				}
				if with_access_token:
					entity["access_token"] = {"page_access_token": page.get("access_token")}
				items.append(entity)
			return items

		return self.build_response(response, entities)

	def get_account_metrics(self):
		if prepared := self.prepare_request():
			return prepared
		return self.build_response(http("GET", self.graph_url(str(self.values.get("provider_id"))), params={
			"fields": "followers_count,media_count", "access_token": self.token(),
		}))


	def owner_url(self, edge: str) -> str:
		return self.graph_url(f"{self.values.get('provider_id')}/{edge}")

	def object_url(self, object_id: str) -> str:
		return self.graph_url(str(object_id))

	def token_params(self) -> dict:
		return {"access_token": self.token()}

	@staticmethod
	def _media_payload(item, carousel_item: bool = False, reel: bool = False) -> dict:
		if item.is_video():
			payload = {"media_type": "VIDEO" if carousel_item else "REELS", "video_url": item.public_url()}
			if item.get_conversion("thumb") and not carousel_item:
				try:
					payload["cover_url"] = item.public_url("thumb")
				except Exception:
					pass
		else:
			payload = {"image_url": item.public_jpeg_url()}
		if carousel_item:
			payload["is_carousel_item"] = "true"
		return payload

	def container_payloads(self, text, media, options):
		post_type = options.get("type") if options.get("type") in POST_TYPES else "post"
		if post_type == "story":
			item = media[0]
			payload = {"media_type": "STORIES"}
			payload.update({"video_url": item.public_url()} if item.is_video() else {"image_url": item.public_jpeg_url()})
			return [], payload
		if len(media) == 1:
			payload = {**self._media_payload(media[0]), "caption": text}
			if media[0].is_video():
				payload["share_to_feed"] = "false" if post_type == "reel" else "true"
			return [], payload
		return [self._media_payload(item, carousel_item=True) for item in media], {"media_type": "CAROUSEL", "caption": text}

	def publish_post(self, text, media, params=None):
		if prepared := self.prepare_request():
			return prepared
		params = params or {}
		if not media:
			return self.response(ERROR, ["Instagram needs a photo or a video."])
		if params.get("type") == "story" and len(media) > 1:
			return self.response(ERROR, ["An Instagram story takes one photo or video."])
		if params.get("type") == "reel" and (len(media) != 1 or not media[0].is_video()):
			return self.response(ERROR, ["An Instagram reel takes one video."])
		return self.publish_containers(text, media, params)

	def delete_post(self, provider_post_id):
		return self.response(OK, [])


	replies_unavailable = None

	def get_replies(self, since, state):
		me, username = str(self.values.get("provider_id")), (self.values.get("username") or "").lower()
		if prepared := self.prepare_request():
			return prepared
		media = self.follow_pages(self.owner_url("media"), {
			"fields": "id,caption,timestamp,permalink,comments_count,"
				"comments.limit(50){id,text,timestamp,username,from{id,username},parent_id,replies{id,text,timestamp,username,from{id}}}",
			"since": int(since.timestamp()),
			"limit": 25,
			"access_token": self.token(),
		}, REPLY_PAGES)
		if not media.is_ok():
			return media

		def is_me(item):
			return str((item.get("from") or {}).get("id") or "") == me or (item.get("username") or "").lower() == username

		result = {"posts": [], "comments": [], "state": state}
		for post in media.get("data") or []:
			result["posts"].append({
				"id": post["id"], "text": post.get("caption") or "", "url": post.get("permalink"),
				"created_at": post.get("timestamp"),
			})
			for comment in (post.get("comments") or {}).get("data") or []:
				if is_me(comment):
					continue
				ours = [r for r in (comment.get("replies") or {}).get("data") or [] if is_me(r)]
				result["comments"].append({
					"id": comment["id"],
					"post_id": post["id"],
					"parent_id": comment.get("parent_id"),
					"author_id": (comment.get("from") or {}).get("id"),
					"author_name": comment.get("username") or (comment.get("from") or {}).get("username") or "Instagram user",
					"author_handle": comment.get("username") or "",
					"author_avatar": None,
					"text": comment.get("text") or "",
					"created_at": comment.get("timestamp"),
					"answered": bool(ours),
					"answer": _answer(ours[0], "text", "timestamp") if ours else None,
				})
		return self.response(OK, result, media.rate_limit_about_to_be_exceeded, media.retry_after, media.app_level)

	def post_reply(self, comment, text):
		if prepared := self.prepare_request():
			return prepared
		target = comment.get("parent_comment_id") or comment["comment_id"]
		response = http("POST", self.graph_url(f"{target}/replies"), data={"message": text, "access_token": self.token()})
		return self.build_response(response, lambda data: {"id": data["id"]})

	def build_response(self, response, ok_result=None):
		result = MetaProvider.build_response(self, response, ok_result)
		if result.has_error() and not result.is_unauthorized() and result.get("error.type") == "OAuthException" \
			and result.get("error.code") in (102, 190, 463, 467):
			return self.response(UNAUTHORIZED, ["access_token_expired"])
		return result
