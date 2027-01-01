# Copyright (c) 2026, Abraham Kalungi
# License: AGPL-3.0. See license.txt

import json
from unittest.mock import patch

import frappe
from frappe.flow.daemon.client import DaemonClient
from frappe.flow.lib.agent import sync_agents
from frappe.flow.lib.model import clear_enabled_cache
from frappe.flow.lib.session import call_on_complete
from frappe.flow.tests.test_fake_daemon import FakeDaemon, row, text
from frappe.tests import IntegrationTestCase

from frappe_social_media.ai import agent, brand_kit, ideas
from frappe_social_media.ai.test_ai import delete_agent
from frappe_social_media.core import util

GOOD = {
	"brand": [
		{"label": "What it means for you", "hook": "Your data never leaves the shop.", "format": "Single post", "angle": "one clear security promise"},
		{"label": "Myth vs. fact", "hook": "Myth: repairs wipe your phone.", "format": "Carousel", "angle": "busting a fear"},
		{"label": "Behind the decision", "hook": "Why we only fit original screens.", "format": "Thread", "angle": "quality over price"},
	],
	"post": [
		{"label": "How-to", "hook": "Back up in 5 minutes.", "format": "Short video", "angle": "practical"},
		{"label": "The tiny detail", "hook": "We clean every charging port.", "format": "Photo post", "angle": "care"},
		{"label": "Customer question", "hook": "Is a 4-year-old laptop worth fixing?", "format": "Single post", "angle": "honest advice"},
	],
}


def replies(*answers):
	queue = list(answers)

	def answer(seq, run_id, message):
		return [
			row(seq, "run_started", run_id=run_id),
			row(seq + 1, "user_message", content=message),
			row(seq + 2, "assistant_message", content=text(queue.pop(0))),
			row(seq + 3, "usage", input_tokens=10, output_tokens=5),
			row(seq + 4, "run_ended", reason="done"),
		]

	return answer


