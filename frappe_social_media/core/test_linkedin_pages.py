# Copyright (c) 2026, Abraham Kalungi
# License: AGPL-3.0. See license.txt

from contextlib import ExitStack
from unittest.mock import patch
from urllib.parse import parse_qs, urlparse

from frappe.tests import IntegrationTestCase

from frappe_social_media.core import service_setup
from frappe_social_media.core.providers.linkedin import LinkedinPageProvider, LinkedinProvider
from frappe_social_media.core.providers.manager import connect
from frappe_social_media.core.services import ServiceManager

PROFILE_KEYS = {"client_id": "profileapp123", "client_secret": "profile-secret-123"}
PAGE_KEYS = {"client_id": "pagesapp4567", "client_secret": "pages-secret-4567"}


class FakeResponse:
	def __init__(self, body, status=200):
		self.body, self.status_code, self.headers, self.ok = body, status, {}, status < 400
		self.text = str(body)

	def json(self):
		return self.body


class TestLinkedinPages(IntegrationTestCase):
	def services(self, **stored):

		def get(name, key=None):
			default = {"configuration": dict(ServiceManager.definition(name)["form"]), "active": False}
			value = {"configuration": {**default["configuration"], **stored[name]}, "active": True} if name in stored else default
			for part in (key.split(".") if key else ()):
				value = value.get(part)
			return value

		stack = ExitStack()
		stack.enter_context(patch.object(ServiceManager, "get", staticmethod(get)))
		self.addCleanup(stack.close)

	def auth_params(self, provider: str) -> dict:
		connection = connect(provider)
		with patch.object(type(connection), "make_oauth_state", return_value="state"):
			url = connection.get_auth_url()
		return {key: values[0] for key, values in parse_qs(urlparse(url).query).items()}

	def test_page_provider_uses_its_own_app(self):
		self.services(linkedin=PROFILE_KEYS, linkedin_page=PAGE_KEYS)

		self.assertEqual(LinkedinPageProvider.credentials()["client_id"], PAGE_KEYS["client_id"])
		self.assertTrue(LinkedinPageProvider.is_service_active())

		params = self.auth_params("linkedin_page")
		self.assertEqual(params["client_id"], PAGE_KEYS["client_id"])
		self.assertTrue(params["redirect_uri"].endswith("/callback/linkedin_page"))
		self.assertEqual(params["scope"].split(), ["r_organization_admin", "w_organization_social", "rw_organization_admin"])

		self.assertEqual(self.auth_params("linkedin")["client_id"], PROFILE_KEYS["client_id"])

	def test_token_exchange_sends_the_pages_app_keys(self):
		self.services(linkedin=PROFILE_KEYS, linkedin_page=PAGE_KEYS)
		connection = connect("linkedin_page")
		with patch("frappe_social_media.core.providers.oauth2.http",
				return_value=FakeResponse({"access_token": "t", "expires_in": 3600})) as http:
			connection.token_request({"grant_type": "authorization_code", "code": "c"})

		data = http.call_args.kwargs["data"]
		self.assertEqual(http.call_args.args[1], LinkedinProvider.token_url)
		self.assertEqual((data["client_id"], data["client_secret"]), (PAGE_KEYS["client_id"], PAGE_KEYS["client_secret"]))

	def test_falls_back_to_the_profiles_app(self):
		self.services(linkedin=PROFILE_KEYS)

		self.assertEqual(LinkedinPageProvider.credentials()["client_id"], PROFILE_KEYS["client_id"])
		self.assertTrue(LinkedinPageProvider.is_service_active())
		self.assertEqual(self.auth_params("linkedin_page")["client_id"], PROFILE_KEYS["client_id"])

	def test_nothing_set_up(self):
		self.services()

		self.assertFalse(LinkedinPageProvider.is_service_active())
		self.assertFalse(LinkedinPageProvider.credentials()["client_id"])

	def test_setup_lists_both_apps(self):
		self.services(linkedin=PROFILE_KEYS)
		apps = service_setup.info()["apps"]

		self.assertEqual(apps["linkedin"]["name"], "LinkedIn")
		self.assertEqual([uri["provider"] for uri in apps["linkedin"]["redirect_uris"]], ["linkedin"])
		self.assertTrue(apps["linkedin"]["ready"])
		self.assertEqual(apps["linkedin_page"]["name"], "LinkedIn Pages")
		self.assertEqual([uri["provider"] for uri in apps["linkedin_page"]["redirect_uris"]], ["linkedin_page"])
		self.assertFalse(apps["linkedin_page"]["ready"])
		self.assertEqual(apps["linkedin_page"]["client_id"], "")
		self.assertNotIn("openid", apps["linkedin_page"]["scopes"])
		self.assertEqual(service_setup.app_services("linkedin_page"), ["linkedin_page"])
		self.assertEqual(service_setup.check_keys("linkedin_page", PAGE_KEYS["client_id"], PAGE_KEYS["client_secret"])["status"],
			service_setup.UNVERIFIED)
