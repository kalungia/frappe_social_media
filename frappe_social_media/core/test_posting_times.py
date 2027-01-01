# Copyright (c) 2026, Abraham Kalungi
# License: AGPL-3.0. See license.txt

from datetime import datetime, timedelta
from unittest.mock import patch
from zoneinfo import ZoneInfo

import frappe
from frappe.tests import IntegrationTestCase

from frappe_social_media.core import models, posting_times, util

ZONE = ZoneInfo("Africa/Nairobi")
MONDAY = datetime(2031, 3, 3, 8, 0, tzinfo=ZONE)


class TestPostingTimes(IntegrationTestCase):
	def setUp(self):
		self.enterContext(patch.object(util, "tz", return_value=ZONE))
		settings = frappe.get_single(posting_times.DOCTYPE)
		settings.set("posting_times", [])
		settings.save(ignore_permissions=True)
		self.account = frappe.get_doc({
			"doctype": "Social Account", "uuid": util.new_uuid(), "account_name": "Slots X", "username": "slotsx",
			"provider": "twitter", "provider_id": util.new_uuid(), "authorized": 1, "data": "{}",
		}).insert(ignore_permissions=True).name
		self.other = frappe.get_doc({
			"doctype": "Social Account", "uuid": util.new_uuid(), "account_name": "Slots Y", "username": "slotsy",
			"provider": "twitter", "provider_id": util.new_uuid(), "authorized": 1, "data": "{}",
		}).insert(ignore_permissions=True).name

	def tearDown(self):
		frappe.db.rollback()

	def post_at(self, local: datetime, status="Scheduled", accounts=None):
		utc = local.astimezone(ZoneInfo("UTC")).replace(tzinfo=None)
		post = models.create_post(accounts or [self.account], [{"account_id": 0, "is_original": True,
			"content": [{"body": "<div>Slot</div>", "media": []}]}], scheduled_at=utc)
		post.db_set("status", status)
		return post.name

	def at(self, day_offset, hour, minute=0):
		return (MONDAY + timedelta(days=day_offset)).replace(hour=hour, minute=minute)

	def test_defaults_when_nothing_is_set(self):
		self.assertTrue(posting_times.is_default())
		week = posting_times.weekly()
		self.assertEqual(list(week), posting_times.WEEKDAYS)
		self.assertTrue(all(times == ["09:00", "12:00", "17:00"] for times in week.values()))

	def test_save_and_read_back(self):
		saved = posting_times.save({"Monday": ["17:30", "8:05", "17:30"], "Friday": ["13:00:00"]})
		self.assertEqual(saved["Monday"], ["08:05", "17:30"])
		self.assertEqual(saved["Friday"], ["13:00"])
		self.assertEqual(saved["Tuesday"], [])
		self.assertFalse(posting_times.is_default())
		self.assertEqual(posting_times.weekly(), saved)

	def test_rejects_bad_times(self):
		self.assertRaises(frappe.ValidationError, posting_times.validate, {"Monday": ["25:00"]})
		self.assertRaises(frappe.ValidationError, posting_times.validate, {"Monday": ["noon"]})
		self.assertRaises(frappe.ValidationError, posting_times.validate, {"Monday": "09:00"})
		self.assertRaises(frappe.ValidationError, posting_times.validate, ["09:00"])
		too_many = [f"{h:02d}:00" for h in range(posting_times.MAX_PER_DAY + 1)]
		self.assertRaises(frappe.ValidationError, posting_times.validate, {"Monday": too_many})

	def test_next_open_slots_follow_the_week(self):
		slots = posting_times.next_open_slots(MONDAY, count=4)
		self.assertEqual(slots, [self.at(0, 9), self.at(0, 12), self.at(0, 17), self.at(1, 9)])
		self.assertTrue(all(slot.tzinfo == ZONE for slot in slots))

	def test_custom_week_skips_days_without_times(self):
		posting_times.save({"Wednesday": ["10:30"], "Monday": ["07:00"]})
		slots = posting_times.next_open_slots(MONDAY, count=3)
		self.assertEqual(slots, [self.at(2, 10, 30), self.at(7, 7), self.at(9, 10, 30)])

	def test_taken_slots_are_skipped(self):
		self.post_at(self.at(0, 9))
		self.post_at(self.at(0, 12, 40), status="Draft")
		self.assertEqual(posting_times.next_open_slots(MONDAY, count=2), [self.at(0, 17), self.at(1, 9)])

	def test_failed_posts_free_their_slot(self):
		self.post_at(self.at(0, 9), status="Failed")
		self.assertEqual(posting_times.next_open_slots(MONDAY, count=1), [self.at(0, 9)])

	def test_a_post_outside_the_window_does_not_take_it(self):
		self.post_at(self.at(0, 8, 59))
		self.post_at(self.at(0, 10, 0))
		self.assertEqual(posting_times.next_open_slots(MONDAY, count=1), [self.at(0, 9)])

	def test_window_ends_at_the_next_slot(self):
		posting_times.save({"Monday": ["09:00", "09:30"]})
		self.post_at(self.at(0, 9, 30))
		self.assertEqual(posting_times.next_open_slots(MONDAY, count=1), [self.at(0, 9)])

	def test_accounts_narrow_what_takes_a_slot(self):
		self.post_at(self.at(0, 9), accounts=[self.other])
		self.assertEqual(posting_times.next_open_slots(MONDAY, count=1), [self.at(0, 12)])
		self.assertEqual(posting_times.next_open_slots(MONDAY, count=1, accounts=[self.account]), [self.at(0, 9)])

	def test_upcoming_slots_mark_taken(self):
		self.post_at(self.at(0, 12))
		upcoming = posting_times.upcoming_slots(MONDAY, count=3)
		self.assertEqual([(u["at"], u["taken"]) for u in upcoming],
			[(self.at(0, 9), False), (self.at(0, 12), True), (self.at(0, 17), False)])

	def test_next_open_slot_keeps_a_lead(self):
		self.assertEqual(posting_times.next_open_slot(self.at(0, 8, 45)), self.at(0, 12))
		self.assertEqual(posting_times.next_open_slot(self.at(0, 8, 45), lead_minutes=0), self.at(0, 9))

	def test_naive_after_is_local(self):
		self.assertEqual(posting_times.next_open_slots(MONDAY.replace(tzinfo=None), 1), [self.at(0, 9)])

	def test_nothing_open_returns_empty(self):
		posting_times.save({"Monday": ["09:00"]})
		self.post_at(self.at(0, 9))
		self.assertEqual(posting_times.next_open_slots(MONDAY, count=1, days=3), [])
		self.assertIsNone(posting_times.next_open_slot(MONDAY, days=3))

	def test_slot_payload(self):
		self.assertEqual(posting_times.slot_payload(self.at(1, 17)), {"date": "2031-03-04", "time": "17:00"})