class TestIdeas(IntegrationTestCase):
	def setUp(self):
		self.enterContext(patch.dict(frappe.local.conf, {"flow_server_secret": "site-token"}))
		self.enterContext(patch("frappe.flow.lib.model.resolve_provider_credentials", return_value={}))
		self.enterContext(patch("frappe.publish_realtime"))
		frappe.db.set_value("Flow Model", {"embedding": 0}, "enabled", 0)
		delete_agent(agent.AGENT)
		delete_agent(ideas.AGENT)
		self.model = frappe.get_doc({
			"doctype": "Flow Model", "title": "Ideas Test Model", "model_id": "openai/gpt-4o-mini",
			"api_key": "sk-test", "enabled": 1,
		}).insert()
		clear_enabled_cache()
		frappe.db.delete(ideas.DOCTYPE)
		frappe.cache.delete_value([ideas.UPDATING_KEY, ideas.PENDING_KEY])
		kit = frappe.get_doc(brand_kit.DOCTYPE)
		kit.what_you_do = "We repair phones and laptops in a day, and your data stays private."
		kit.set("memory", [])
		kit.save(ignore_permissions=True)
		brand_kit.clear_cache()
		self.account = frappe.get_doc({
			"doctype": "Social Account", "uuid": util.new_uuid(), "account_name": "Ideas X", "username": "ideasx",
			"provider": "twitter", "provider_id": util.new_uuid(), "authorized": 1, "data": "{}",
		}).insert(ignore_permissions=True).name
		frappe.get_doc({
			"doctype": "Social Imported Post", "account": self.account, "provider_post_id": "ideas-1",
			"content": json.dumps({"text": "How to back up your phone before a repair."}),
			"metrics": json.dumps({"impressions": 900000, "likes": 30}), "created_at": util.utc_now().replace(tzinfo=None),
		}).insert(ignore_permissions=True)

	def tearDown(self):
		frappe.db.rollback()
		frappe.cache.delete_value([ideas.UPDATING_KEY, ideas.PENDING_KEY])
		clear_enabled_cache()
		brand_kit.clear_cache()

	def _generate(self, *answers):
		daemon = FakeDaemon(answer=replies(*answers))
		with patch.object(DaemonClient, "for_site", return_value=daemon):
			ideas.generate_job(frappe.session.user)
			session = frappe.get_doc("Flow Session", frappe.cache.get_value(ideas.UPDATING_KEY))
			for _turn in answers:
				session.sync()
				call_on_complete(session)
		return daemon, session


	def test_parse_takes_fenced_json_and_trims(self):
		reply = "Here you go:\n```json\n" + json.dumps({"brand": GOOD["brand"] + GOOD["post"]}) + "\n```"
		parsed = ideas.parse(reply, ["brand"])
		self.assertEqual(len(parsed["brand"]), ideas.PER_SOURCE)
		self.assertEqual(parsed["brand"][0]["hook"], "Your data never leaves the shop.")

	def test_parse_rejects_what_is_not_ideas(self):
		for reply in ("no json here", "{not json}", json.dumps({"brand": []}), json.dumps({"brand": [{"label": "x"}]})):
			with self.assertRaises(ideas.InvalidIdeas):
				ideas.parse(reply, ["brand"])
		with self.assertRaises(ideas.InvalidIdeas):
			ideas.parse(json.dumps({"brand": GOOD["brand"]}), ["brand", "post"])


	def test_sources_are_the_goal_and_the_best_post(self):
		found = ideas.sources()
		self.assertEqual([s["type"] for s in found], ["Brand kit", "Post"])
		self.assertIn("repair phones", found[0]["text"])
		self.assertEqual(found[1]["text"], "How to back up your phone before a repair.")
		self.assertIn("900,000 views", found[1]["meta"])

	def test_prompt_carries_kit_posts_sources_and_known_hooks(self):
		message = ideas.prompt(ideas.sources(), ideas.recent_posts(), ["An old hook"])
		self.assertIn("What we do: We repair phones", message)
		self.assertIn("X, ", message)
		self.assertIn("900,000 views, 30 likes", message)
		self.assertIn('brand: (Brand kit) "We repair', message)
		self.assertIn("- An old hook", message)
		self.assertTrue(message.endswith("Reply with the JSON object for: brand, post."))


	def test_hook_syncs_the_idea_writer_with_stable_instructions(self):
		sync_agents()
		doc = frappe.get_doc("Flow Agent", ideas.AGENT)
		self.assertEqual((doc.model, doc.is_system_generated, len(doc.tools)), (self.model.name, 1, 0))
		self.assertEqual(doc.instructions, ideas.INSTRUCTIONS)
		self.assertNotIn("{0}", ideas.INSTRUCTIONS)

	def test_one_run_saves_three_ideas_per_source(self):
		daemon, session = self._generate(json.dumps(GOOD))
		self.assertEqual(len([c for c in daemon.calls if c[0] == "run"]), 1)
		self.assertEqual(session.agent, ideas.AGENT)
		saved = frappe.get_all(ideas.DOCTYPE, fields=["source_type", "label", "hook", "format", "angle", "status"])
		self.assertEqual(len(saved), 6)
		self.assertEqual({r.source_type for r in saved}, {"Brand kit", "Post"})
		self.assertTrue(all(r.status == "New" for r in saved))
		self.assertFalse(ideas.is_updating())
		page = ideas.page()
		self.assertEqual([s["kind"] for s in page["sections"]], ["brand", "post"])
		self.assertEqual(len(page["sections"][0]["ideas"]), 3)
		self.assertTrue(page["updated_at"])

	def test_invalid_json_is_asked_for_again_once(self):
		daemon, _session = self._generate("Sure! Here are some ideas: brand...", json.dumps(GOOD))
		runs = [c for c in daemon.calls if c[0] == "run"]
		self.assertEqual(len(runs), 2)
		self.assertIn("Reply again with only the JSON object", runs[1][2])
		self.assertEqual(frappe.db.count(ideas.DOCTYPE), 6)

	def test_twice_invalid_gives_up_without_ideas(self):
		self._generate("nope", "still nope")
		self.assertEqual(frappe.db.count(ideas.DOCTYPE), 0)
		self.assertFalse(ideas.is_updating())

	def test_update_replaces_untouched_ideas_and_keeps_the_rest(self):
		self._generate(json.dumps(GOOD))
		kept = frappe.get_all(ideas.DOCTYPE, pluck="name", limit=2)
		ideas.set_status(kept[0], "Saved")
		ideas.set_status(kept[1], "Dismissed")
		own = ideas.add("Our own idea")
		angle = ideas.add("My angle", "Brand kit", "what_you_do", "We repair phones")
		self._generate(json.dumps(GOOD))
		left = set(frappe.get_all(ideas.DOCTYPE, pluck="name"))
		self.assertTrue({*kept, own, angle} <= left)
		self.assertEqual(len(left), 4 + 6)
		self.assertEqual(frappe.db.count(ideas.DOCTYPE, {"status": "Dismissed"}), 1)


	def test_draft_starts_a_writer_chat_for_a_network(self):
		self._generate(json.dumps(GOOD))
		name = frappe.get_all(ideas.DOCTYPE, filters={"source_type": "Brand kit"}, pluck="name", order_by="creation asc")[0]
		daemon = FakeDaemon()
		with patch.object(DaemonClient, "for_site", return_value=daemon):
			result = ideas.draft(name, "twitter")
		message = next(c[2] for c in daemon.calls if c[0] == "run")
		accounts = message.split("]", 1)[0].removeprefix("[accounts: ").split(", ")
		self.assertIn(str(self.account), accounts)
		self.assertEqual(
			set(accounts),
			{str(a) for a in frappe.get_all("Social Account", {"provider": "twitter", "authorized": 1}, pluck="name")},
		)
		self.assertIn("Draft a post from this idea: ", message)
		self.assertIn('It grows from our brand kit: "We repair', message)
		doc = frappe.get_doc(ideas.DOCTYPE, name)
		self.assertEqual((doc.status, doc.session), ("Drafted", result["session"]))

	def test_draft_without_ai_opens_the_editor_text(self):
		name = ideas.add("A sale on screen repairs")
		self.model.db_set("enabled", 0)
		clear_enabled_cache()
		self.assertEqual(ideas.draft(name), {"body": "A sale on screen repairs"})
		self.assertEqual(frappe.db.get_value(ideas.DOCTYPE, name, "status"), "Drafted")
