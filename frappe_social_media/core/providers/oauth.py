# Copyright (c) 2026, Abraham Kalungi
# License: AGPL-3.0. See license.txt

import base64
import hmac

from frappe_social_media.core.providers import session
from frappe_social_media.core.providers.base import random_string


def base64url(data: bytes) -> str:
	return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


class OAuthCodeChallenge:

	CODE_VERIFIER = "code_verifier"
	OAUTH_STATE = "oauth_state"

	@staticmethod
	def get_code_verifier() -> str:
		return random_string(96)

	def set_code_verifier_session(self, code_verifier: str):
		session.put(self.CODE_VERIFIER, code_verifier)

	def get_code_verifier_session(self) -> str | None:
		return session.get(self.CODE_VERIFIER)

	def clear_code_verifier_session(self):
		session.forget(self.CODE_VERIFIER, self.OAUTH_STATE)

	def make_oauth_state(self) -> str:
		state = random_string(40)
		session.put(self.OAUTH_STATE, state)
		return state

	def oauth_state_is_valid(self, params: dict | None = None) -> bool:
		expected = session.get(self.OAUTH_STATE)
		given = (params or {}).get("state")
		if given is None and self.request is not None:
			given = self.request.input("state")
		return isinstance(expected, str) and hmac.compare_digest(expected, str(given or ""))
