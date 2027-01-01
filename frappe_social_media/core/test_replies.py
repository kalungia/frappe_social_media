# Copyright (c) 2026, Abraham Kalungi
# License: AGPL-3.0. See license.txt

import json
from datetime import UTC, datetime, timedelta
from unittest.mock import patch

import frappe
from frappe.flow.daemon.client import DaemonClient
from frappe.flow.lib.model import clear_enabled_cache
from frappe.flow.lib.session import call_on_complete
from frappe.flow.tests.test_fake_daemon import FakeDaemon, row, text
from frappe.tests import IntegrationTestCase

from frappe_social_media.ai import replies as ai_replies
from frappe_social_media.ai.test_ai import delete_agent
from frappe_social_media.core import replies, util
from frappe_social_media.core.providers.base import due_for_recheck

NOW = datetime.now(UTC)


def iso(hours: float) -> str:
	return (NOW - timedelta(hours=hours)).isoformat().replace("+00:00", "Z")


class FakeResponse:
	def __init__(self, body=None, status=200, headers=None):
		self.body, self.status_code, self.headers = body, status, headers or {}
		self.ok = status < 400
		self.text = json.dumps(body)

	def json(self):
		if self.body is None:
			raise ValueError
		return self.body


class Network:

	def __init__(self, routes):
		self.routes, self.calls = routes, []

	def __call__(self, method, url, **kwargs):
		self.calls.append((method, url, kwargs))
		for (m, fragment), body in self.routes:
			if m == method and fragment in url:
				return body if isinstance(body, FakeResponse) else FakeResponse(body)
		return FakeResponse({"error": {"message": f"unexpected {method} {url}"}}, 404)

	def sent(self, method, fragment):
		return [kw for m, url, kw in self.calls if m == method and fragment in url]


