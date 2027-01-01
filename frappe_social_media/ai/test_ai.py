# Copyright (c) 2026, Abraham Kalungi
# License: AGPL-3.0. See license.txt

from unittest.mock import patch

import frappe
from frappe.flow.daemon.callback import tool_callback
from frappe.flow.daemon.client import DaemonClient
from frappe.flow.lib.agent import sync_agents
from frappe.flow.lib.model import clear_enabled_cache
from frappe.flow.tests.test_fake_daemon import FakeDaemon
from frappe.tests import IntegrationTestCase

from frappe_social_media.ai import agent, brand_kit, chat
from frappe_social_media.core import models, util

TOOL = "frappe_social_media__{}"


def delete_agent(name: str):
	for table in frappe.get_meta("Flow Agent").get_table_fields():
		frappe.db.delete(table.options, {"parent": name, "parenttype": "Flow Agent"})
	frappe.db.delete("Flow Agent", {"name": name})


class FlowTestCase(IntegrationTestCase):

	def setUp(self):
		self.enterContext(patch.dict(frappe.local.conf, {"flow_server_secret": "site-token"}))
		self.enterContext(patch("frappe.flow.lib.model.resolve_provider_credentials", return_value={}))
		self.daemon = FakeDaemon()
		self.enterContext(patch.object(DaemonClient, "for_site", return_value=self.daemon))
		frappe.db.set_value("Flow Model", {"embedding": 0}, "enabled", 0)
		delete_agent(agent.AGENT)
		self.model = frappe.get_doc(
			{
				"doctype": "Flow Model",
				"title": "Post Writer Test Model",
				"model_id": "openai/gpt-4o-mini",
				"api_key": "sk-test",
				"enabled": 1,
			}
		).insert()
		clear_enabled_cache()
		self.accounts = [self._account("twitter", "Test X"), self._account("instagram", "Test IG")]

	def tearDown(self):
		frappe.db.rollback()
		clear_enabled_cache()
		brand_kit.clear_cache()

	def _account(self, provider: str, name: str) -> int:
		return (
			frappe.get_doc(
				{
					"doctype": "Social Account",
					"uuid": util.new_uuid(),
					"account_name": name,
					"username": name.lower().replace(" ", ""),
					"provider": provider,
					"provider_id": util.new_uuid(),
					"authorized": 1,
					"data": "{}",
				}
			)
			.insert(ignore_permissions=True)
			.name
		)

	def _session(self) -> str:
		agent.ensure_agent()
		from frappe.flow.lib.session import new_session

		return new_session(agent.AGENT).name

	def call(self, session: str, name: str, **args) -> dict:
		return tool_callback(session, TOOL.format(name), args)


