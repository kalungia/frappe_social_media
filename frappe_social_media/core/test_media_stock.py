# Copyright (c) 2026, Abraham Kalungi
# License: AGPL-3.0. See license.txt

from types import SimpleNamespace
from unittest.mock import patch

import requests
from frappe.tests import UnitTestCase

from frappe_social_media.core.controllers import media


def _response(status: int, data: dict):
	import json

	body = json.dumps(data).encode()
	return SimpleNamespace(
		status_code=status, ok=200 <= status < 300, content=body, text=body.decode(), json=lambda: data
	)


class TestMediaStock(UnitTestCase):
	def _stock(self, answer):
		request = SimpleNamespace(input=lambda key, default=None: {"page": 1, "keyword": "office"}.get(key, default))
		side = {"side_effect": answer} if isinstance(answer, Exception) else {"return_value": answer}
		with (
			patch.object(media, "unsplash_client_id", return_value="key"),
			patch.object(media.requests, "get", **side),
			patch.object(media.frappe, "log_error"),
		):
			return media.fetch_stock(request)

	def test_refused_key_explains_access_key(self):
		page = self._stock(_response(401, {"errors": ["OAuth error: The access token is invalid"]}))
		self.assertEqual(page.data["data"], [])
		self.assertIn("Access Key", page.data["error"])
		self.assertIsNone(page.data["links"]["next"])

	def test_unreachable_says_so(self):
		page = self._stock(requests.ConnectionError("down"))
		self.assertIn("Couldn't reach Unsplash", page.data["error"])

	def test_results_come_back(self):
		item = {
			"id": "a1",
			"user": {"name": "Ann", "links": {"html": "https://unsplash.com/@ann"}},
			"urls": {"regular": "https://images.unsplash.com/r", "thumb": "https://images.unsplash.com/t"},
			"links": {"download_location": "https://api.unsplash.com/photos/a1/download"},
		}
		page = self._stock(_response(200, {"results": [item]}))
		self.assertNotIn("error", page.data)
		self.assertEqual(len(page.data["data"]), 1)
		self.assertTrue(page.data["links"]["next"])

	def test_key_check_on_save(self):
		with patch.object(media.requests, "get", return_value=_response(401, {"errors": ["bad"]})):
			self.assertIn("Access Key", media.check_unsplash_key("secret"))
		with patch.object(media.requests, "get", return_value=_response(200, [])):
			self.assertIsNone(media.check_unsplash_key("access"))
		with patch.object(media.requests, "get", side_effect=requests.ConnectionError()), patch.object(media.frappe, "log_error"):
			self.assertIsNone(media.check_unsplash_key("access"))
