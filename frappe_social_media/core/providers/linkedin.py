# Copyright (c) 2026, Abraham Kalungi
# License: AGPL-3.0. See license.txt

import re
import time
from urllib.parse import quote

from frappe_social_media.core.providers.base import (
	ERROR,
	OK,
	ConnectionLost,
	PostConfigs,
	http,
)
from frappe_social_media.core.providers.oauth2 import OAuth2Provider

API_URL = "https://api.linkedin.com"
API_VERSION = "202610"
VIDEO_CHUNK = 4 * 1024 * 1024
MAX_POLLS = 30
RESERVED = re.compile(r"([\\|{}@\[\]()<>*_~])")


def escape_commentary(text: str) -> str:
	return RESERVED.sub(r"\\\1", text or "")


class LinkedinProvider(OAuth2Provider):
	key = "linkedin"
	display_name = "LinkedIn"
	replies_unavailable = "Replies from LinkedIn aren't available: LinkedIn opens comments only to its approved partner apps."
	service_name = "linkedin"
	authorize_url = "https://www.linkedin.com/oauth/v2/authorization"
	token_url = "https://www.linkedin.com/oauth/v2/accessToken"
	scopes = ("openid", "profile", "w_member_social")

	@classmethod
	def post_configs(cls, account_data=None):
		return PostConfigs().configure(simultaneous=True, min_text=1, max_text=3000, min_media=1,
			max_photos=20, max_videos=1, max_gifs=1, allow_mixing=False)

	@classmethod
	def external_post_url(cls, account, provider_post_id):
		return f"https://www.linkedin.com/feed/update/{provider_post_id}/"

	@classmethod
	def external_account_url(cls, account):
		return f"https://www.linkedin.com/in/{account['username']}/" if account.get("username") else "https://www.linkedin.com/feed/"

	def author_urn(self) -> str:
		return f"urn:li:person:{self.values.get('provider_id')}"


	def rest(self, method: str, path: str, **kwargs):
		headers = {"LinkedIn-Version": API_VERSION, "X-Restli-Protocol-Version": "2.0.0", **kwargs.pop("headers", {})}
		return self.api(method, f"{API_URL}/rest/{path}", headers=headers, **kwargs)

	def is_unauthorized(self, response, body) -> bool:
		return response.status_code == 401 or (isinstance(body, dict) and body.get("serviceErrorCode") == 65601)

	def error_message(self, body, response) -> str:
		if isinstance(body, dict) and body.get("message"):
			return str(body["message"])
		return super().error_message(body, response)


	def get_account(self):
		if prepared := self.prepare_request():
			return prepared
		response = self.api("GET", f"{API_URL}/v2/userinfo")
		return self.build_response(response, lambda data: {
			"id": data["sub"],
			"name": data.get("name") or " ".join(filter(None, [data.get("given_name"), data.get("family_name")])),
			"username": "",
			"image": data.get("picture"),
		})


	def publish_post(self, text, media, params=None):
		if prepared := self.prepare_request():
			return prepared
		params = params or {}
		state = dict(params.get("resume") or {})
		try:
			content = self.upload_content(media, state)
		except ConnectionLost:
			return self.retry_lost_connection(state)
		if not content.is_ok():
			return content

		payload = {
			"author": self.author_urn(),
			"commentary": escape_commentary(text),
			"visibility": "CONNECTIONS" if params.get("visibility") == "CONNECTIONS" and self.key == "linkedin" else "PUBLIC",
			"distribution": {"feedDistribution": "MAIN_FEED", "targetEntities": [], "thirdPartyDistributionChannels": []},
			"lifecycleState": "PUBLISHED",
			"isReshareDisabledByAuthor": False,
		}
		if content.get("content"):
			payload["content"] = content.get("content")

		response = self.rest("POST", "posts", json=payload)
		result = self.build_response(response, lambda body: {"id": response.headers.get("x-restli-id")
			or response.headers.get("x-linkedin-id") or (body or {}).get("id")})
		if result.is_ok() and not result.id:
			return self.response(ERROR, ["LinkedIn did not return the post."])
		return result.with_resume_state(content.resume_state) if result.has_exceeded_rate_limit() else result

	def upload_content(self, media: list, state: dict):
		if not media:
			return self.response(OK, {})
		if media[0].is_video():
			return self.upload_video(media[0], state)

		images = dict(state.get("images") or {})
		for position, item in enumerate(media):
			if str(position) in images:
				continue
			uploaded = self.upload_image(item)
			if not uploaded.is_ok():
				state = {**state, "images": images}
				return uploaded.with_resume_state(state) if uploaded.has_exceeded_rate_limit() else uploaded
			images[str(position)] = uploaded.get("image")
		urns = [images[str(p)] for p in range(len(media))]
		response = self.response(OK, {"content": {"media": {"id": urns[0]}} if len(urns) == 1
			else {"multiImage": {"images": [{"id": urn} for urn in urns]}}})
		return response.with_resume_state({**state, "images": images})

	def upload_image(self, item):
		init = self.build_response(self.rest("POST", "images?action=initializeUpload", json={
			"initializeUploadRequest": {"owner": self.author_urn()},
		}))
		if not init.is_ok():
			return init
		data = item.read_bytes()
		if data is None:
			return self.response(ERROR, [f"File {item.name} could not be read."])
		upload = self.api("PUT", init.get("value.uploadUrl"), data=data,
			headers={"Content-Type": "application/octet-stream"}, timeout=120)
		if upload.status_code >= 300:
			return self.build_response(upload) if upload.status_code in (401, 429) \
				else self.response(ERROR, [f"File {item.name}: LinkedIn refused the upload (HTTP {upload.status_code})."])
		return self.response(OK, {"image": init.get("value.image")})

	def upload_video(self, video, state: dict):
		if not state.get("video"):
			init = self.build_response(self.rest("POST", "videos?action=initializeUpload", json={
				"initializeUploadRequest": {
					"owner": self.author_urn(),
					"fileSizeBytes": video.size,
					"uploadCaptions": False,
					"uploadThumbnail": False,
				},
			}))
			if not init.is_ok():
				return init
			state = {
				**state,
				"video": init.get("value.video"),
				"upload_token": init.get("value.uploadToken") or "",
				"instructions": init.get("value.uploadInstructions") or [],
				"etags": {},
			}

		if not state.get("finalized"):
			etags = dict(state.get("etags") or {})
			started = time.monotonic()
			with video.open() as f:
				for position, part in enumerate(state["instructions"]):
					if str(position) in etags:
						continue
					if self.upload_budget_exhausted(started):
						return self.pending_response({**state, "etags": etags})
					f.seek(int(part["firstByte"]))
					chunk = f.read(int(part["lastByte"]) - int(part["firstByte"]) + 1)
					upload = http("PUT", part["uploadUrl"], data=chunk,
						headers={"Content-Type": "application/octet-stream"}, timeout=120)
					if upload.status_code >= 300:
						return self.response(ERROR, [f"File {video.name}: LinkedIn refused the upload (HTTP {upload.status_code})."])
					etags[str(position)] = upload.headers.get("etag")
			state = {**state, "etags": etags}
			finalized = self.build_response(self.rest("POST", "videos?action=finalizeUpload", json={
				"finalizeUploadRequest": {
					"video": state["video"],
					"uploadToken": state["upload_token"],
					"uploadedPartIds": [etags[str(p)] for p in range(len(state["instructions"]))],
				},
			}))
			if not finalized.is_ok():
				return finalized.with_resume_state(state) if finalized.has_exceeded_rate_limit() else finalized
			state = {**state, "finalized": True, "instructions": [], "polls": 0}

		status = self.build_response(self.rest("GET", f"videos/{quote(state['video'], safe='')}"))
		if not status.is_ok():
			return status.with_resume_state(state) if status.has_exceeded_rate_limit() else status
		if status.get("status") == "PROCESSING_FAILED":
			return self.response(ERROR, [status.get("processingFailureReason") or "LinkedIn could not process the video."])
		if status.get("status") != "AVAILABLE":
			return self.poll_again(state, MAX_POLLS) or self.response(ERROR, ["LinkedIn took too long to process the video."])
		return self.response(OK, {"content": {"media": {"id": state["video"]}}}).with_resume_state(state)

	def delete_post(self, provider_post_id):
		if prepared := self.prepare_request():
			return prepared
		response = self.rest("DELETE", f"posts/{quote(str(provider_post_id), safe='')}")
		return self.response(OK, []) if response.status_code in (204, 404) else self.build_response(response)

	def revoke_token(self):
		token = self.get_access_token().get("access_token")
		if token:
			http("POST", "https://www.linkedin.com/oauth/v2/revoke", data={
				"client_id": self.client_id, "client_secret": self.client_secret, "token": token,
			})