class TestPostWriter(FlowTestCase):

	def test_hook_syncs_the_agent_on_the_default_model(self):
		sync_agents()
		doc = frappe.get_doc("Flow Agent", agent.AGENT)
		self.assertEqual(
			(doc.model, doc.is_system_generated, doc.app), (self.model.name, 1, "frappe_social_media")
		)
		self.assertEqual(
			{row.tool for row in doc.tools},
			{
				f"frappe_social_media/{name}"
				for name in (
					"list_accounts",
					"get_brand_kit",
					"list_labels",
					"create_draft",
					"update_draft",
					"get_draft",
					"list_recent_posts",
					"remember",
					"ask_user",
					"list_media",
					"attach_media_to_draft",
					"remove_media_from_draft",
					"search_stock_photos",
					"add_stock_photos",
					"make_graphic",
					"edit_graphic",
					"get_graphic",
					"edit_photo",
					"edit_photos",
					"read_image_text",
					"rewrite_image",
					"next_open_time",
					"offer_schedule",
					"update_brand_kit",
					"set_brand_colors",
					"list_replies",
					"draft_reply",
				)
			}
			| {"frappe/load_skill"},
		)
		self.assertEqual(doc.max_iterations, 100)
		self.assertEqual(
			set(
				frappe.get_all(
					"Flow Tool",
					filters={"name": ["like", "frappe_social_media/%"], "requires_confirmation": 1},
					pluck="name",
				)
			),
			{"frappe_social_media/ask_user", "frappe_social_media/offer_schedule"},
		)

	def test_no_agent_without_a_model(self):
		self.model.db_set("enabled", 0)
		self.assertEqual(agent.agents(), [])

	def test_instructions_are_stable_for_prompt_caching(self):
		sync_agents()
		doc = frappe.get_doc("Flow Agent", agent.AGENT)
		first = doc.render_instructions()
		with patch("frappe.session", frappe._dict(user="Guest")):
			self.assertEqual(doc.render_instructions(), first)
		self.assertEqual(first, agent.instructions())
		self.assertIn("X 280", first)
		self.assertNotIn("{", first)


	def test_ai_prop_follows_flow(self):
		session = chat.start("Bread post", accounts=self.accounts)
		state = chat.state()
		self.assertEqual((state["enabled"], state["can_configure"], state["settings_url"]), (True, False, "/flow"))
		self.assertEqual(state["recent"][0]["id"], session)
		self.model.db_set("enabled", 0)
		clear_enabled_cache()
		self.assertEqual(
			chat.state(), {"enabled": False, "can_configure": True, "settings_url": "/flow", "recent": []}
		)
		frappe.set_user(self._manager(flow=False))
		try:
			self.assertEqual(chat.state()["can_configure"], False)
		finally:
			frappe.set_user("Administrator")

	def _manager(self, flow: bool) -> str:
		email = f"writer-{int(flow)}@example.com"
		if not frappe.db.exists("User", email):
			frappe.get_doc({"doctype": "User", "email": email, "first_name": "Writer"}).insert(
				ignore_permissions=True
			)
		user = frappe.get_doc("User", email)
		user.add_roles("Social Media Manager", *(["Flow User"] if flow else []))
		return email

	def test_start_opens_a_chat_with_the_composer_context(self):
		session = chat.start("Bread post", accounts=self.accounts, media=[])
		message = next(call[2] for call in self.daemon.calls if call[0] == "run")
		self.assertTrue(message.startswith(f"[accounts: {self.accounts[0]}, {self.accounts[1]}]\nBread post"))
		self.assertEqual(frappe.db.get_value("Flow Session", session, "agent"), agent.AGENT)

	def test_start_on_a_post_keeps_the_chat_on_it(self):
		post = models.create_post(self.accounts, [_original("Hi")])
		session = chat.start("Shorter", post=post.name)
		self.assertEqual(frappe.db.get_value("Social Post", post.name, "ai_session"), session)
		self.assertIn(
			f"[draft: {post.name}]", next(call[2] for call in self.daemon.calls if call[0] == "run")
		)


	def test_tools_write_drafts_only(self):
		session = self._session()
		listed = self.call(session, "list_accounts")["content"]
		self.assertIn(f"{self.accounts[0]} X", listed)
		self.assertIn("max 280", listed)

		saved = self.call(
			session,
			"create_draft",
			text="Fresh bread & more\n\nCome by",
			account_ids=self.accounts,
			versions=[{"account_id": self.accounts[1], "text": "Link in bio"}],
		)
		self.assertFalse(saved["is_error"], saved)
		post = chat.session_post(session)
		self.assertEqual(saved["content"].split(" ")[1], post)
		doc = frappe.get_doc("Social Post", post)
		self.assertEqual((doc.status, doc.scheduled_at, doc.ai_session), (models.DRAFT, None, session))
		original = frappe.parse_json(next(v for v in doc.versions if v.is_original).content)[0]["body"]
		self.assertEqual(original, "<div>Fresh bread &amp; more</div><div></div><div>Come by</div>")

		self.call(session, "update_draft", post_id=post, text="Warm bread")
		text = self.call(session, "get_draft", post_id=post)["content"]
		self.assertIn("Main: Warm bread", text)
		self.assertIn(f"Account {self.accounts[1]}: Link in bio", text)

		frappe.db.set_value("Social Post", post, "status", models.SCHEDULED)
		refused = self.call(session, "update_draft", post_id=post, text="x")
		self.assertTrue(refused["is_error"])

	def test_tools_check_the_owner_may_use_the_app(self):
		frappe.set_user(self._manager(flow=True))
		session = self._session()
		frappe.set_user("Administrator")
		frappe.get_doc("User", frappe.db.get_value("Flow Session", session, "owner")).remove_roles(
			"Social Media Manager"
		)
		result = self.call(session, "create_draft", text="Hi", account_ids=self.accounts)
		self.assertTrue(result["is_error"])
		self.assertFalse(frappe.db.exists("Social Post", {"ai_session": session}))

	def test_unknown_accounts_are_refused(self):
		result = self.call(self._session(), "create_draft", text="Hi", account_ids=[987654])
		self.assertTrue(result["is_error"])
		self.assertIn("987654", result["content"])


	def test_brand_kit_reads_back_whole_by_section(self):
		kit = frappe.get_doc(brand_kit.DOCTYPE)
		long_text = " ".join(f"word{i}" for i in range(300))
		kit.update({"business_name": "Acme", "what_you_do": long_text, "language": "British English"})
		kit.set("colors", [{"color_name": "Indigo", "hex": "4f46e5", "role": "Buttons"}])
		kit.save()

		voice = brand_kit.digest(["voice"])
		self.assertIn(f"What we do: {long_text}", voice)
		self.assertNotIn("LOOK", voice)
		self.assertIn("Indigo #4F46E5 (Buttons)", brand_kit.digest(["look"]))

		kit.reload()
		kit.business_name = "Acme Two"
		kit.save()
		self.assertIn("Business: Acme Two", brand_kit.digest())

	def test_remember_files_rules_by_category(self):
		kit = frappe.get_doc(brand_kit.DOCTYPE)
		kit.set("memory", [])
		kit.save()
		session = self._session()
		remember = lambda rule, category="Other": self.call(session, "remember", rule=rule, category=category)["content"]  # noqa: E731
		self.assertEqual(remember("Write imbra in lowercase, always.", "Spelling and words"), "Saved.")
		self.assertEqual(remember("write IMBRA in lowercase always!"), "Already known.")
		self.assertEqual(remember("No exclamation marks.", "Formatting"), "Saved.")
		self.assertEqual(remember("Use no exclamation marks in posts.", "Formatting"), "Updated the existing rule.")
		remember("x " * 400)
		rules = frappe.get_doc(brand_kit.DOCTYPE).memory
		self.assertEqual([r.fact for r in rules][1], "Use no exclamation marks in posts.")
		self.assertEqual((rules[-1].source, rules[-1].category), ("AI", "Other"))
		self.assertLessEqual(len(rules[-1].fact), brand_kit.FACT_LIMIT)
		memory = brand_kit.digest(["memory"])
		self.assertIn("Spelling and words:\n- Write imbra in lowercase, always.\nFormatting:", memory)
		self.assertIn("override your defaults", memory)

	def test_update_brand_kit_changes_text_fields_only(self):
		session = self._session()
		result = self.call(
			session, "update_brand_kit", section="voice", values={"tone": "Warm", "audience": "Parents"}
		)["content"]
		self.assertEqual(result, "Updated voice: tone, audience")
		kit = frappe.get_doc(brand_kit.DOCTYPE)
		self.assertEqual((kit.tone, kit.audience), ("Warm", "Parents"))
		self.assertTrue(self.call(session, "update_brand_kit", section="voice", values={"logo_primary": "1"})["is_error"])

	def test_style_notes_go_to_the_matching_writer(self):
		from frappe_social_media.ai import style

		kit = frappe.get_doc(brand_kit.DOCTYPE)
		kit.update({"business_name": "Acme", "post_style": "- Short lines\n\n- Two hashtags", "reply_style": "- Thank them by name"})
		kit.save()
		session = self._session()
		read = self.call(session, "get_brand_kit")["content"]
		self.assertIn("POST STYLE (how our posts read; follow it)\n- Short lines\n- Two hashtags", read)
		self.assertNotIn("REPLY STYLE", read)
		self.assertIn("REPLY STYLE", brand_kit.digest(["voice", "replies", "memory"]))
		kit.reload()
		kit.update({"post_style": "", "reply_style": ""})
		kit.save()
		self.assertNotIn("STYLE", self.call(session, "get_brand_kit")["content"])
		self.assertEqual(style.clean_note("```\n- One\n\n-  Two  \n```"), "- One\n- Two")

	def test_learning_a_style_is_one_run_whose_reply_becomes_the_note(self):
		from frappe_social_media.ai import style

		post = models.create_post(self.accounts, [_original("Fresh bread, 7am. #bakery")])
		post.db_set("status", models.PUBLISHED)
		started = style.learn("posts")
		self.assertEqual(started["status"], "learning")
		message = [c[2] for c in self.daemon.calls if c[0] == "run"][-1]
		self.assertIn("- Fresh bread, 7am. #bakery", message)
		run = frappe._dict(session=started["session"], status="Completed", output="- Short\n- One hashtag")
		style.on_complete(run)
		self.assertEqual(frappe.get_doc(brand_kit.DOCTYPE).post_style, "- Short\n- One hashtag")
		self.assertEqual(style.status("posts")["status"], "done")
		frappe.cache.delete_value(style.STATUS_KEY)

	def test_chat_changes_to_the_voice_can_be_undone(self):
		kit = frappe.get_doc(brand_kit.DOCTYPE)
		kit.update({"tone": "Plain", "ai_changes": None})
		kit.save()
		session = self._session()
		self.call(session, "update_brand_kit", section="voice", values={"tone": "Warm"})
		self.call(session, "update_brand_kit", section="voice", values={"tone": "Warmer"})
		self.assertEqual(brand_kit.ai_changes()["tone"]["previous"], "Plain")
		self.assertTrue(brand_kit.undo_change("tone"))
		kit.reload()
		self.assertEqual((kit.tone, brand_kit.ai_changes(kit)), ("Plain", {}))
		self.assertFalse(brand_kit.undo_change("tone"))

	def test_update_draft_narrows_the_accounts(self):
		session = self._session()
		post = self._post(session)
		self.call(session, "update_draft", post_id=post, account_ids=[self.accounts[0]])
		self.assertEqual([int(r.account) for r in frappe.get_doc("Social Post", post).accounts], [self.accounts[0]])
		self.assertTrue(self.call(session, "update_draft", post_id=post, account_ids=[])["is_error"])


	def _post(self, session: str) -> str:
		return self.call(session, "create_draft", text="Hi", account_ids=self.accounts)["content"].split(" ")[1]

	def test_ask_user_reads_the_answers_given_on_its_card(self):
		from frappe_social_media.ai.tools import answer_key, asked_questions

		session = self._session()
		questions = [{"question": "Who for?", "options": ["New", "Regulars"]}]
		key = answer_key(session, asked_questions(questions))
		frappe.cache.set_value(key, ["Regulars"])
		self.assertEqual(self.call(session, "ask_user", questions=questions)["content"], "Who for? → Regulars")
		self.assertIsNone(frappe.cache.get_value(key))
		frappe.cache.set_value(key, [""])
		self.assertIn("skipped", self.call(session, "ask_user", questions=questions)["content"])
		self.assertTrue(self.call(session, "ask_user", questions=questions)["is_error"])

	def test_offer_schedule_only_offers(self):
		from frappe_social_media.ai.tools import answer_key

		session = self._session()
		post = self._post(session)
		frappe.cache.set_value(answer_key(session, {"post_id": post, "time": "2030-01-01 12:00"}), ["Not now."])
		result = self.call(session, "offer_schedule", post_id=post, time="2030-01-01 12:00")
		self.assertEqual(result["content"], "Not now.")
		self.assertEqual(frappe.db.get_value("Social Post", post, ["status", "scheduled_at"]), (models.DRAFT, None))

	def test_next_open_time_skips_taken_hours(self):
		from frappe_social_media.ai.tools import open_slot

		session = self._session()
		first = open_slot()
		self.assertEqual(self.call(session, "next_open_time")["content"][:16], first.strftime("%Y-%m-%d %H:%M"))
		post = models.create_post(self.accounts, [_original("Hi")])
		models.set_scheduled(post, util.convert_time_to_utc(first.strftime("%Y-%m-%d %H:%M")))
		post.save(ignore_permissions=True)
		self.assertGreater(open_slot(), first)


	def test_labels_tag_drafts_by_name(self):
		from frappe_social_media.install import create_starter_labels

		create_starter_labels()
		session = self._session()
		listed = self.call(session, "list_labels")["content"]
		self.assertIn("Tip", listed)
		self.assertNotIn("\n", listed)

		saved = self.call(session, "create_draft", text="Knead slowly", account_ids=self.accounts, labels=["tip"])
		self.assertFalse(saved["is_error"], saved)
		post = saved["content"].split(" ")[1]
		names = lambda: sorted(
			frappe.db.get_value("Social Tag", row.tag, "tag_name") for row in frappe.get_doc("Social Post", post).tags
		)
		self.assertEqual(names(), ["Tip"])
		self.assertIn("labels: Tip", self.call(session, "get_draft", post_id=post)["content"])

		self.call(session, "update_draft", post_id=post, text="Knead slower")
		self.assertEqual(names(), ["Tip"])
		self.call(session, "update_draft", post_id=post, labels=["Event", "Promotion"])
		self.assertEqual(names(), ["Event", "Promotion"])
		refused = self.call(session, "update_draft", post_id=post, labels=["Nope"])
		self.assertTrue(refused["is_error"])
		self.assertIn("Unknown labels: Nope", refused["content"])


	def _media(self, name: str) -> str:
		return frappe.get_doc(
			{"doctype": "Social Media Asset", "media_name": name, "mime_type": "image/png", "path": f"test/{name}"}
		).insert(ignore_permissions=True).name

	def test_media_tools_change_all_versions_or_one_account(self):
		session = self._session()
		post = self._post(session)
		photos = [self._media("bread.png"), self._media("shop.png")]
		self.assertIn("bread.png", self.call(session, "list_media", query="bread")["content"])

		self.call(session, "attach_media_to_draft", post_id=post, media_ids=photos)
		self.call(session, "remove_media_from_draft", post_id=post, media_ids=[photos[0]], account_id=self.accounts[1])
		versions = {v.account_id: frappe.parse_json(v.content)[0]["media"] for v in frappe.get_doc("Social Post", post).versions}
		self.assertEqual([str(m) for m in versions[0]], [str(p) for p in photos])
		self.assertEqual([str(m) for m in versions[self.accounts[1]]], [str(photos[1])])


	def test_stock_photos_are_found_saved_and_put_on_the_draft(self):
		from frappe_social_media.core.controllers import media as media_controller

		session = self._session()
		post = self._post(session)
		with patch("frappe_social_media.core.services.ServiceManager.get", return_value=None):
			self.assertIn("not set up", self.call(session, "search_stock_photos", query="clinic")["content"])

		found = [{
			"id": "abc123", "alt_description": "nurse smiling at a patient", "user": {"name": "Ama"},
			"urls": {"regular": "https://images.unsplash.com/abc123"},
			"links": {"download_location": "https://api.unsplash.com/photos/abc123/download"},
		}]
		saved = self._media("nurse.jpg")
		with (
			patch("frappe_social_media.core.services.ServiceManager.get", return_value="key"),
			patch.object(media_controller, "search_unsplash", return_value=found),
			patch.object(media_controller, "download_media", return_value=b"jpg"),
			patch.object(media_controller, "save_media", return_value=frappe._dict(name=saved)) as save,
			patch.object(media_controller, "_download_action_stock") as ping,
		):
			listed = self.call(session, "search_stock_photos", query="clinic")["content"]
			self.assertEqual(listed, "abc123 · nurse smiling at a patient · by Ama")
			result = self.call(session, "add_stock_photos", photo_ids=["abc123", "gone"], post_id=post)["content"]
		self.assertEqual(save.call_args.args[1], "nurse smiling at a patient by Ama (Unsplash)")
		ping.assert_called_once()
		self.assertIn("Not saved: gone", result)
		media = frappe.parse_json(frappe.get_doc("Social Post", post).versions[0].content)[0]["media"]
		self.assertEqual([str(m) for m in media], [str(saved)])

	def test_chat_from_a_page_and_its_drafts(self):
		session = chat.start("Warmer tone", page="brand-kit")
		self.assertTrue(next(call[2] for call in self.daemon.calls if call[0] == "run").startswith("[page: brand kit]\n"))
		first = self._post(session)
		second = self._post(session)
		self.assertEqual(chat.drafts(session), [first, second])
		self.assertEqual(chat.recent()[0]["id"], session)