class TestReplies(IntegrationTestCase):
	def tearDown(self):
		frappe.db.rollback()
		frappe.cache.delete_keys("social_media-")

	def account(self, provider, provider_id, username="us", data=None, token=None):
		return frappe.get_doc({
			"doctype": "Social Account", "uuid": util.new_uuid(), "account_name": f"Test {provider}",
			"username": username, "provider": provider, "provider_id": provider_id, "authorized": 1,
			"data": json.dumps(data or {}), "access_token": json.dumps(token or {"access_token": "t"}),
		}).insert(ignore_permissions=True)

	def fetch(self, account, http_path, network):
		with self.patched(http_path, network):
			return replies.fetch_account(frappe.db.get_value("Social Account", account.name, replies.ACCOUNT_FIELDS, as_dict=True))

	@staticmethod
	def patched(http_path, network):
		from contextlib import ExitStack

		stack = ExitStack()
		paths = {http_path}
		if http_path.endswith(("instagram.http", "threads.http")):
			paths |= {"frappe_social_media.core.providers.facebook.http",
				"frappe_social_media.core.providers.meta_containers.http"}
		for path in paths:
			stack.enter_context(patch(path, network))
		return stack

	def rows(self, account):
		return {r.comment_id: r for r in frappe.get_all(replies.DOCTYPE, filters={"account": account.name}, fields=["*"])}


	def facebook_posts(self):
		return {"data": [{
			"id": "p1_10", "message": "Our new menu is out", "created_time": iso(5).replace("Z", "+0000"),
			"permalink_url": "https://facebook.com/p1_10",
			"comments": {"data": [
				{"id": "c1", "message": "Looks great!", "created_time": iso(2), "from": {"id": "u1", "name": "Ann"}},
				{"id": "c2", "message": "Open on Sunday?", "created_time": iso(1), "from": {"id": "u2", "name": "Bo"},
					"comments": {"data": [{"id": "c3", "message": "Yes, 10 to 4", "from": {"id": "p1"}, "created_time": iso(0.5)}]}},
				{"id": "c4", "message": "Thanks all", "created_time": iso(1), "from": {"id": "p1", "name": "Us"}},
			]},
		}]}

	def test_facebook_fetch_dedupe_answered_and_post(self):
		account = self.account("facebook_page", "p1", token={"page_access_token": "pt"})
		post = frappe.get_doc({"doctype": "Social Post", "status": "Published",
			"accounts": [{"account": account.name, "provider_post_id": "p1_10"}]}).insert(ignore_permissions=True)
		network = Network([(("GET", "p1/posts"), self.facebook_posts())])
		new = self.fetch(account, "frappe_social_media.core.providers.facebook.http", network)

		rows = self.rows(account)
		self.assertEqual(set(rows), {"c1", "c2"})
		self.assertEqual(len(new), 1)
		self.assertEqual((rows["c1"].status, rows["c1"].post, rows["c1"].author_name), ("To answer", post.name, "Ann"))
		self.assertEqual((rows["c2"].status, rows["c2"].posted_reply), ("Answered", "Yes, 10 to 4"))
		self.assertEqual(network.sent("GET", "p1/posts")[0]["params"]["access_token"], "pt")
		self.assertTrue(frappe.db.get_value(replies.SYNC, str(account.name), "last_fetched_at"))

		self.assertEqual(self.fetch(account, "frappe_social_media.core.providers.facebook.http", network), [])
		self.assertEqual(len(self.rows(account)), 2)

		posting = Network([(("POST", "c1/comments"), {"id": "c1_r"})])
		with patch("frappe_social_media.core.providers.facebook.http", posting):
			result = replies.post_reply(rows["c1"].name, "Thank you, Ann!")
		self.assertTrue(result["ok"])
		self.assertEqual(posting.sent("POST", "c1/comments")[0]["data"]["message"], "Thank you, Ann!")
		stored = frappe.get_doc(replies.DOCTYPE, rows["c1"].name)
		self.assertEqual((stored.status, stored.posted_reply, stored.posted_reply_id), ("Answered", "Thank you, Ann!", "c1_r"))

	def test_facebook_missing_permission_asks_to_reconnect(self):
		account = self.account("facebook_page", "p1", token={"page_access_token": "pt"})
		network = Network([(("GET", "p1/posts"), FakeResponse({"error": {"code": 10, "message": "Requires pages_read_user_content"}}, 403))])
		self.fetch(account, "frappe_social_media.core.providers.facebook.http", network)
		sync = frappe.get_doc(replies.SYNC, str(account.name))
		self.assertTrue(sync.needs_reconnect)
		self.assertIn("Reconnect", replies.status_info()["notices"][-1]["message"])

	def test_posting_error_is_kept_in_plain_words(self):
		account = self.account("facebook_page", "p1", token={"page_access_token": "pt"})
		self.fetch(account, "frappe_social_media.core.providers.facebook.http", Network([(("GET", "p1/posts"), self.facebook_posts())]))
		name = self.rows(account)["c1"].name
		failing = Network([(("POST", "c1/comments"), FakeResponse({"error": {"code": 100, "message": "The comment was deleted"}}, 400))])
		with patch("frappe_social_media.core.providers.facebook.http", failing):
			result = replies.post_reply(name, "Hi")
		self.assertEqual(result, {"ok": False, "error": "The comment was deleted"})
		self.assertEqual(frappe.db.get_value(replies.DOCTYPE, name, ["status", "error"]), ("To answer", "The comment was deleted"))


	def test_instagram(self):
		account = self.account("instagram", "ig1", username="ourshop", data={"login": "instagram"})
		media = {"data": [{"id": "m1", "caption": "Spring drop", "timestamp": iso(10), "permalink": "https://ig/m1",
			"comments": {"data": [
				{"id": "k1", "text": "Price?", "timestamp": iso(3), "username": "zoe", "from": {"id": "z"}},
				{"id": "k2", "text": "Love", "timestamp": iso(2), "username": "max", "from": {"id": "x"},
					"replies": {"data": [{"id": "k3", "text": "Thanks Max", "username": "ourshop", "from": {"id": "ig1"}}]}},
			]}}]}
		self.fetch(account, "frappe_social_media.core.providers.instagram.http", Network([(("GET", "ig1/media"), media)]))
		rows = self.rows(account)
		self.assertEqual((rows["k1"].status, rows["k2"].status), ("To answer", "Answered"))
		posting = Network([(("POST", "k1/replies"), {"id": "k9"})])
		with self.patched("frappe_social_media.core.providers.instagram.http", posting):
			self.assertTrue(replies.post_reply(rows["k1"].name, "It's 25 €")["ok"])
		self.assertEqual(posting.sent("POST", "k1/replies")[0]["data"]["message"], "It's 25 €")


	def test_threads(self):
		account = self.account("threads", "th1", username="ourshop")
		conversation = {"data": [
			{"id": "t1", "text": "Nice", "username": "amy", "timestamp": iso(2), "replied_to": {"id": "tp"}},
			{"id": "t2", "text": "Thanks!", "username": "ourshop", "timestamp": iso(1), "replied_to": {"id": "t1"},
				"is_reply_owned_by_me": True},
			{"id": "t3", "text": "And again?", "username": "amy", "timestamp": iso(0.5), "replied_to": {"id": "t2"}},
			{"id": "t4", "text": "side chat", "username": "bob", "timestamp": iso(0.5), "replied_to": {"id": "t1"}},
		]}
		network = Network([
			(("GET", "th1/threads"), {"data": [{"id": "tp", "text": "Hello", "timestamp": iso(4)}]}),
			(("GET", "tp/conversation"), conversation),
			(("POST", "th1/threads_publish"), {"id": "pub1"}),
			(("POST", "th1/threads"), {"id": "cont1"}),
		])
		self.fetch(account, "frappe_social_media.core.providers.threads.http", network)
		rows = self.rows(account)
		self.assertEqual(set(rows), {"t1", "t3"})
		self.assertEqual((rows["t1"].status, rows["t3"].status, rows["t3"].parent_comment_id), ("Answered", "To answer", "t2"))
		with self.patched("frappe_social_media.core.providers.threads.http", network):
			self.assertTrue(replies.post_reply(rows["t3"].name, "Any time")["ok"])
		container = network.sent("POST", "th1/threads")[0]["data"]
		self.assertEqual((container["reply_to_id"], container["media_type"]), ("t3", "TEXT"))
		self.assertEqual(frappe.db.get_value(replies.DOCTYPE, rows["t3"].name, "posted_reply_id"), "pub1")


	def mastodon_network(self):
		def status(id, parent, account, content, hours):
			return {"id": id, "in_reply_to_id": parent, "content": f"<p>{content}</p>", "created_at": iso(hours),
				"visibility": "public", "account": {"id": account, "acct": f"{account}@social.example",
				"display_name": account.title(), "avatar": f"https://a/{account}.png"}}
		return Network([
			(("GET", "accounts/me1/statuses"), [{"id": "s1", "content": "<p>Launch day</p>", "created_at": iso(30),
				"replies_count": 3, "url": "https://m/s1"}]),
			(("GET", "statuses/s1/context"), {"ancestors": [], "descendants": [
				status("d1", "s1", "kim", "Congrats!", 20),
				status("d2", "d1", "me1", "Thank you", 19),
				status("d3", "s1", "lee", "Where to buy?", 2),
			]}),
			(("POST", "statuses"), {"id": "d9"}),
		])

	def test_mastodon_and_pixelfed(self):
		for provider in ("mastodon", "pixelfed"):
			account = self.account(provider, "me1", data={"server": "social.example"})
			network = self.mastodon_network()
			self.fetch(account, "frappe_social_media.core.providers.mastodon.http", network)
			rows = self.rows(account)
			self.assertEqual({k: r.status for k, r in rows.items()}, {"d1": "Answered", "d3": "To answer"}, provider)
			self.assertEqual((rows["d3"].comment_text, rows["d3"].author_handle), ("Where to buy?", "lee@social.example"))
			with patch("frappe_social_media.core.providers.mastodon.http", network):
				self.assertTrue(replies.post_reply(rows["d3"].name, "At our shop")["ok"])
			sent = network.sent("POST", "statuses")[0]["json"]
			self.assertEqual((sent["status"], sent["in_reply_to_id"]), ("@lee@social.example At our shop", "d3"))

			state = frappe.parse_json(frappe.db.get_value(replies.SYNC, str(account.name), "state"))
			self.assertEqual(state["counts"], {"s1": 3})


	def test_bluesky(self):
		account = self.account("bluesky", "did:plc:us", username="us.bsky.social")
		post_uri = "at://did:plc:us/app.bsky.feed.post/p1"

		def node(uri, did, text, hours, parent, replies_=()):
			return {"post": {"uri": uri, "cid": f"cid-{uri[-2:]}", "author": {"did": did, "handle": f"{did[8:]}.bsky.social",
				"displayName": did[8:].title()}, "record": {"text": text, "createdAt": iso(hours),
				"reply": {"parent": {"uri": parent}}}}, "replies": list(replies_)}

		thread = {"thread": {"post": {"uri": post_uri}, "replies": [
			node("at://x/r1", "did:plc:ann", "So good", 3, post_uri, [node("at://x/r2", "did:plc:us", "Thanks Ann", 2, "at://x/r1")]),
			node("at://x/r3", "did:plc:ben", "Is it vegan?", 1, post_uri),
		]}}
		calls = []

		def xrpc(self_, method, nsid, **kwargs):
			calls.append((method, nsid, kwargs))
			if nsid == "app.bsky.feed.getAuthorFeed":
				return FakeResponse({"feed": [{"post": {"uri": post_uri, "cid": "cid-root", "replyCount": 2,
					"author": {"handle": "us.bsky.social"}, "record": {"text": "Lunch", "createdAt": iso(6)}}}]})
			if nsid == "app.bsky.feed.getPostThread":
				return FakeResponse(thread)
			return FakeResponse({"uri": "at://did:plc:us/app.bsky.feed.post/r9", "cid": "c9"})

		with patch("frappe_social_media.core.providers.bluesky.BlueskyProvider.xrpc", xrpc):
			replies.fetch_account(frappe.db.get_value("Social Account", account.name, replies.ACCOUNT_FIELDS, as_dict=True))
			rows = self.rows(account)
			self.assertEqual({k: r.status for k, r in rows.items()}, {"at://x/r1": "Answered", "at://x/r3": "To answer"})
			self.assertTrue(replies.post_reply(rows["at://x/r3"].name, "Yes, fully vegan")["ok"])
		record = calls[-1][2]["json"]["record"]
		self.assertEqual(record["reply"], {"root": {"uri": post_uri, "cid": "cid-root"},
			"parent": {"uri": "at://x/r3", "cid": "cid-r3"}})


	def test_youtube(self):
		account = self.account("youtube", "UCus", token={"access_token": "g", "scope": "https://www.googleapis.com/auth/youtube.upload"})
		network = Network([
			(("GET", "youtube/v3/channels"), {"items": [{"contentDetails": {"relatedPlaylists": {"uploads": "UUus"}}}]}),
			(("GET", "playlistItems"), {"items": [
				{"snippet": {"title": "How we bake"}, "contentDetails": {"videoId": "v1", "videoPublishedAt": iso(48)}},
				{"snippet": {"title": "Old"}, "contentDetails": {"videoId": "v0", "videoPublishedAt": iso(24 * 40)}},
			]}),
			(("GET", "commentThreads"), {"items": [
				{"id": "y1", "snippet": {"topLevelComment": {"id": "y1", "snippet": {"authorDisplayName": "@cara",
					"authorChannelId": {"value": "UCcara"}, "textOriginal": "Recipe please", "publishedAt": iso(5)}}}},
				{"id": "y2", "snippet": {"topLevelComment": {"id": "y2", "snippet": {"authorDisplayName": "@dan",
					"authorChannelId": {"value": "UCdan"}, "textOriginal": "Yum", "publishedAt": iso(6)}}},
					"replies": {"comments": [{"id": "y2.r", "snippet": {"authorChannelId": {"value": "UCus"}, "textOriginal": "Thanks!"}}]}},
			]}),
			(("POST", "youtube/v3/comments"), {"id": "y1.ours"}),
		])
		self.fetch(account, "frappe_social_media.core.providers.oauth2.http", network)
		rows = self.rows(account)
		self.assertEqual({k: r.status for k, r in rows.items()}, {"y1": "To answer", "y2": "Answered"})
		self.assertEqual(rows["y1"].post_text, "How we bake")
		self.assertEqual(len(network.sent("GET", "commentThreads")), 1)
		self.assertTrue(frappe.db.get_value(replies.SYNC, str(account.name), "needs_reconnect"))
		with patch("frappe_social_media.core.providers.oauth2.http", network):
			self.assertTrue(replies.post_reply(rows["y1"].name, "Coming soon!")["ok"])
		self.assertEqual(network.sent("POST", "youtube/v3/comments")[0]["json"]["snippet"],
			{"parentId": "y1", "textOriginal": "Coming soon!"})

	def test_google_business_reviews(self):
		account = self.account("gbp", "loc1", data={"account": "accounts/9"})
		review = "accounts/9/locations/loc1/reviews/r1"
		network = Network([
			(("GET", "locations/loc1/reviews"), {"reviews": [
				{"name": review, "reviewer": {"displayName": "Eve"}, "starRating": "FOUR", "comment": "Nice staff",
					"createTime": iso(3)},
				{"name": f"{review}x", "reviewer": {"displayName": "Gus"}, "starRating": "FIVE", "createTime": iso(4),
					"reviewReply": {"comment": "Thank you Gus", "updateTime": iso(1)}},
			]}),
			(("PUT", "reviews/r1/reply"), {"comment": "Thanks Eve"}),
		])
		self.fetch(account, "frappe_social_media.core.providers.oauth2.http", network)
		rows = self.rows(account)
		self.assertEqual((rows[review].status, rows[f"{review}x"].status), ("To answer", "Answered"))
		self.assertEqual(rows[f"{review}x"].comment_text, "5-star rating, no text.")
		with patch("frappe_social_media.core.providers.oauth2.http", network):
			self.assertTrue(replies.post_reply(rows[review].name, "Thanks Eve")["ok"])
		self.assertEqual(network.sent("PUT", "reviews/r1/reply")[0]["json"], {"comment": "Thanks Eve"})


	def test_unsupported_networks_say_so_and_are_not_fetched(self):
		self.account("twitter", "x1")
		info = replies.status_info()
		self.assertIn("Replies from X aren't available", {u["provider"]: u["message"] for u in info["unavailable"]}["twitter"])
		with patch("frappe_social_media.core.replies.fetch_account") as fetch:
			replies.fetch_accounts([frappe.db.get_value("Social Account", {"provider": "twitter", "provider_id": "x1"})])
		fetch.assert_not_called()

	def test_skip_restore_and_page_groups(self):
		account = self.account("facebook_page", "p1", token={"page_access_token": "pt"})
		self.fetch(account, "frappe_social_media.core.providers.facebook.http", Network([(("GET", "p1/posts"), self.facebook_posts())]))
		name = self.rows(account)["c1"].name
		groups = replies.groups("7d", "To answer")
		mine = next(g for g in groups if g["account"]["id"] == account.name)
		self.assertEqual((mine["text"], [r["text"] for r in mine["replies"]]), ("Our new menu is out", ["Looks great!"]))
		replies.set_status(name, replies.SKIPPED)
		self.assertEqual(replies.counts("7d")["skipped"] >= 1, True)
		replies.set_status(name, replies.TO_ANSWER)
		self.assertEqual(frappe.db.get_value(replies.DOCTYPE, name, "status"), "To answer")

	def test_recheck_throttles_old_posts(self):
		state, now = {}, NOW.timestamp()
		self.assertTrue(due_for_recheck(state, "a", iso(24 * 10), now, 2))
		self.assertFalse(due_for_recheck(state, "a", iso(24 * 10), now + 60, 2))
		self.assertTrue(due_for_recheck(state, "a", iso(24 * 10), now + 120, 3))
		self.assertTrue(due_for_recheck(state, "b", iso(2), now, None))
		self.assertFalse(due_for_recheck(state, "c", iso(2), now, 0))


