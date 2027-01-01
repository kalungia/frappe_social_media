# Copyright (c) 2026, Abraham Kalungi
# License: AGPL-3.0. See license.txt

import json
from datetime import datetime, timedelta
from unittest.mock import patch
from zoneinfo import ZoneInfo

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, now_datetime

from frappe_social_media.ai.test_ai import delete_agent
from frappe_social_media.core import social_tasks as engine
from frappe_social_media.core import task_sources as sources
from frappe_social_media.core import util

RSS = """<?xml version="1.0"?><rss version="2.0"><channel><title>Blog</title>
{items}
</channel></rss>"""
RSS_ITEM = "<item><title>{title}</title><link>https://example.com/{slug}</link><guid>{slug}</guid><description>About {title}</description></item>"


def rss(*titles):
	return RSS.format(items="".join(RSS_ITEM.format(title=t, slug=t.lower().replace(" ", "-")) for t in titles)).encode()


class TestSocialTasks(IntegrationTestCase):
	def setUp(self):
		engine.clear_map()
		self.enqueued = []
		self.enterContext(patch.object(engine, "enqueue", side_effect=lambda task, ctx: self.enqueued.append((task.name, ctx))))
		self.enterContext(patch.object(engine, "use_ai", return_value=False))
		self.enterContext(patch("frappe.publish_realtime"))
		self.account = frappe.get_doc({
			"doctype": "Social Account", "uuid": util.new_uuid(), "account_name": "Tasks X", "username": "tasksx",
			"provider": "twitter", "provider_id": util.new_uuid(), "authorized": 1, "data": "{}",
		}).insert(ignore_permissions=True).name

	def tearDown(self):
		frappe.db.rollback()
		engine.clear_map()

	def task(self, **values):
		data = {
			"doctype": engine.DOCTYPE, "task_name": "Test task", "trigger_type": engine.RECORD, "ref_doctype": "ToDo",
			"event": engine.CREATED, "use_ai": 0, "daily_cap": 5, "cooldown_days": 7, "max_failures": 3,
			"accounts": json.dumps([self.account]), **values,
		}
		conditions = data.pop("conditions", [])
		doc = frappe.get_doc(data)
		for row in conditions:
			doc.append("conditions", row)
		return doc.insert(ignore_permissions=True)

	def todo(self, **values):
		return frappe.get_doc({"doctype": "ToDo", "description": "Call the supplier", **values}).insert(ignore_permissions=True)

	def fired(self):
		return [ctx for _name, ctx in self.enqueued]


	def test_every_doctype_of_this_app_starts_with_social(self):
		names = frappe.get_all("DocType", filters={"module": engine.MODULE}, pluck="name")
		self.assertIn("Social Task", names)
		self.assertIn("Social Task Run", names)
		self.assertEqual([n for n in names if not n.startswith("Social ")], [])


	def test_created_fires_on_insert_only(self):
		self.task(event=engine.CREATED)
		todo = self.todo()
		self.assertEqual(len(self.fired()), 1)
		self.assertEqual((self.fired()[0]["doctype"], self.fired()[0]["name"]), ("ToDo", todo.name))
		todo.description = "Call again"
		todo.save()
		self.assertEqual(len(self.fired()), 1)

	def test_updated_fires_on_save_not_insert(self):
		self.task(event=engine.UPDATED)
		todo = self.todo()
		self.assertEqual(self.fired(), [])
		todo.priority = "High"
		todo.save()
		self.assertEqual(len(self.fired()), 1)
		self.assertEqual(self.fired()[0]["event"], engine.UPDATED)

	def test_deleted_keeps_a_snapshot_of_the_chosen_fields(self):
		self.task(event=engine.DELETED, include_fields=json.dumps(["description", "priority"]))
		todo = self.todo(priority="Low")
		todo.delete()
		snapshot = self.fired()[0]["snapshot"]
		self.assertEqual(snapshot["priority"], "Low")
		self.assertNotIn("allocated_to", snapshot)

	def test_field_changes_only_for_watched_fields(self):
		self.task(event=engine.CHANGED, watch_fields=json.dumps(["status"]))
		todo = self.todo()
		todo.priority = "High"
		todo.save()
		self.assertEqual(self.fired(), [])
		todo.status = "Closed"
		todo.save()
		self.assertEqual(len(self.fired()), 1)

	def test_submit_events_need_a_submittable_doctype(self):
		with self.assertRaises(frappe.ValidationError):
			self.task(event=engine.SUBMITTED)

	def test_specific_records_only(self):
		first, second = self.todo(), self.todo()
		self.task(event=engine.UPDATED, record_scope="Specific records", records=json.dumps([second.name]))
		for todo in (first, second):
			todo.priority = "High"
			todo.save()
		self.assertEqual([c["name"] for c in self.fired()], [second.name])

	def test_this_apps_doctypes_are_never_watched(self):
		with self.assertRaises(frappe.ValidationError):
			self.task(ref_doctype="Social Post")
		self.assertNotIn("Social Post", engine.task_map())
		self.assertNotIn("Social Task Run", engine.task_map())

	def test_a_doctype_no_task_watches_costs_one_cached_lookup(self):
		self.task(ref_doctype="Note", event=engine.CREATED)
		engine.task_map()
		with (
			patch.object(engine, "_build_map", side_effect=AssertionError("map rebuilt")),
			patch.object(engine, "_events", side_effect=AssertionError("events read")),
		):
			self.todo()
		self.assertEqual(self.fired(), [])

	def test_saving_a_task_refreshes_the_map(self):
		self.assertNotIn("Contact", engine.task_map())
		task = self.task(ref_doctype="Contact")
		self.assertEqual(engine.task_map().get("Contact"), [task.name])
		task.enabled = 0
		task.save()
		self.assertNotIn("Contact", engine.task_map())

	def test_a_broken_condition_never_breaks_the_save(self):
		self.task(condition_expression="doc.missing_field > 3")
		with patch.object(engine.frappe, "log_error") as log:
			todo = self.todo()
		self.assertTrue(frappe.db.exists("ToDo", todo.name))
		log.assert_called_once()


	def test_operators(self):
		c = engine.compare
		self.assertTrue(c(5, ">", "0", "Float"))
		self.assertFalse(c(0, ">", "0", "Float"))
		self.assertTrue(c(0, "<=", "0", "Int"))
		self.assertTrue(c("Open", "=", "Open"))
		self.assertTrue(c("Open", "!=", "Closed"))
		self.assertTrue(c("Blue Shirt", "contains", "shirt"))
		self.assertTrue(c("High", "in", "Medium, high"))
		self.assertFalse(c("Low", "in", "Medium, High"))
		self.assertTrue(c("x", "is set", None))
		self.assertTrue(c("", "is not set", None))
		self.assertTrue(c(None, "is not set", None))
		self.assertTrue(c("2026-12-24", ">", "2026-12-01", "Date"))
		self.assertTrue(c(12, ">=", "12"))
		self.assertTrue(c("10", ">", "9"))

	def test_rows_and_expression_are_anded(self):
		task = frappe._dict(conditions=[frappe._dict(fieldname="priority", operator="=", value="High")],
			condition_expression="doc.status == 'Open'")
		self.assertTrue(engine.condition_true(task, frappe._dict(doctype="ToDo", priority="High", status="Open")))
		self.assertFalse(engine.condition_true(task, frappe._dict(doctype="ToDo", priority="High", status="Closed")))
		self.assertFalse(engine.condition_true(task, frappe._dict(doctype="ToDo", priority="Low", status="Open")))

	def test_unsafe_expressions_are_refused(self):
		with self.assertRaises(frappe.ValidationError):
			self.task(condition_expression="doc.__class__")
		with self.assertRaises(Exception):
			engine.evaluate("__import__('os')", frappe._dict())

	def test_becomes_true_fires_once_on_the_edge(self):
		self.task(event=engine.UPDATED, becomes_true=1,
			conditions=[{"fieldname": "status", "operator": "=", "value": "Open"}])
		todo = self.todo(status="Closed")
		todo.status = "Open"
		todo.save()
		self.assertEqual(len(self.fired()), 1)
		todo.priority = "High"
		todo.save()
		self.assertEqual(len(self.fired()), 1)
		todo.status = "Closed"
		todo.save()
		todo.status = "Open"
		todo.save()
		self.assertEqual(len(self.fired()), 2)

	def test_becomes_true_with_numbers_like_stock(self):
		task = frappe._dict(becomes_true=1, event=engine.UPDATED, record_scope="All matching",
			conditions=[frappe._dict(fieldname="actual_qty", operator=">", value="0")], condition_expression="")
		doc = frappe._dict(doctype="Bin", name="B1", actual_qty=4)
		self.assertTrue(engine.matches(task, doc, before=frappe._dict(doctype="Bin", actual_qty=0)))
		self.assertFalse(engine.matches(task, doc, before=frappe._dict(doctype="Bin", actual_qty=2)))
		self.assertTrue(engine.matches(task, doc, before=None, use_before=False))


	def _context(self, todo, key="k1"):
		return {"source": "record", "doctype": "ToDo", "name": todo.name, "event": engine.CREATED, "key": key,
			"title": todo.description}

	def test_dedupe_one_post_per_occurrence(self):
		task = self.task(template="{{ doc.description }}")
		todo = self.todo()
		first = engine.execute(task.name, self._context(todo, "same"))
		self.assertTrue(first)
		self.assertIsNone(engine.execute(task.name, self._context(todo, "same")))
		self.assertEqual(frappe.db.count("Social Post", {"social_task": task.name}), 1)

	def test_cooldown_per_record(self):
		task = self.task(template="{{ doc.description }}", cooldown_days=7)
		todo = self.todo()
		engine.execute(task.name, self._context(todo, "a"))
		second = engine.execute(task.name, self._context(todo, "b"))
		run = frappe.get_doc(engine.RUN, second)
		self.assertEqual(run.status, engine.SKIPPED)
		self.assertIn("cooldown is 7 days", run.reason)
		other = engine.execute(task.name, self._context(self.todo(), "c"))
		self.assertEqual(frappe.db.get_value(engine.RUN, other, "status"), engine.DRAFTED)

	def test_daily_cap(self):
		task = self.task(template="Hi", daily_cap=2, cooldown_days=0)
		statuses = [frappe.db.get_value(engine.RUN, engine.execute(task.name, self._context(self.todo(), f"k{i}")), "status")
			for i in range(3)]
		self.assertEqual(statuses, [engine.DRAFTED, engine.DRAFTED, engine.SKIPPED])
		self.assertIn("daily limit of 2", frappe.db.get_value(engine.RUN, {"task": task.name, "status": engine.SKIPPED}, "reason"))


	def test_template_sees_only_the_chosen_fields(self):
		task = self.task(include_fields=json.dumps(["description"]),
			template="{{ doc.description }}|{{ doc.priority or 'hidden' }}|{{ fields[0].label }}")
		todo = self.todo(priority="High")
		run = engine.execute(task.name, self._context(todo))
		post = frappe.get_doc("Social Post", frappe.db.get_value(engine.RUN, run, "post"))
		body = json.loads(post.versions[0].content)[0]["body"]
		self.assertIn("Call the supplier|hidden|Description", body)
		self.assertEqual(post.social_task, task.name)

	def test_ai_off_falls_back_to_the_template(self):
		task = self.task(use_ai=1, template="Fallback: {{ doc.description }}")
		with patch.object(engine, "use_ai", wraps=lambda t: False):
			run = engine.execute(task.name, self._context(self.todo()))
		self.assertEqual(frappe.db.get_value(engine.RUN, run, "status"), engine.DRAFTED)

	def test_no_template_uses_the_first_facts(self):
		task = self.task(include_fields=json.dumps(["description", "priority"]))
		run = engine.execute(task.name, self._context(self.todo(priority="High")))
		post = frappe.get_doc("Social Post", frappe.db.get_value(engine.RUN, run, "post"))
		self.assertIn("Call the supplier", post.versions[0].content)
		self.assertIn("High", post.versions[0].content)

	def test_unsafe_templates_are_refused(self):
		with self.assertRaises(frappe.ValidationError):
			self.task(template="{{ doc.__class__.__mro__ }}")
		with self.assertRaises(frappe.ValidationError):
			engine.render_template("{{ frappe.db.sql('select 1') }}", {})
		with self.assertRaises(frappe.ValidationError):
			engine.render_template("{{ ''.join.__self__ }}", {})

	def test_facts_are_compact_label_value_lines(self):
		task = frappe._dict(include_fields=json.dumps(["description", "priority", "date"]), include_children=0)
		todo = self.todo(priority="High", date="2026-12-24")
		facts = dict(engine.record_facts(task, todo))
		self.assertEqual(facts["Priority"], "High")
		self.assertIn("Description", facts)
		self.assertNotIn("Assigned To", facts)


	def test_draft_by_default(self):
		task = self.task(template="Hello")
		run = frappe.get_doc(engine.RUN, engine.execute(task.name, self._context(self.todo())))
		self.assertEqual(run.status, engine.DRAFTED)
		self.assertEqual(frappe.db.get_value("Social Post", run.post, "status"), "Draft")
		task.reload()
		self.assertEqual((task.posts_count, task.last_status), (1, engine.DRAFTED))

	def test_schedule_at_a_date_field_minus_a_day(self):
		task = self.task(template="Reminder", output_mode=engine.SCHEDULE_POST, schedule_mode=engine.FROM_FIELD,
			date_field="date", date_offset_hours=-24, time_of_day="10:00")
		day = add_days(frappe.utils.nowdate(), 5)
		run = frappe.get_doc(engine.RUN, engine.execute(task.name, self._context(self.todo(date=day))))
		self.assertEqual(run.status, engine.SCHEDULED, run.reason)
		scheduled = util.to_local(frappe.db.get_value("Social Post", run.post, "scheduled_at"))
		self.assertEqual((scheduled.date().isoformat(), scheduled.strftime("%H:%M")), (add_days(day, -1), "10:00"))
		self.assertEqual(frappe.db.get_value("Social Post", run.post, "status"), "Scheduled")

	def test_schedule_in_the_past_stays_a_draft(self):
		task = self.task(template="Late", output_mode=engine.SCHEDULE_POST, schedule_mode=engine.FROM_FIELD,
			date_field="date", date_offset_hours=-24)
		run = frappe.get_doc(engine.RUN, engine.execute(task.name, self._context(self.todo(date=add_days(frappe.utils.nowdate(), -3)))))
		self.assertEqual(run.status, engine.DRAFTED)
		self.assertIn("kept as a draft", run.reason)

	def test_post_now_publishes(self):
		task = self.task(template="Now", output_mode=engine.POST_NOW)
		with patch("frappe_social_media.core.publishing.publish_post") as publish:
			run = frappe.get_doc(engine.RUN, engine.execute(task.name, self._context(self.todo())))
		self.assertEqual(run.status, engine.POSTED)
		publish.assert_called_once_with(run.post)

	def test_post_now_without_accounts_is_a_draft(self):
		task = self.task(template="Now", output_mode=engine.POST_NOW, accounts=None)
		with patch("frappe_social_media.core.publishing.publish_post") as publish:
			run = frappe.get_doc(engine.RUN, engine.execute(task.name, self._context(self.todo())))
		self.assertEqual(run.status, engine.DRAFTED)
		publish.assert_not_called()

	def test_notifies_chosen_users(self):
		task = self.task(template="Hi", notify_users=json.dumps(["Administrator"]))
		with patch("frappe.desk.doctype.notification_log.notification_log.enqueue_create_notification") as notify:
			engine.execute(task.name, self._context(self.todo()))
		users, values = notify.call_args.args
		self.assertEqual(users, ["Administrator"])
		self.assertTrue(values["link"].startswith("/social/posts/"))


	def test_auto_pause_after_failures_in_a_row(self):
		task = self.task(max_failures=3)
		for _ in range(3):
			engine.record_failure(task, "The feed answered with error 500.")
		task.reload()
		self.assertEqual(task.enabled, 0)
		self.assertIn("Paused after 3 failures", task.paused_reason)
		self.assertIn("error 500", task.paused_reason)
		self.assertNotIn("ToDo", engine.task_map())
		task.enabled = 1
		task.save()
		self.assertEqual((task.failure_count, task.paused_reason), (0, None))

	def test_a_failed_write_is_logged_and_counted(self):
		task = self.task(template="{{ doc.description }}")
		with patch.object(engine, "render", side_effect=frappe.ValidationError("Template broke")):
			run = frappe.get_doc(engine.RUN, engine.execute(task.name, self._context(self.todo())))
		self.assertEqual((run.status, run.reason), (engine.FAILED, "Template broke"))
		self.assertEqual(frappe.db.get_value(engine.DOCTYPE, task.name, "failure_count"), 1)


	def test_schedule_due_calculation(self):
		tz = util.tz()
		task = frappe._dict(trigger_type=engine.SCHEDULE, frequency="Weekly", weekdays="mon,thu", run_time="09:00:00")
		after = datetime(2026, 12, 22, 12, 0, tzinfo=tz)
		local = util.as_utc(sources.next_run(task, after)).astimezone(tz)
		self.assertEqual((local.strftime("%a %H:%M"), local.day), ("Thu 09:00", 24))
		task.update(frequency="Daily")
		self.assertEqual(util.as_utc(sources.next_run(task, after)).astimezone(tz).day, 23)
		task.update(frequency="Monthly", month_day=1)
		self.assertEqual(util.as_utc(sources.next_run(task, after)).astimezone(tz).date().isoformat(), "2027-01-01")
		task.update(frequency="Cron", cron="30 7 * * *")
		self.assertEqual(util.as_utc(sources.next_run(task, after)).astimezone(tz).strftime("%d %H:%M"), "23 07:30")
		self.assertFalse(sources.valid_cron("not a cron"))
		feed = frappe._dict(trigger_type=engine.FEED, feed_interval="15 minutes")
		start = datetime(2026, 12, 22, 12, 0, tzinfo=ZoneInfo("UTC"))
		self.assertEqual(sources.next_run(feed, start), datetime(2026, 12, 22, 12, 15))

	def test_run_due_enqueues_and_moves_the_next_run(self):
		task = self.task(trigger_type=engine.SCHEDULE, ref_doctype=None, frequency="Daily", run_time="09:00")
		task.db_set("next_run_at", now_datetime() - timedelta(days=1))
		with patch.object(sources.frappe, "enqueue") as enqueue:
			sources.run_due()
		enqueue.assert_called_once()
		self.assertGreater(util.as_utc(frappe.db.get_value(engine.DOCTYPE, task.name, "next_run_at")), util.utc_now())
		with patch.object(sources.frappe, "enqueue") as enqueue:
			sources.run_due()
		enqueue.assert_not_called()

	def test_schedule_picks_records_not_posted_lately(self):
		task = self.task(trigger_type=engine.SCHEDULE, frequency="Daily", pick_records=1, pick_count=1,
			template="{{ doc.description }}", conditions=[{"fieldname": "priority", "operator": "=", "value": "High"}])
		self.todo(priority="Low")
		first = self.todo(priority="High", description="First")
		second = self.todo(priority="High", description="Second")
		engine.run_schedule(task, "day-1")
		engine.run_schedule(task, "day-2")
		names = frappe.get_all(engine.RUN, filters={"task": task.name}, pluck="ref_name", order_by="creation asc")
		self.assertEqual(sorted(names), sorted([first.name, second.name]))

	def test_schedule_without_records_runs_once(self):
		task = self.task(trigger_type=engine.SCHEDULE, ref_doctype=None, frequency="Weekly", template="Tip of the week")
		engine.run_schedule(task, "w1")
		engine.run_schedule(task, "w1")
		self.assertEqual(frappe.db.count(engine.RUN, {"task": task.name}), 1)


	def _feed_task(self, **values):
		with patch.object(sources, "_public_host", return_value=True):
			return self.task(trigger_type=engine.FEED, ref_doctype=None, feed_url="https://example.com/feed",
				template="{{ item.title }} {{ item.link }}", cooldown_days=0, **values)

	def test_rss_first_check_learns_then_new_items_post(self):
		task = self._feed_task()
		with patch.object(sources, "fetch", return_value=rss("Old one", "Older")):
			self.assertEqual(sources.check_feed(task), [])
		self.assertEqual(frappe.db.count(engine.RUN, {"task": task.name}), 0)
		task.reload()
		with patch.object(sources, "fetch", return_value=rss("Brand new", "Old one", "Older")):
			fresh = sources.check_feed(task)
		self.assertEqual([i["title"] for i in fresh], ["Brand new"])
		run = frappe.get_doc(engine.RUN, {"task": task.name})
		self.assertEqual((run.status, run.item_title, run.item_link), (engine.DRAFTED, "Brand new", "https://example.com/brand-new"))
		task.reload()
		with patch.object(sources, "fetch", return_value=rss("Brand new", "Old one")):
			self.assertEqual(sources.check_feed(task), [])

	def test_atom_and_json_feeds(self):
		atom = b"""<feed xmlns="http://www.w3.org/2005/Atom"><entry><id>tag:1</id><title>Atom post</title>
			<link rel="alternate" href="https://example.com/a"/><summary>Hi</summary></entry></feed>"""
		item = sources.parse_xml_feed(atom)[0]
		self.assertEqual((item["id"], item["link"]), ("tag:1", "https://example.com/a"))
		data = json.dumps({"data": {"products": [{"sku": "A1", "title": "Mug"}, {"sku": "A2", "title": "Cup"}]}}).encode()
		items = sources.parse_json_feed(data, "data.products", "sku")
		self.assertEqual([i["id"] for i in items], ["A1", "A2"])
		with self.assertRaises(sources.SourceError):
			sources.parse_json_feed(data, "data.missing", None)
		with self.assertRaises(sources.SourceError):
			sources.parse_xml_feed(b'<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "aaaa">]><rss/>')

	def test_feed_links_must_be_public(self):
		for url in ("http://localhost/feed", "http://127.0.0.1/x", "ftp://example.com/x", "file:///etc/passwd"):
			with self.assertRaises(sources.SourceError):
				sources.check_url(url)
		with patch.object(sources.socket, "getaddrinfo", return_value=[(None, None, None, None, ("10.0.0.5", 0))]):
			with self.assertRaises(sources.SourceError):
				sources.check_url("https://intranet.example.com/feed")

	def test_feed_failure_is_counted(self):
		task = self._feed_task()
		with patch.object(sources, "fetch", side_effect=sources.SourceError("The link answered with error 404.")):
			sources.due_job(task.name)
		run = frappe.get_doc(engine.RUN, {"task": task.name})
		self.assertEqual((run.status, run.reason), (engine.FAILED, "The link answered with error 404."))
		self.assertEqual(frappe.db.get_value(engine.DOCTYPE, task.name, "failure_count"), 1)


	def test_webhook_token(self):
		task = self.task(trigger_type=engine.WEBHOOK, ref_doctype=None)
		token = task.get_password("webhook_token")
		self.assertEqual(len(token), 32)
		self.assertTrue(sources.token_matches(task.name, token))
		self.assertFalse(sources.token_matches(task.name, token[:-1] + "x"))
		self.assertFalse(sources.token_matches(task.name, ""))
		self.assertFalse(sources.token_matches("no-such-task", token))
		other = self.task(trigger_type=engine.RECORD)
		self.assertFalse(sources.token_matches(other.name, token))

	def test_webhook_body_becomes_a_post(self):
		task = self.task(trigger_type=engine.WEBHOOK, ref_doctype=None, template="{{ item.title }} at {{ item.price }}",
			cooldown_days=0)
		run = engine.execute(task.name, {"source": "webhook", "key": "webhook:o1",
			"item": {"title": "Blue mug", "price": "12"}, "title": "Blue mug"})
		post = frappe.db.get_value(engine.RUN, run, "post")
		self.assertIn("Blue mug at 12", frappe.get_doc("Social Post", post).versions[0].content)