class TestPausedChat(FlowTestCase):

	def _paused_on(self, name: str, args: dict):
		from frappe.flow.tests.test_fake_daemon import call, row, turn

		pending = {"id": "c9", "name": TOOL.format(name), "args": args, "prompt": "?"}

		def answer(seq, run_id, message="hi"):
			if self.daemon.turns > 1:
				return turn(seq, run_id, message)
			return [
				row(seq, "run_started", run_id=run_id),
				row(seq + 1, "user_message", content=message),
				row(seq + 2, "assistant_message", content=[call("c9", pending["name"], **args)]),
				row(seq + 3, "approval_required", calls=[pending]),
				row(seq + 4, "run_ended", reason="paused"),
			]

		self.daemon.answer = answer
		session = chat.start("Bread post", accounts=self.accounts)
		frappe.get_doc("Flow Session", session).sync()
		self.assertTrue(frappe.db.exists("Flow Run", {"session": session, "status": "Paused"}))
		return session

	def _runs(self) -> list[str]:
		return [c[2] for c in self.daemon.calls if c[0] == "run"]

	def test_a_typed_message_answers_a_waiting_question(self):
		from frappe_social_media.ai.tools import answer_key, asked_questions

		questions = [{"question": "Who for?", "options": ["New", "Regulars"]}]
		session = self._paused_on("ask_user", {"questions": questions})
		result = chat.send(session, "Our regulars")
		self.assertEqual(result["notice"], chat.ANSWERED_NOTICE)
		self.assertEqual([c[2] for c in self.daemon.calls if c[0] == "resume"], [{"c9": "Approve"}])
		self.assertEqual(len(self._runs()), 1)
		self.assertEqual(frappe.cache.get_value(answer_key(session, asked_questions(questions))), ["Our regulars"])

	def test_a_typed_message_declines_a_schedule_offer_and_goes_on(self):
		from frappe_social_media.ai.tools import answer_key

		post = models.create_post(self.accounts, [_original("Hi")]).name
		offer = {"post_id": post, "time": "2030-01-01 12:00"}
		session = self._paused_on("offer_schedule", offer)
		result = chat.send(session, "Make it shorter")
		self.assertIsNone(result["notice"])
		self.assertTrue(result["run"])
		self.assertEqual([c[2] for c in self.daemon.calls if c[0] == "resume"], [{"c9": "Approve"}])
		self.assertEqual(frappe.cache.get_value(answer_key(session, offer)), ["Not now."])
		self.assertTrue(self._runs()[-1].endswith("Make it shorter"))
		self.assertFalse(frappe.db.exists("Flow Run", {"session": session, "status": "Paused"}))

	def test_a_stale_card_answer_is_refused_in_plain_words(self):
		session = chat.start("Bread post", accounts=self.accounts)
		with self.assertRaises(chat.ChatError) as caught:
			chat.answer(session, {"c9": {"approve": True}})
		self.assertNotIn("flow server", str(caught.exception))

	def test_try_again_works_after_a_failure(self):
		from frappe.flow.daemon.client import DaemonError

		session = chat.start("Bread post", accounts=self.accounts)
		real_run = self.daemon.run
		failures = iter([DaemonError(400, "model provider exploded")])

		def flaky(sid, message, **kwargs):
			for exc in failures:
				raise exc
			return real_run(sid, message, **kwargs)

		self.daemon.run = flaky
		errors = frappe.db.count("Error Log")
		with self.assertRaises(chat.ChatError) as caught:
			chat.send(session, "Shorter")
		self.assertEqual(str(caught.exception), chat.UNKNOWN_ERROR)
		self.assertNotIn("flow server", str(frappe.local.message_log))
		self.assertEqual(frappe.db.count("Error Log"), errors + 1)
		self.assertTrue(chat.send(session, "Shorter")["run"])

	def test_try_again_while_paused_drops_the_card_first(self):
		session = self._paused_on("ask_user", {"questions": [{"question": "Who?", "options": ["A", "B"]}]})
		chat.rewind(session, 0)
		names = [c[0] for c in self.daemon.calls]
		self.assertLess(names.index("cancel_pending"), names.index("rewind"))
		self.assertTrue(chat.send(session, "Bread post")["run"])

	def test_a_paused_409_reads_plainly(self):
		from frappe.flow.daemon.client import DaemonError

		self.assertEqual(
			chat.friendly_error(frappe.ValidationError(str(DaemonError(409, "run is paused for approval; resolve it with resume")))),
			chat.SERVER_ERRORS[0][1],
		)


def _original(text: str) -> dict:
	return {"account_id": 0, "is_original": True, "content": [{"body": f"<div>{text}</div>", "media": []}]}
