# Copyright (c) 2026, Abraham Kalungi
# License: AGPL-3.0. See license.txt

import hashlib
import time

from frappe_social_media.core.providers.base import (
	DEFAULT_RETRY_AFTER,
	ERROR,
	EXCEEDED_RATE_LIMIT,
	OK,
	UNAUTHORIZED,
	ConnectionLost,
	SocialProvider,
	build_url,
	http,
	json_or_none,
)
from frappe_social_media.core.providers.oauth import OAuthCodeChallenge, base64url
from frappe_social_media.inertia import ValidationError

PAGE_EXPIRED = "The page expired. Please try again."


def token_to_array(token: dict, **extra) -> dict:
	expires = token.get("expires_in")
	refresh_expires = token.get("refresh_expires_in") or token.get("refresh_token_expires_in")
	now = int(time.time())
	values = {
		"access_token": token.get("access_token"),
		"refresh_token": token.get("refresh_token"),
		"expires_in": now + int(expires) if expires else None,
		"refresh_expires_in": now + int(refresh_expires) if refresh_expires else None,
		"scope": token.get("scope"),
		**extra,
	}
	return {k: v for k, v in values.items() if v is not None}


def retry_after_header(response, default: int = DEFAULT_RETRY_AFTER) -> int:
	value = (response.headers or {}).get("retry-after")
	try:
		return max(1, int(value))
	except (TypeError, ValueError):
		return default


class OAuth2Provider(OAuthCodeChallenge, SocialProvider):
	authorize_url = ""
	token_url = ""
	scopes: tuple[str, ...] = ()
	scope_separator = " "
	use_pkce = False
	client_id_param = "client_id"
	callback_response_keys = ("code", "state")

	@classmethod
	def credentials(cls) -> dict:
		from frappe_social_media.core.services import ServiceManager

		return dict(ServiceManager.configuration(cls.service_name) or {})


	def auth_params(self) -> dict:
		return {}

	def get_scopes(self) -> tuple[str, ...]:
		return self.scopes

	def get_auth_url(self) -> str:
		if not self.client_id:
			name = self.name()
			raise ValidationError({"service_auth": f"Could not start the {name} authorization. Check the {name} service credentials."})
		params = {
			self.client_id_param: self.client_id,
			"redirect_uri": self.redirect_url,
			"response_type": "code",
			"scope": self.scope_separator.join(self.get_scopes()),
			"state": self.make_oauth_state(),
			**self.auth_params(),
		}
		if self.use_pkce:
			verifier = self.get_code_verifier()
			params["code_challenge"] = base64url(hashlib.sha256(verifier.encode()).digest())
			params["code_challenge_method"] = "S256"
			self.set_code_verifier_session(verifier)
		return build_url(self.authorize_url, params)

	def token_request(self, fields: dict):
		return http("POST", self.token_url, data={
			self.client_id_param: self.client_id, "client_secret": self.client_secret, **fields,
		}, headers={"Accept": "application/json"}, timeout=60)

	def oauth_error(self, response) -> tuple[str | None, str]:
		body = json_or_none(response)
		body = body if isinstance(body, dict) else {}
		code = body.get("error")
		if isinstance(code, dict):
			return str(code.get("code") or code.get("status") or ""), code.get("message") or ""
		message = body.get("error_description") or body.get("message") or code
		return code, message or f"{self.name()} answered with HTTP {response.status_code}."

	def request_access_token(self, params: dict) -> dict:
		state_is_valid = self.oauth_state_is_valid(params)
		verifier = self.get_code_verifier_session()
		self.clear_code_verifier_session()
		if not state_is_valid or (self.use_pkce and not verifier):
			return {"error": PAGE_EXPIRED}
		fields = {"grant_type": "authorization_code", "code": params.get("code"), "redirect_uri": self.redirect_url}
		if self.use_pkce:
			fields["code_verifier"] = verifier
		try:
			response = self.token_request(fields)
		except ConnectionLost:
			return {"error": f"{self.name()} could not be reached. Try again."}
		body = json_or_none(response)
		if response.status_code >= 400 or not isinstance(body, dict) or not body.get("access_token"):
			return {"error": self.oauth_error(response)[1]}
		return token_to_array(body)

	def refresh_token(self, refresh_token: str | None = None):
		try:
			response = self.token_request({
				"grant_type": "refresh_token",
				"refresh_token": refresh_token or self.refresh_credential(),
			})
		except ConnectionLost as e:
			return self.response(ERROR, [str(e)])
		body = json_or_none(response)
		if response.status_code >= 400 or not isinstance(body, dict) or not body.get("access_token"):
			code, message = self.oauth_error(response)
			if code in ("invalid_grant", "invalid_token", "unauthorized_client") or response.status_code == 401:
				return self.response(UNAUTHORIZED, ["access_token_expired"])
			return self.response(ERROR, [message])
		return self.response(OK, token_to_array(body))

	def prepare_request(self):
		return self.refresh_token_if_needed()


	def bearer(self) -> str:
		return self.get_access_token().get("access_token") or ""

	def api(self, method: str, url: str, **kwargs):
		headers = {"Authorization": f"Bearer {self.bearer()}", **kwargs.pop("headers", {})}
		kwargs.setdefault("timeout", 60)
		return http(method, url, headers=headers, **kwargs)

	def error_message(self, body, response) -> str:
		if isinstance(body, dict):
			error = body.get("error")
			if isinstance(error, dict):
				return error.get("message") or str(error.get("code") or "")
			if body.get("message"):
				return str(body["message"])
			if error:
				return str(body.get("error_description") or error)
		return f"{self.name()} answered with HTTP {response.status_code}."

	def is_unauthorized(self, response, body) -> bool:
		return response.status_code == 401

	def is_rate_limited(self, response, body) -> bool:
		return response.status_code == 429

	def rate_limit_retry_after(self, response, body) -> int:
		return retry_after_header(response)

	def build_response(self, response, ok_result=None):
		body = json_or_none(response)
		if self.is_unauthorized(response, body):
			return self.response(UNAUTHORIZED, ["access_token_expired"])
		if self.is_rate_limited(response, body):
			retry_after = self.rate_limit_retry_after(response, body)
			return self.response(EXCEEDED_RATE_LIMIT, self.rate_limit_exceed_context(retry_after), retry_after=retry_after)
		if 200 <= response.status_code < 300 and not self.has_body_error(body):
			return self.response(OK, ok_result(body if body is not None else {}) if ok_result else (body or {}))
		return self.response(ERROR, [self.error_message(body, response)])

	def has_body_error(self, body) -> bool:
		return False
