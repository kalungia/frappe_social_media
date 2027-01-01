# Copyright (c) 2026, Abraham Kalungi
# License: AGPL-3.0. See license.txt

import hashlib
import io
import re
import time
from datetime import UTC, datetime
from urllib.parse import urlsplit, urlunsplit

import frappe
import requests

from frappe_social_media.core.providers import session
from frappe_social_media.core.providers.base import (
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
	perform_task_with_delay,
	prune_state,
	random_string,
)
from frappe_social_media.core.providers.bluesky_crypt import DPoP, JsonWebToken, PrivateKey
from frappe_social_media.core.providers.bluesky_helpers import parse_facets_and_shorten_text
from frappe_social_media.core.providers.oauth import OAuthCodeChallenge, base64url
from frappe_social_media.inertia import ValidationError

DEFAULT_SERVER = "https://bsky.social"
SCOPES = ["atproto", "transition:generic"]
CLIENT_ASSERTION_TYPE = "urn:ietf:params:oauth:client-assertion-type:jwt-bearer"
DPOP_KEY_SESSION = "bluesky_dpop_key"
PLC_DIRECTORY = "https://plc.directory"
DID_RE = re.compile(r"^did:[a-z]+:[a-zA-Z0-9._:%-]*[a-zA-Z0-9._-]$")

MAX_BLOB_SIZE = 976560
VIDEO_SERVICE_URL = "https://video.bsky.app/xrpc/"
VIDEO_SERVICE_DID = "did:web:video.bsky.app"


def is_did(did: str | None) -> bool:
	return bool(DID_RE.match(did or ""))


def resolve_did(did: str) -> dict | None:
	if not is_did(did):
		raise ValueError(f"The did '{did}' is not a valid DID.")
	cache_key = f"social_media.bsky:resolve-did:{did}"
	cached = frappe.cache.get_value(cache_key)
	if cached:
		return cached
	if did.startswith("did:plc:"):
		url = f"{PLC_DIRECTORY}/{did}"
	elif did.startswith("did:web:"):
		url = f"https://{did.removeprefix('did:web:')}/.well-known/did.json"
	else:
		raise ValueError("Unsupported DID type")
	response = http("GET", url, timeout=10, allow_redirects=False)
	document = json_or_none(response) if response.ok else None
	if document:
		frappe.cache.set_value(cache_key, document, expires_in_sec=24 * 60 * 60)
	return document


def pds_service_endpoint(document: dict | None, default: str = "") -> str:
	for service in (document or {}).get("service") or []:
		if service.get("id") == "#atproto_pds":
			return service.get("serviceEndpoint") or default
	return default


def _strip_query(url: str) -> str:
	parts = urlsplit(url)
	return urlunsplit((parts.scheme, parts.netloc, parts.path, "", ""))


