# Copyright (c) 2026, Abraham Kalungi
# License: AGPL-3.0. See license.txt

import json
from datetime import UTC, datetime, timedelta

import frappe
from frappe.tests import IntegrationTestCase

from frappe_social_media.core import models, overview, util


class TestOverview(IntegrationTestCase):
	def setUp(self):
		self.today = datetime.now(UTC).date()
		self.now = datetime.now(UTC).replace(tzinfo=None, microsecond=0)
		self.x = self._account("twitter", "OV X")
		self.fb = self._account("facebook_page", "OV FB")
		self.masto = self._account("mastodon", "OV Masto")
		self.sky = self._account("bluesky", "OV Sky")
		self.mine = [self.x, self.fb, self.masto, self.sky]

	def tearDown(self):
		frappe.db.rollback()
		overview.clear_cache()

	def _account(self, provider, name):
		return frappe.get_doc({
			"doctype": "Social Account", "uuid": util.new_uuid(), "account_name": name, "username": name,
			"provider": provider, "provider_id": util.new_uuid(), "authorized": 1, "data": "{}",
		}).insert(ignore_permissions=True).name

	def _audience(self, account, totals: dict[int, int]):
		for ago, total in totals.items():
			frappe.get_doc({"doctype": "Social Account Audience", "account": account,
				"date": self.today - timedelta(days=ago), "total": total}).insert(ignore_permissions=True)

	def _row(self, rows, account):
		return next(r for r in rows if r["account"]["id"] == account)


	def test_follower_windows_with_losses_and_gaps(self):
		self._audience(self.x, {61: 900, 31: 950, 30: 1000, 8: 1090, 7: 1100, 2: 1180, 1: 1200, 0: 1195})
		data = overview.build(self.today, self.mine)["followers"]
		row = self._row(data["accounts"], self.x)
		self.assertEqual(row["total"], 1195)
		self.assertEqual(row["today"], {"value": -5, "previous": 20, "ready": None})
		self.assertEqual(row["yesterday"]["value"], 20)
		self.assertEqual(row["7_days"], {"value": 95, "previous": 1100 - 1000, "ready": None})
		self.assertEqual(row["30_days"], {"value": 195, "previous": 1000 - 900, "ready": None})
		self.assertFalse(row["short_history"])
		series = self._row([{"account": s["account"]} | s for s in data["chart"]["series"]], self.x)["values"]
		self.assertEqual((series[-1], series[-2], series[-4]), (-5, 20, 0))
		self.assertEqual(data["cards"]["today"]["value"], -5)

	def test_short_history_is_ready_later(self):
		self._audience(self.sky, {3: 100, 2: 104, 1: 110, 0: 111})
		row = self._row(overview.build(self.today, self.mine)["followers"]["accounts"], self.sky)
		self.assertTrue(row["short_history"])
		self.assertEqual(row["since"], (self.today - timedelta(days=3)).isoformat())
		self.assertEqual(row["today"]["value"], 1)
		self.assertEqual(row["7_days"], {"value": None, "previous": None,
			"ready": (self.today + timedelta(days=4)).isoformat()})

	def test_accounts_never_counted_are_left_out(self):
		self._audience(self.x, {1: 10, 0: 12})
		data = overview.build(self.today, self.mine)["followers"]
		self.assertEqual([r["account"]["id"] for r in data["accounts"]], [self.x])
		self.assertEqual(len(data["chart"]["series"]), 1)


	def test_reach_per_network(self):
		for ago, value in ((2, 300), (1, 200), (0, 50)):
			frappe.get_doc({"doctype": "Social Facebook Insight", "account": self.fb, "type": overview.FB_MEDIA_VIEW,
				"date": self.today - timedelta(days=ago), "value": value}).insert(ignore_permissions=True)
		frappe.get_doc({"doctype": "Social Facebook Insight", "account": self.fb, "type": overview.FB_POSTS_IMPRESSIONS,
			"date": self.today, "value": 999}).insert(ignore_permissions=True)
		for ago, total in ((2, 1000), (1, 1400), (0, 1450)):
			frappe.get_doc({"doctype": "Social Account Views", "account": self.x,
				"date": self.today - timedelta(days=ago), "total": total}).insert(ignore_permissions=True)
		reach = overview.build(self.today, self.mine)["reach"]
		fb, x = self._row(reach["accounts"], self.fb), self._row(reach["accounts"], self.x)
		self.assertEqual((fb["today"]["value"], fb["yesterday"]["value"], fb["total"]), (50, 200, 550))
		self.assertEqual((x["today"]["value"], x["yesterday"]["value"], x["total"]), (50, 400, 450))
		self.assertEqual(x["yesterday"]["previous"], None)
		self.assertEqual(fb["7_days"]["ready"], (self.today + timedelta(days=4)).isoformat())
		masto = self._row(reach["accounts"], self.masto)
		self.assertFalse(masto["available"])
		self.assertIn("Mastodon", masto["reason"])
		self.assertEqual(reach["cards"]["today"]["value"], 100)
		self.assertEqual(reach["cards"]["since"]["value"], 1000)
		self.assertEqual(reach["cards"]["since"]["date"], (self.today - timedelta(days=2)).isoformat())
		self.assertEqual({r["account"]["id"] for r in reach["accounts"][:2]}, {self.fb, self.x})

	def test_record_views_sums_imported_impressions(self):
		for i, impressions in enumerate((100, 250)):
			frappe.get_doc({"doctype": "Social Imported Post", "account": self.x, "provider_post_id": f"rv-{i}",
				"content": "{}", "metrics": json.dumps({"impressions": impressions}), "created_at": self.now}).insert(
				ignore_permissions=True)
		overview.record_views(self.x, "twitter")
		overview.record_views(self.x, "twitter")
		self.assertEqual(frappe.get_all("Social Account Views", filters={"account": self.x}, pluck="total"), [350])
		overview.record_views(self.masto, "mastodon")
		self.assertFalse(frappe.db.exists("Social Account Views", {"account": self.masto}))


	def test_rating(self):
		now = datetime.now(UTC)
		old = now - timedelta(days=3)
		self.assertEqual(overview.rate(5, 100, now - timedelta(hours=47), now)["rating"], "too_early")
		self.assertEqual(overview.rate(160, 100, old, now)["rating"], "strong")
		self.assertEqual(overview.rate(100, 100, old, now)["rating"], "normal")
		self.assertEqual(overview.rate(40, 100, old, now), {"rating": "weak", "ratio": 0.4})
		self.assertEqual(overview.rate(None, 100, old, now)["rating"], None)
		self.assertEqual(overview.rate(3, 0, old, now)["rating"], "strong")

	def _publish(self, hours_ago, metrics: dict[int, dict], text="A post"):
		post = models.create_post(list(metrics), [{"account_id": 0, "is_original": True,
			"content": [{"body": f"<div>{text}</div>", "media": []}]}])
		at = self.now - timedelta(hours=hours_ago)
		post.db_set({"status": "Published", "published_at": at, "scheduled_at": at})
		for row in post.accounts:
			pid = f"ov-{post.name}-{row.account}"
			row.db_set("provider_post_id", pid)
			if metrics[int(row.account)] is not None:
				frappe.get_doc({"doctype": "Social Imported Post", "account": row.account, "provider_post_id": pid,
					"content": "{}", "metrics": json.dumps(metrics[int(row.account)]), "created_at": at}).insert(
					ignore_permissions=True)
		return post.name

	def test_posts_table(self):
		for i in range(10):
			frappe.get_doc({"doctype": "Social Imported Post", "account": self.x, "provider_post_id": f"hist-{i}",
				"content": "{}", "metrics": json.dumps({"impressions": 500, "likes": 10}),
				"created_at": self.now - timedelta(days=10 + i)}).insert(ignore_permissions=True)
		strong = self._publish(72, {self.x: {"impressions": 2000, "likes": 50}}, "Strong one")
		weak = self._publish(96, {self.x: {"impressions": 100, "likes": 1}}, "Weak one")
		early = self._publish(5, {self.x: {"impressions": 50, "likes": 2}, self.masto: None}, "Early one")
		data = overview.posts(account_ids=self.mine)
		by_id = {p["id"]: p for p in data["data"]}
		self.assertEqual([p["id"] for p in data["data"][:3]], [early, strong, weak])
		self.assertEqual((by_id[strong]["rating"], by_id[strong]["views"], by_id[strong]["likes"]), ("strong", 2000, 50))
		self.assertEqual(by_id[weak]["rating"], "weak")
		self.assertEqual(by_id[early]["rating"], "too_early")
		self.assertEqual(by_id[early]["text"], "Early one")
		self.assertEqual([a["account"]["provider"] for a in by_id[early]["accounts"]], ["twitter", "mastodon"])
		self.assertEqual(by_id[early]["accounts"][1]["views"], None)
		self.assertEqual([p["id"] for p in overview.posts(sort="views", account_ids=self.mine)["data"][:3]], [strong, weak, early])
		self.assertEqual([p["id"] for p in overview.posts(network="mastodon", account_ids=self.mine)["data"]], [early])
		self.assertEqual([p["id"] for p in overview.posts(query="weak one", account_ids=self.mine)["data"]], [weak])

	def test_cache_is_cleared_by_imports(self):
		overview.overview()
		self.assertIsNotNone(frappe.cache.get_value(overview.CACHE_KEY))
		from frappe_social_media.core import imports

		imports._clear_overview()
		self.assertIsNone(frappe.cache.get_value(overview.CACHE_KEY))

	def test_update_runs_the_imports_once_and_tells_the_page(self):
		from unittest.mock import patch

		frappe.cache.delete_value(overview.UPDATING_KEY)
		with patch("frappe.enqueue") as enqueue:
			overview.update()
			overview.update()
		self.assertEqual(enqueue.call_count, 1)
		self.assertEqual(enqueue.call_args.args[0], overview.REFRESH_JOB)
		self.assertTrue(overview.is_updating())
		with patch("frappe_social_media.core.imports.import_account_audience") as audience, \
			patch("frappe_social_media.core.imports.import_account_data") as data, \
			patch("frappe_social_media.core.imports.process_metrics") as metrics, \
			patch("frappe.publish_realtime") as publish, patch.object(frappe.db, "commit"):
			overview.refresh_job("Administrator")
		for job in (audience, data, metrics):
			job.assert_called_once_with(now=True)
		self.assertEqual(publish.call_args.args[0], overview.UPDATED_EVENT)
		self.assertEqual(publish.call_args.kwargs["user"], "Administrator")
		self.assertFalse(overview.is_updating())
