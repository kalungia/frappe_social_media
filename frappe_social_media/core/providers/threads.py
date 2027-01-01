# Copyright (c) 2026, Abraham Kalungi
# License: AGPL-3.0. See license.txt

import time

from frappe_social_media.core.providers.base import (
	ERROR,
	OK,
	ConnectionLost,
	PostConfigs,
	build_url,
	due_for_recheck,
	http,
	json_or_none,
	prune_state,
)
from frappe_social_media.core.providers.facebook import REPLY_PAGES, MetaProvider, _answer
from frappe_social_media.core.providers.meta_containers import NOT_READY_CODES, ContainerPublisher
from frappe_social_media.core.providers.oauth import OAuthCodeChallenge
from frappe_social_media.core.providers.oauth2 import PAGE_EXPIRED
from frappe_social_media.inertia import ValidationError

API_URL = "https://graph.threads.net"
API_VERSION = "v1.0"
SCOPES = ["threads_basic", "threads_content_publish", "threads_manage_insights", "threads_delete",
	"threads_read_replies", "threads_manage_replies"]
READY_TRIES = 5


class ThreadsProvider(ContainerPublisher, OAuthCodeChallenge, MetaProvider):
	key = "threads"
	display_name = "Threads"
	service_name = "threads"
	callback_response_keys = ("code", "state")
	container_edge = "threads"
	publish_edge = "threads_publish"
	status_field = "status"
	status_fields = "status,error_message"
	refresh_lead_time_minutes = 7 * 24 * 60

	def __init__(self, *args, **kwargs):
		super().__init__(*args, **kwargs)
		self.api_version = API_VERSION

	@classmethod
	def credentials(cls) -> dict:
		from frappe_social_media.core.services import ServiceManager

		return dict(ServiceManager.configuration(cls.service_name) or {})

	@classmethod
	def post_configs(cls, account_data=None):
		return PostConfigs().configure(simultaneous=True, min_text=1, max_text=500, min_media=1,
			max_photos=20, max_videos=20, max_gifs=0, allow_mixing=True)

	@classmethod
	def external_post_url(cls, account, provider_post_id):
		return cls.external_account_url(account)

	@classmethod
	def external_account_url(cls, account):
		return f"https://www.threads.net/@{account.get('username')}" if account.get("username") else ""

	def get_supported_scope_list(self) -> list[str]:
		return SCOPES

	def graph_url(self, path: str) -> str:
		return f"{API_URL}/{API_VERSION}/{path}"

	def token(self) -> str:
		return self.get_access_token().get("access_token") or ""


	def get_auth_url(self) -> str:
		if not self.client_id:
			raise ValidationError({"service_auth": "Could not start the Threads authorization. Check the Threads service credentials."})
		return build_url("https://threads.net/oauth/authorize", {
			"client_id": self.client_id,
			"redirect_uri": self.redirect_url,
			"scope": ",".join(SCOPES),
			"response_type": "code",
			"state": self.make_oauth_state(),
		})

	def request_access_token(self, params: dict) -> dict:
		state_is_valid = self.oauth_state_is_valid(params)
		self.clear_code_verifier_session()
		if not state_is_valid:
			return {"error": PAGE_EXPIRED}
		body = json_or_none(http("POST", f"{API_URL}/oauth/access_token", data={
			"client_id": self.client_id,
			"client_secret": self.client_secret,
			"grant_type": "authorization_code",
			"redirect_uri": self.redirect_url,
			"code": params.get("code"),
		}, timeout=60)) or {}
		if not body.get("access_token"):
			return {"error": (body.get("error") or {}).get("message") or body.get("error_message")
				or "Threads did not grant access. Try again."}
		long_lived = json_or_none(http("GET", f"{API_URL}/access_token", params={
			"grant_type": "th_exchange_token",
			"client_secret": self.client_secret,
			"access_token": body["access_token"],
		})) or {}
		if not long_lived.get("access_token"):
			return {"error": (long_lived.get("error") or {}).get("message") or "Could not get a long-lived access token."}
		return self._token(long_lived)

	@staticmethod
	def _token(body: dict) -> dict:
		expires = body.get("expires_in")
		return {"access_token": body["access_token"], "expires_in": int(time.time()) + int(expires) if expires else None}

	def refresh_credential(self):
		return (self.get_access_token() or {}).get("access_token")

	def refresh_token(self, refresh_token=None):
		try:
			response = self.build_response(http("GET", f"{API_URL}/refresh_access_token", params={
				"grant_type": "th_refresh_token", "access_token": refresh_token or self.refresh_credential(),
			}))
		except ConnectionLost as e:
			return self.response(ERROR, [str(e)])
		if not response.is_ok():
			return response
		return self.response(OK, self._token(response.context))

	def prepare_request(self):
		return self.refresh_token_if_needed()


	def get_account(self):
		if prepared := self.prepare_request():
			return prepared
		response = http("GET", self.graph_url("me"), params={
			"fields": "id,username,name,threads_profile_picture_url", "access_token": self.token(),
		})
		return self.build_response(response, lambda data: {
			"id": str(data["id"]),
			"name": data.get("name") or data.get("username") or "",
			"username": data.get("username") or "",
			"image": data.get("threads_profile_picture_url"),
		})

	def get_account_metrics(self):
		if prepared := self.prepare_request():
			return prepared
		response = http("GET", self.graph_url(f"{self.values.get('provider_id')}/threads_insights"), params={
			"metric": "followers_count", "access_token": self.token(),
		})
		return self.build_response(response, lambda body: {
			"followers_count": next((int((m.get("total_value") or {}).get("value") or 0)
				for m in body.get("data") or [] if m.get("name") == "followers_count"), 0),
		})


	def owner_url(self, edge: str) -> str:
		return self.graph_url(f"{self.values.get('provider_id')}/{edge}")

	def object_url(self, object_id: str) -> str:
		return self.graph_url(str(object_id))

	def token_params(self) -> dict:
		return {"access_token": self.token()}

	@staticmethod
	def _media_payload(item) -> dict:
		if item.is_video():
			return {"media_type": "VIDEO", "video_url": item.public_url()}
		return {"media_type": "IMAGE", "image_url": item.public_url()}

	def container_payloads(self, text, media, options):
		if not media:
			return [], {"media_type": "TEXT", "text": text}
		if len(media) == 1:
			return [], {**self._media_payload(media[0]), "text": text}
		children = [{**self._media_payload(item), "is_carousel_item": "true"} for item in media]
		return children, {"media_type": "CAROUSEL", "text": text}

	def publish_post(self, text, media, params=None):
		if prepared := self.prepare_request():
			return prepared
		if not text and not media:
			return self.response(ERROR, ["A Threads post needs text or media."])
		return self.publish_containers(text, media, params)

	def delete_post(self, provider_post_id):
		if prepared := self.prepare_request():
			return prepared
		return self.build_response(http("DELETE", self.graph_url(str(provider_post_id)), params=self.token_params()))


	replies_unavailable = None

	def get_replies(self, since, state):
		if prepared := self.prepare_request():
			return prepared
		posts = self.follow_pages(self.owner_url("threads"), {
			"fields": "id,text,timestamp,permalink", "since": int(since.timestamp()), "limit": 25,
			"access_token": self.token(),
		}, REPLY_PAGES)
		if not posts.is_ok():
			return posts
		now = time.time()
		result = {"posts": [], "comments": [], "state": state}
		for post in posts.get("data") or []:
			result["posts"].append({"id": post["id"], "text": post.get("text") or "", "url": post.get("permalink"),
				"created_at": post.get("timestamp")})
			if not due_for_recheck(state, post["id"], post.get("timestamp"), now):
				continue
			thread = self.follow_pages(self.graph_url(f"{post['id']}/conversation"), {
				"fields": "id,text,username,timestamp,replied_to,is_reply_owned_by_me,permalink",
				"reverse": "false", "limit": 100, "access_token": self.token(),
			}, 2)
			if not thread.is_ok():
				state["checked"].pop(post["id"], None)
				if result["comments"] or thread.has_exceeded_rate_limit():
					break
				return thread
			result["comments"] += self._conversation(post["id"], thread.get("data") or [])
			if thread.rate_limit_about_to_be_exceeded:
				break
		prune_state(state, {p["id"] for p in result["posts"]})
		return self.response(OK, result)

	def _conversation(self, post_id: str, items: list[dict]) -> list[dict]:
		mine = {i["id"] for i in items if i.get("is_reply_owned_by_me")}
		answers = {}
		for item in items:
			if item["id"] in mine:
				answers.setdefault((item.get("replied_to") or {}).get("id"), item)
		comments = []
		for item in items:
			parent = (item.get("replied_to") or {}).get("id")
			if item["id"] in mine or (parent != post_id and parent not in mine):
				continue
			answer = answers.get(item["id"])
			comments.append({
				"id": item["id"],
				"post_id": post_id,
				"parent_id": parent if parent != post_id else None,
				"author_id": item.get("username"),
				"author_name": item.get("username") or "Threads user",
				"author_handle": item.get("username") or "",
				"author_avatar": None,
				"text": item.get("text") or "",
				"created_at": item.get("timestamp"),
				"answered": bool(answer),
				"answer": _answer(answer, "text", "timestamp") if answer else None,
			})
		return comments

	def post_reply(self, comment, text):
		if prepared := self.prepare_request():
			return prepared
		created = self.create_container({"media_type": "TEXT", "text": text, "reply_to_id": comment["comment_id"]})
		if not created.is_ok():
			return created
		for attempt in range(READY_TRIES):
			published = self.build_response(http("POST", self.owner_url(self.publish_edge),
				data={"creation_id": created.id, **self.token_params()}, timeout=60))
			if not (published.has_error() and published.get("error.code") in NOT_READY_CODES):
				break
			time.sleep(1 + attempt)
		if not published.is_ok():
			return published
		return self.response(OK, {"id": str(published.id)})