class BlueskyProvider(OAuthCodeChallenge, SocialProvider):
	key = "bluesky"
	display_name = "Bluesky"
	service_name = "bluesky"
	callback_response_keys = ["code"]
	token_request_timeout = 60
	refresh_lock_seconds = 180

	def __init__(self, *args, **kwargs):
		super().__init__(*args, **kwargs)
		self.oauth_session: dict = {}
		self.auth_server_metadata: dict | None = None
		self.pending_dpop_key: str | None = None

	@classmethod
	def web_domain(cls, account) -> str:
		server = ((account.get("data") or {}).get("server") or DEFAULT_SERVER).rstrip("/")
		return "https://bsky.app" if server == DEFAULT_SERVER else server

	@classmethod
	def external_post_url(cls, account, provider_post_id):
		rkey = (provider_post_id or "").rsplit("/", 1)[-1]
		return f"{cls.web_domain(account)}/profile/{account.get('username')}/post/{rkey}" if rkey else ""

	@classmethod
	def external_account_url(cls, account):
		return f"{cls.web_domain(account)}/profile/{account.get('username')}"


	def get_server(self) -> str:
		return (self.values.get("data") or {}).get("server") or DEFAULT_SERVER

	def get_did(self) -> str | None:
		return self.values.get("provider_id")

	def get_token(self) -> str:
		return str((self.get_access_token() or {}).get("access_token") or "")

	def get_dpop_key(self) -> str:
		return self.pending_dpop_key or str((self.get_access_token() or {}).get("dpop_key") or "")

	def get_pds_url(self) -> str:
		did = self.get_did()
		if not is_did(did):
			return DEFAULT_SERVER
		return pds_service_endpoint(resolve_did(did), DEFAULT_SERVER).rstrip("/")

	def keep_nonce(self, response, key: str):
		if nonce := response.headers.get("DPoP-Nonce"):
			self.oauth_session[key] = nonce
		return response

	@staticmethod
	def is_dpop_nonce_challenge(response) -> bool:
		if response is None or response.ok:
			return False
		body = json_or_none(response)
		if isinstance(body, dict) and body.get("error") == "use_dpop_nonce":
			return True
		return "use_dpop_nonce" in (response.headers.get("WWW-Authenticate") or "")


	def get_auth_url(self) -> str:
		try:
			self.pending_dpop_key = DPoP.generate()
			session.put(DPOP_KEY_SESSION, self.pending_dpop_key)
			code_verifier = self.get_code_verifier()
			self.set_code_verifier_session(code_verifier)
			response = self.send_par_request({
				"response_type": "code",
				"code_challenge": base64url(hashlib.sha256(code_verifier.encode()).digest()),
				"code_challenge_method": "S256",
				"client_id": self.client_id,
				"state": self.make_oauth_state(),
				"redirect_uri": self.redirect_url,
				"scope": " ".join(SCOPES),
				"client_assertion_type": CLIENT_ASSERTION_TYPE,
				"client_assertion": self.get_client_assertion(),
			})
			request_uri = (json_or_none(response) or {}).get("request_uri")
			if not request_uri:
				raise RuntimeError("The server returned no request URI.")
			return build_url(self.auth_server_meta("authorization_endpoint"), {
				"client_id": self.client_id,
				"request_uri": request_uri,
			})
		except Exception:
			frappe.log_error(title="Bluesky: could not start the authorization")
			raise ValidationError({
				"service_auth": "Could not start the Bluesky authorization. Check the server address, the Bluesky "
				"service and that this site is reachable from the internet.",
			}) from None

	def request_access_token(self, params: dict) -> dict:
		code_verifier = self.get_code_verifier_session()
		state_is_valid = self.oauth_state_is_valid(params)
		dpop_key = session.get(DPOP_KEY_SESSION)
		self.clear_code_verifier_session()
		session.forget(DPOP_KEY_SESSION)

		if not code_verifier or not state_is_valid or not dpop_key or not params.get("code"):
			return {"error": "The page expired. Please try again."}

		self.pending_dpop_key = dpop_key
		try:
			response = self.send_token_request({
				"client_id": self.client_id,
				"redirect_uri": self.redirect_url,
				"grant_type": "authorization_code",
				"code": params["code"],
				"client_assertion_type": CLIENT_ASSERTION_TYPE,
				"client_assertion": self.get_client_assertion(),
				"code_verifier": code_verifier,
			})
		except Exception as e:
			return {"error": str(e)}

		if not response.get("access_token"):
			return {"error": response.get("error_description") or "Bluesky did not accept the authorization. Please try again."}

		self.values["provider_id"] = response.get("sub") or ""
		return {
			"access_token": response["access_token"],
			"expires_in": int(time.time()) + int(response.get("expires_in") or 0),
			"refresh_token": response.get("refresh_token"),
			"dpop_key": dpop_key,
		}

	def refresh_token(self, refresh_token: str | None = None):
		self.pending_dpop_key = None
		try:
			response = self.send_token_request({
				"grant_type": "refresh_token",
				"refresh_token": refresh_token or (self.get_access_token() or {}).get("refresh_token"),
				"client_id": self.client_id,
				"client_assertion_type": CLIENT_ASSERTION_TYPE,
				"client_assertion": self.get_client_assertion(),
			})
		except Exception as e:
			return self.response(ERROR, [str(e)])

		if response.get("error") == "invalid_grant":
			return self.response(UNAUTHORIZED, ["access_token_expired"])
		if not response.get("access_token"):
			return self.response(ERROR, [
				response.get("error_description") or response.get("error") or "Bluesky did not refresh the token.",
			])
		return self.response(OK, {
			"access_token": response["access_token"],
			"expires_in": int(time.time()) + int(response.get("expires_in") or 0),
			"refresh_token": response.get("refresh_token"),
		})

	def _auth_post(self, url: str, fields: dict, timeout: int = 30):
		proof = DPoP.auth_proof(PrivateKey.load(self.get_dpop_key()), _strip_query(url),
			self.oauth_session.get(DPoP.AUTH_NONCE, ""))
		response = http("POST", url, data=fields, headers={"DPoP": proof}, timeout=timeout)
		return self.keep_nonce(response, DPoP.AUTH_NONCE)

	def send_par_request(self, fields: dict):
		par_url = self.auth_server_meta("pushed_authorization_request_endpoint")
		if not par_url:
			raise RuntimeError("The server does not support pushed authorization requests.")
		response = None
		for _ in range(2):
			try:
				response = self._auth_post(par_url, fields)
			except ConnectionLost:
				response = None
				continue
			if response.ok:
				return response
		if response is None:
			raise RuntimeError("The connection to the server was lost.")
		response.raise_for_status()
		return response

	def send_token_request(self, fields: dict) -> dict:
		url = self.auth_server_meta("token_endpoint")
		response = None
		for _ in range(2):
			response = self._auth_post(url, fields, timeout=self.token_request_timeout)
			if not self.is_dpop_nonce_challenge(response):
				break
		if response.status_code >= 500:
			response.raise_for_status()
		body = json_or_none(response)
		return body if isinstance(body, dict) else {}

	def get_client_assertion(self) -> str:
		return JsonWebToken.encode({"kid": PrivateKey.KID}, {
			"iss": self.client_id,
			"sub": self.client_id,
			"aud": self.get_server(),
			"jti": random_string(40),
			"iat": int(time.time()),
		}, PrivateKey.load())

	def auth_server_meta(self, key: str) -> str:
		if self.auth_server_metadata is None:
			response = http("GET", f"{self.get_server().rstrip('/')}/.well-known/oauth-authorization-server", timeout=30)
			self.auth_server_metadata = json_or_none(response) or {}
		return str(self.auth_server_metadata.get(key) or "")


	def xrpc(self, method: str, nsid: str, *, params=None, json=None, data=None, content_type=None, timeout=30):
		url = f"{self.get_pds_url()}/xrpc/{nsid}"
		failed = 0
		response = None
		for attempt in range(3):
			token = self.get_token()
			headers = {
				"Authorization": f"DPoP {token}",
				"DPoP": DPoP.api_proof(PrivateKey.load(self.get_dpop_key()), DEFAULT_SERVER, url, token,
					self.oauth_session.get(DPoP.API_NONCE, ""), method),
			}
			if content_type:
				headers["Content-Type"] = content_type
			try:
				response = http(method, url, params=params, json=json, data=data, headers=headers, timeout=timeout)
			except ConnectionLost:
				failed += 1
				if attempt < 2 and failed == 1:
					continue
				raise
			self.keep_nonce(response, DPoP.API_NONCE)
			if response.ok:
				return response
			failed += 1
			if attempt < 2 and (failed == 1 or self.is_dpop_nonce_challenge(response)):
				continue
			return response
		return response

	@staticmethod
	def get_rate_limit_usage(headers) -> dict:
		reset = int(headers.get("ratelimit-reset") or 0)
		return {
			"limit": int(headers.get("ratelimit-limit") or 0),
			"remaining": int(headers.get("ratelimit-remaining") or 0),
			"retry_after": max(0, reset - int(time.time())) if reset else 0,
		}

	def build_response(self, response, ok_result=None):
		usage = self.get_rate_limit_usage(response.headers)
		about = usage["limit"] > 0 and usage["remaining"] < 5
		retry_after = 5 * 60 if about else usage["retry_after"]
		body = json_or_none(response)

		if response.status_code == 429:
			wait = usage["retry_after"] or 5 * 60
			return self.response(EXCEEDED_RATE_LIMIT, self.rate_limit_exceed_context(wait), about, wait)
		if response.status_code == 401 and not self.is_dpop_nonce_challenge(response):
			return self.response(UNAUTHORIZED, ["access_token_expired"], about, retry_after)
		if response.status_code >= 500:
			return self.response(ERROR, {"server_error": response.status_code, "body": (response.text or "")[:500]},
				about, retry_after)
		if response.status_code >= 400 or (isinstance(body, dict) and body.get("error")):
			return self.response(ERROR, body if body is not None else [response.text], about, retry_after)
		data = body if isinstance(body, dict | list) else []
		return self.response(OK, ok_result(data) if ok_result else data, about, retry_after)


	def get_account(self):
		if refreshed := self.refresh_token_if_needed():
			return refreshed
		response = self.xrpc("GET", "app.bsky.actor.getProfile", params={"actor": self.get_did()})
		return self.build_response(response, lambda data: {
			"id": data["did"],
			"name": data.get("displayName") or data["handle"],
			"username": data["handle"],
			"image": data.get("avatar") or "",
			"data": {"server": self.get_server()},
		})

	def publish_post(self, text, media, params=None):
		if refreshed := self.refresh_token_if_needed():
			return refreshed

		parsed = parse_facets_and_shorten_text(text, self.get_server())
		record = {
			"$type": "app.bsky.feed.post",
			"text": parsed["text"],
			"facets": parsed["facets"],
			"createdAt": datetime.now(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z"),
		}

		video = next((m for m in media if m.is_video()), None)
		if video:
			upload = self.upload_video(video)
			if upload.has_error():
				return upload
			record["embed"] = {"$type": "app.bsky.embed.video", "video": upload.get("blob")}
		elif media:
			images = []
			for item in [m for m in media if m.is_image()][:4]:
				upload = self.upload_blob(item)
				if upload.has_error():
					return upload
				images.append({"image": upload.get("blob"), "alt": ""})
			if images:
				record["embed"] = {"$type": "app.bsky.embed.images", "images": images}

		response = self.xrpc("POST", "com.atproto.repo.createRecord", json={
			"repo": self.get_did(),
			"collection": "app.bsky.feed.post",
			"record": record,
		})
		return self.build_response(response, lambda data: {"id": data["uri"]})

	def delete_post(self, provider_post_id):
		if refreshed := self.refresh_token_if_needed():
			return refreshed
		response = self.xrpc("POST", "com.atproto.repo.deleteRecord", json={
			"repo": self.get_did(),
			"collection": "app.bsky.feed.post",
			"rkey": str(provider_post_id).rsplit("/", 1)[-1],
		})
		return self.build_response(response)

	def get_account_metrics(self):
		if refreshed := self.refresh_token_if_needed():
			return refreshed
		response = self.xrpc("GET", "app.bsky.actor.getProfile", params={"actor": self.get_did()})
		return self.build_response(response, lambda data: {"followers": int(data.get("followersCount") or 0)})

	def get_author_feed(self, cursor: str = ""):
		if refreshed := self.refresh_token_if_needed():
			return refreshed
		params = {"actor": self.get_did(), "filter": "posts_no_replies", "limit": 100}
		if cursor:
			params["cursor"] = cursor
		return self.build_response(self.xrpc("GET", "app.bsky.feed.getAuthorFeed", params=params))

	def upload_blob(self, item):
		try:
			contents = item.read_bytes()
		except Exception:
			contents = None
		if contents is None:
			return self.response(ERROR, [f"File {item.name}: it could not be read."])
		mime_type = item.mime_type
		if len(contents) > MAX_BLOB_SIZE:
			contents = compress_image(contents)
			mime_type = "image/jpeg"
		response = self.xrpc("POST", "com.atproto.repo.uploadBlob", data=contents, content_type=mime_type, timeout=120)
		return self.build_response(response, lambda data: {"blob": data.get("blob")})

	def upload_video(self, video):
		limits = self.check_video_upload_limits()
		if limits.has_error():
			return limits

		token = self.service_auth_token(f"did:web:{urlsplit(self.get_pds_url()).hostname}", "com.atproto.repo.uploadBlob")
		if token.has_error():
			return token

		try:
			contents = video.read_bytes()
		except Exception:
			contents = None
		if contents is None:
			return self.response(ERROR, [f"File {video.name}: it could not be read."])

		response = http("POST", f"{VIDEO_SERVICE_URL}app.bsky.video.uploadVideo", params={
			"did": self.get_did(), "name": video.filename,
		}, data=contents, headers={
			"Authorization": f"Bearer {token.get('token')}", "Content-Type": video.mime_type,
		}, timeout=60 * 10)

		body = json_or_none(response) or {}
		if response.status_code == 409 and isinstance(body, dict) and body.get("jobId"):
			return self.await_video_job(body["jobId"])

		upload = self.build_response(response)
		if upload.has_error():
			return upload
		return self.await_video_job(upload.get("jobId") or upload.get("jobStatus.jobId") or "")

	def check_video_upload_limits(self):
		token = self.service_auth_token(VIDEO_SERVICE_DID, "app.bsky.video.getUploadLimits")
		if token.has_error():
			return token
		limits = self.build_response(http("GET", f"{VIDEO_SERVICE_URL}app.bsky.video.getUploadLimits",
			headers={"Authorization": f"Bearer {token.get('token')}"}))
		if limits.is_ok() and not limits.get("canUpload"):
			return self.response(ERROR, [limits.get("message") or "Bluesky does not allow this account to upload a video right now."])
		return limits

	def await_video_job(self, job_id: str):
		def check():
			try:
				response = requests.get(f"{VIDEO_SERVICE_URL}app.bsky.video.getJobStatus", params={"jobId": job_id}, timeout=30)
			except (requests.ConnectionError, requests.Timeout):
				return None
			status = self.build_response(response)
			if status.has_error():
				return status
			job = (json_or_none(response) or {}).get("jobStatus") or {}
			if job.get("state") == "JOB_STATE_FAILED":
				return self.response(ERROR, [job.get("message") or job.get("error") or "Bluesky could not process the video."])
			if job.get("blob"):
				return self.response(OK, {"blob": job["blob"]})
			return None

		result = perform_task_with_delay(check, 5, 30, 20)
		return result or self.response(ERROR, ["Bluesky is still processing the video. Try again later."])

	def service_auth_token(self, audience: str, method: str):
		return self.build_response(self.xrpc("GET", "com.atproto.server.getServiceAuth", params={
			"aud": audience, "lxm": method, "exp": int(time.time()) + 30 * 60,
		}))


	replies_unavailable = None
	reply_pages = 2

	def get_replies(self, since, state):
		if refreshed := self.refresh_token_if_needed():
			return refreshed
		posts, cursor = [], ""
		for _ in range(self.reply_pages):
			page = self.get_author_feed(cursor)
			if not page.is_ok():
				if not posts:
					return page
				break
			feed = page.get("feed") or []
			for item in feed:
				post = item.get("post") or {}
				created = parse_time((post.get("record") or {}).get("createdAt"))
				if not item.get("reason") and created and created >= since:
					posts.append(post)
			cursor = page.get("cursor")
			oldest = parse_time(((feed[-1].get("post") or {}).get("record") or {}).get("createdAt")) if feed else None
			if not cursor or not oldest or oldest < since:
				break

		me, now = self.get_did(), time.time()
		result = {"posts": [], "comments": [], "state": state}
		for post in posts:
			record = post.get("record") or {}
			result["posts"].append({"id": post["uri"], "text": record.get("text") or "",
				"url": self.external_post_url({"data": {"server": self.get_server()},
					"username": (post.get("author") or {}).get("handle")}, post["uri"]),
				"created_at": record.get("createdAt")})
			if not due_for_recheck(state, post["uri"], record.get("createdAt"), now, int(post.get("replyCount") or 0)):
				continue
			thread = self.build_response(self.xrpc("GET", "app.bsky.feed.getPostThread",
				params={"uri": post["uri"], "depth": 6, "parentHeight": 0}))
			if not thread.is_ok():
				state["counts"].pop(post["uri"], None)
				if result["comments"] or thread.has_exceeded_rate_limit():
					break
				return thread
			root = {"uri": post["uri"], "cid": post.get("cid")}
			self._collect_replies(thread.get("thread") or {}, post["uri"], root, me, result["comments"], ours=True)
			if thread.rate_limit_about_to_be_exceeded:
				break
		prune_state(state, {p["id"] for p in result["posts"]})
		return self.response(OK, result)

	def _collect_replies(self, node: dict, post_uri: str, root: dict, me: str, out: list, ours: bool):
		for child in node.get("replies") or []:
			post = child.get("post") or {}
			if not post.get("uri"):
				continue
			author = post.get("author") or {}
			mine = author.get("did") == me
			if ours and not mine:
				answer = next((c.get("post") for c in child.get("replies") or []
					if ((c.get("post") or {}).get("author") or {}).get("did") == me), None)
				record = post.get("record") or {}
				parent = ((record.get("reply") or {}).get("parent") or {}).get("uri")
				out.append({
					"id": post["uri"],
					"post_id": post_uri,
					"parent_id": parent if parent and parent != post_uri else None,
					"author_id": author.get("did"),
					"author_name": author.get("displayName") or author.get("handle") or "",
					"author_handle": author.get("handle") or "",
					"author_avatar": author.get("avatar"),
					"text": record.get("text") or "",
					"created_at": record.get("createdAt"),
					"answered": bool(answer),
					"answer": {"id": answer["uri"], "text": (answer.get("record") or {}).get("text") or "",
						"created_at": parse_time((answer.get("record") or {}).get("createdAt"))} if answer else None,
					"data": {"cid": post.get("cid"), "root": root},
				})
			self._collect_replies(child, post_uri, root, me, out, ours=mine)

	def post_reply(self, comment, text):
		if refreshed := self.refresh_token_if_needed():
			return refreshed
		data = comment.get("data") or {}
		if not data.get("cid") or not (data.get("root") or {}).get("cid"):
			return self.response(ERROR, ["This reply is missing its thread details. Use Update and try again."])
		parsed = parse_facets_and_shorten_text(text, self.get_server())
		record = {
			"$type": "app.bsky.feed.post",
			"text": parsed["text"],
			"facets": parsed["facets"],
			"createdAt": datetime.now(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z"),
			"reply": {"root": data["root"], "parent": {"uri": comment["comment_id"], "cid": data["cid"]}},
		}
		response = self.xrpc("POST", "com.atproto.repo.createRecord", json={
			"repo": self.get_did(), "collection": "app.bsky.feed.post", "record": record,
		})
		return self.build_response(response, lambda body: {"id": body["uri"]})


def compress_image(contents: bytes) -> bytes:
	from PIL import Image

	def encode(image, quality: int) -> bytes:
		out = io.BytesIO()
		image.convert("RGB").save(out, "JPEG", quality=quality)
		return out.getvalue()

	image = Image.open(io.BytesIO(contents))
	for quality in (85, 75, 65, 50, 40):
		compressed = encode(image, quality)
		if len(compressed) <= MAX_BLOB_SIZE:
			return compressed

	width = image.width
	for scale in (0.75, 0.5, 0.4):
		scaled = image.copy()
		scaled.thumbnail((int(width * scale), image.height))
		compressed = encode(scaled, 70)
		if len(compressed) <= MAX_BLOB_SIZE:
			return compressed

	scaled = image.copy()
	scaled.thumbnail((800, image.height))
	return encode(scaled, 60)