class TestTaskWriter(IntegrationTestCase):

	def setUp(self):
		from frappe.flow.lib.model import clear_enabled_cache

		from frappe_social_media.ai import task_writer

		self.writer = task_writer
		engine.clear_map()
		self.enterContext(patch.dict(frappe.local.conf, {"flow_server_secret": "site-token"}))
		self.enterContext(patch("frappe.flow.lib.model.resolve_provider_credentials", return_value={}))
		self.enterContext(patch("frappe.publish_realtime"))
		frappe.db.set_value("Flow Model", {"embedding": 0}, "enabled", 0)
		delete_agent(task_writer.AGENT)
		frappe.get_doc({"doctype": "Flow Model", "title": "Task Test Model", "model_id": "openai/gpt-4o-mini",
			"api_key": "sk-test", "enabled": 1}).insert()
		clear_enabled_cache()
		self.account = frappe.get_doc({
			"doctype": "Social Account", "uuid": util.new_uuid(), "account_name": "Writer X", "username": "writerx",
			"provider": "twitter", "provider_id": util.new_uuid(), "authorized": 1, "data": "{}",
		}).insert(ignore_permissions=True).name
		self.task = frappe.get_doc({
			"doctype": engine.DOCTYPE, "task_name": "AI task", "trigger_type": engine.RECORD, "ref_doctype": "ToDo",
			"event": engine.CREATED, "use_ai": 1, "include_fields": json.dumps(["description"]),
			"instructions": "Announce it.", "rules": "No emoji\n- Say 'team'", "accounts": json.dumps([self.account]),
		}).insert(ignore_permissions=True)
		self.todo = frappe.get_doc({"doctype": "ToDo", "description": "Ship the blue mugs", "priority": "High"}).insert()

	def tearDown(self):
		from frappe.flow.lib.model import clear_enabled_cache

		frappe.db.rollback()
		frappe.cache.delete_value(self.writer.PENDING_KEY)
		clear_enabled_cache()
		engine.clear_map()

	def _run(self, *answers):
		from frappe.flow.daemon.client import DaemonClient
		from frappe.flow.lib.session import call_on_complete
		from frappe.flow.tests.test_fake_daemon import FakeDaemon

		from frappe_social_media.ai.test_ideas import replies

		daemon = FakeDaemon(answer=replies(*answers))
		with patch.object(DaemonClient, "for_site", return_value=daemon):
			run = engine.execute(self.task.name, {"source": "record", "doctype": "ToDo", "name": self.todo.name,
				"event": engine.CREATED, "key": "ai-1", "title": "Ship"})
			session = frappe.get_doc("Flow Session", frappe.get_all("Flow Session", order_by="creation desc", limit=1, pluck="name")[0])
			for _turn in answers:
				session.sync()
				call_on_complete(session)
		return daemon, frappe.get_doc(engine.RUN, run)

	def test_instructions_are_stable_and_cacheable(self):
		self.assertNotIn("{", self.writer.instructions().split("Reply with one JSON object")[0])
		self.assertIn("X 280", self.writer.instructions())

	def test_one_call_writes_the_post_from_the_chosen_fields_only(self):
		daemon, run = self._run(json.dumps({"text": "The blue mugs ship today, team.", "versions": [], "label": ""}))
		messages = [c[2] for c in daemon.calls if c[0] == "run"]
		self.assertEqual(len(messages), 1)
		self.assertIn("Description: Ship the blue mugs", messages[0])
		self.assertNotIn("High", messages[0])
		self.assertIn("- Say 'team'", messages[0])
		self.assertEqual((run.status, run.ai_calls), (engine.DRAFTED, 1))
		post = frappe.get_doc("Social Post", run.post)
		self.assertIn("The blue mugs ship today, team.", post.versions[0].content)

	def test_garbled_reply_is_asked_again_once(self):
		daemon, run = self._run("Sure! here it is", json.dumps({"text": "Mugs out now."}))
		self.assertEqual(len([c for c in daemon.calls if c[0] == "run"]), 2)
		self.assertEqual((run.status, run.ai_calls), (engine.DRAFTED, 2))

	def test_twice_garbled_fails_the_run(self):
		_daemon, run = self._run("nope", "still nope")
		self.assertEqual(run.status, engine.FAILED)
		self.assertEqual(frappe.db.get_value(engine.DOCTYPE, self.task.name, "failure_count"), 1)