class TestReplyDrafts(IntegrationTestCase):

	def setUp(self):
		self.enterContext(patch.dict(frappe.local.conf, {"flow_server_secret": "site-token"}))
		self.enterContext(patch("frappe.flow.lib.model.resolve_provider_credentials", return_value={}))
		self.daemon = FakeDaemon(answer=self.answer)
		self.enterContext(patch.object(DaemonClient, "for_site", return_value=self.daemon))
		frappe.db.set_value("Flow Model", {"embedding": 0}, "enabled", 0)
		delete_agent(ai_replies.AGENT)
		frappe.get_doc({"doctype": "Flow Model", "title": "Reply Test Model", "model_id": "openai/gpt-4o-mini",
			"api_key": "sk-test", "enabled": 1}).insert()
		clear_enabled_cache()
		self.account = frappe.get_doc({"doctype": "Social Account", "uuid": util.new_uuid(), "account_name": "Shop",
			"provider": "facebook_page", "provider_id": util.new_uuid(), "authorized": 1, "data": "{}"}).insert(ignore_permissions=True)

	def tearDown(self):
		frappe.db.rollback()
		clear_enabled_cache()

	def answer(self, seq, run_id, message):
		ids = ai_replies.batch_ids(message)
		reply = [{"id": ids[0], "reply": "Thanks so much!", "skip": False},
			*[{"id": i, "reply": "", "skip": True, "reason": "spam link"} for i in ids[1:2]]]
		return [
			row(seq, "run_started", run_id=run_id),
			row(seq + 1, "user_message", content=message),
			row(seq + 2, "assistant_message", content=text("```json\n" + json.dumps(reply) + "\n```")),
			row(seq + 3, "usage", input_tokens=300, output_tokens=40),
			row(seq + 4, "run_ended", reason="done"),
		]

	def reply(self, comment, i):
		return frappe.get_doc({"doctype": replies.DOCTYPE, "account": self.account.name, "provider": "facebook_page",
			"comment_id": f"cm{i}", "comment_text": comment, "author_name": "Ann", "post_text": "New menu",
			"commented_at": util.utc_now().replace(tzinfo=None), "status": "To answer"}).insert(ignore_permissions=True).name

	def test_one_run_drafts_a_batch(self):
		names = [self.reply("Love it", 1), self.reply("cheap pills http://x", 2), self.reply("When open?", 3)]
		with patch.object(ai_replies, "is_enabled", return_value=True):
			ai_replies.draft_job(names)
		runs = [c for c in self.daemon.calls if c[0] == "run"]
		self.assertEqual(len(runs), 1)
		self.assertIn("Brand notes:", runs[0][2])
		session = frappe.get_doc("Flow Session", runs[0][1])
		session.sync()
		call_on_complete(session)
		rows = {n: frappe.db.get_value(replies.DOCTYPE, n, ["draft_status", "drafted_reply", "suggest_skip", "skip_reason"], as_dict=True)
			for n in names}
		order = ai_replies.batch_ids(runs[0][2])
		self.assertEqual((rows[order[0]].draft_status, rows[order[0]].drafted_reply), ("Drafted", "Thanks so much!"))
		self.assertEqual((rows[order[1]].suggest_skip, rows[order[1]].skip_reason), (1, "spam link"))
		self.assertEqual(rows[order[2]].draft_status, "Failed")
		self.assertEqual(frappe.get_doc("Flow Agent", ai_replies.AGENT).tools, [])

	def test_redraft_sends_the_previous_answer_and_the_change(self):
		name = self.reply("Love it", 1)
		frappe.db.set_value(replies.DOCTYPE, name, "drafted_reply", "Thanks.")
		with patch.object(ai_replies, "is_enabled", return_value=True):
			ai_replies.draft_job([name], "friendlier")
		message = next(c for c in self.daemon.calls if c[0] == "run")[2]
		item = json.loads(next(line for line in message.splitlines() if line.startswith("{")))
		self.assertEqual((item["previous"], item["change"]), ("Thanks.", "friendlier"))

	def test_chat_tools_draft_but_never_post(self):
		name = self.reply("Love it", 1)
		self.assertIn(name, ai_replies.list_replies.func(ctx=None))
		self.assertIn("Draft saved", ai_replies.draft_reply.func(name, "Thank you!", ctx=None))
		self.assertEqual(frappe.db.get_value(replies.DOCTYPE, name, ["drafted_reply", "status"]), ("Thank you!", "To answer"))