class LinkedinPageProvider(LinkedinProvider):

	key = "linkedin_page"
	display_name = "LinkedIn Page"
	service_name = "linkedin_page"
	fallback_service_name = "linkedin"
	only_user_account = False
	scopes = ("r_organization_admin", "w_organization_social", "rw_organization_admin")

	@classmethod
	def _service(cls) -> str:
		from frappe_social_media.core.services import ServiceManager

		if ServiceManager.is_configured(cls.service_name):
			return cls.service_name
		if ServiceManager.is_configured(cls.fallback_service_name):
			return cls.fallback_service_name
		return cls.service_name

	@classmethod
	def credentials(cls) -> dict:
		from frappe_social_media.core.services import ServiceManager

		return dict(ServiceManager.configuration(cls._service()) or {})

	@classmethod
	def is_service_active(cls) -> bool:
		from frappe_social_media.core.services import ServiceManager

		return ServiceManager.is_active(cls._service())

	@classmethod
	def external_account_url(cls, account):
		username = account.get("username")
		return f"https://www.linkedin.com/company/{username or account.get('provider_id')}/"

	def author_urn(self) -> str:
		return f"urn:li:organization:{self.values.get('provider_id')}"

	def get_account(self):
		if prepared := self.prepare_request():
			return prepared
		response = self.rest("GET", f"organizations/{self.values.get('provider_id')}")
		result = self.build_response(response)
		return self.response(OK, self._organization(result.context)) if result.is_ok() else result

	def _organization(self, org: dict) -> dict:
		return {
			"id": str(org["id"]),
			"name": (org.get("localizedName") or org.get("name", {}).get("localized", {}).get("en_US") or str(org["id"])),
			"username": org.get("vanityName") or "",
			"image": self._logo(org),
		}

	def _logo(self, org: dict) -> str | None:
		urn = ((org.get("logoV2") or {}).get("original")) or ((org.get("logoV2") or {}).get("cropped"))
		if not urn:
			return None
		try:
			image = self.build_response(self.rest("GET", f"images/{quote(urn, safe='')}"))
		except ConnectionLost:
			return None
		return image.get("downloadUrl") if image.is_ok() else None

	def get_entities(self, with_access_token: bool = False):
		acls = self.build_response(self.rest("GET", "organizationAcls", params={
			"q": "roleAssignee", "role": "ADMINISTRATOR", "state": "APPROVED", "count": 100,
		}))
		if not acls.is_ok():
			return acls
		entities = []
		for element in acls.get("elements") or []:
			urn = element.get("organization") or element.get("organizationTarget") or ""
			org_id = urn.rsplit(":", 1)[-1]
			if not org_id:
				continue
			org = self.build_response(self.rest("GET", f"organizations/{org_id}"))
			if not org.is_ok():
				continue
			entity = self._organization(org.context)
			if with_access_token:
				entity["access_token"] = {}
			entities.append(entity)
		return self.response(OK, entities)

	def get_account_metrics(self):
		if prepared := self.prepare_request():
			return prepared
		urn = quote(self.author_urn(), safe="")
		response = self.rest("GET", f"networkSizes/{urn}", params={"edgeType": "COMPANY_FOLLOWED_BY_MEMBER"})
		return self.build_response(response, lambda body: {"followers_count": int(body.get("firstDegreeSize") or 0)})

