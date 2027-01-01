# Copyright (c) 2026, Abraham Kalungi
# License: AGPL-3.0. See license.txt

import re
from dataclasses import dataclass
from functools import cache

PREFIX = "social"
C = "frappe_social_media.core.controllers"


@dataclass(frozen=True)
class Route:
	name: str
	methods: tuple[str, ...]
	uri: str
	handler: str | None


def r(name, methods, uri, handler=None):
	methods = (methods,) if isinstance(methods, str) else tuple(methods)
	if "GET" in methods and "HEAD" not in methods:
		methods = (*methods, "HEAD")
	full = f"{PREFIX}/{uri}".rstrip("/") if uri else PREFIX
	return Route(f"social.{name}", methods, full, handler)


ROUTES: list[Route] = [
	Route("social.login", ("GET", "HEAD"), "login", None),
	Route("social.password.request", ("GET", "HEAD"), "login#forgot", None),
	r("logout", "POST", "logout", f"{C}.auth.logout"),
	r("refreshCsrfToken", "GET", "refresh-csrf-token", f"{C}.auth.refresh_csrf_token"),
	r("dashboard", "GET", "", f"{C}.home.index"),
	r("overview.posts", "GET", "overview/posts", f"{C}.home.posts"),
	r("overview.update", "POST", "overview/update", f"{C}.home.update"),
	r("ideas.index", "GET", "ideas", f"{C}.ideas.index"),
	r("ideas.update", "POST", "ideas/update", f"{C}.ideas.update"),
	r("ideas.store", "POST", "ideas", f"{C}.ideas.store"),
	r("ideas.draft", "POST", "ideas/{idea}/draft", f"{C}.ideas.draft"),
	r("ideas.status", "PUT", "ideas/{idea}/status", f"{C}.ideas.set_status"),
	r("analytics", "GET", "analytics/{account?}", f"{C}.analytics.index"),
	r("reports", "GET", "reports", f"{C}.analytics.reports"),
	r("tasks.index", "GET", "tasks", f"{C}.tasks.index"),
	r("tasks.create", "GET", "tasks/create", f"{C}.tasks.create"),
	r("tasks.store", "POST", "tasks", f"{C}.tasks.store"),
	r("tasks.try", "POST", "tasks/try", f"{C}.tasks.try_it"),
	r("tasks.preview", "GET", "tasks/preview/{token}", f"{C}.tasks.preview"),
	r("tasks.doctypes", "GET", "tasks/meta/doctypes", f"{C}.tasks.doctypes"),
	r("tasks.fields", "GET", "tasks/meta/fields/{doctype}", f"{C}.tasks.fields"),
	r("tasks.records", "GET", "tasks/meta/records/{doctype}", f"{C}.tasks.records"),
	r("tasks.show", "GET", "tasks/{task}", f"{C}.tasks.show"),
	r("tasks.edit", "GET", "tasks/{task}/edit", f"{C}.tasks.edit"),
	r("tasks.update", "PUT", "tasks/{task}", f"{C}.tasks.update"),
	r("tasks.delete", "DELETE", "tasks/{task}", f"{C}.tasks.destroy"),
	r("tasks.toggle", "POST", "tasks/{task}/toggle", f"{C}.tasks.toggle"),
	r("tasks.duplicate", "POST", "tasks/{task}/duplicate", f"{C}.tasks.duplicate"),
	r("tasks.run", "POST", "tasks/{task}/run", f"{C}.tasks.run_now"),
	r("tasks.token", "POST", "tasks/{task}/token", f"{C}.tasks.regenerate_token"),
	r("accounts.index", "GET", "accounts", f"{C}.accounts.index"),
	r("accounts.add", "POST", "accounts/add/{provider}", f"{C}.accounts.add"),
	r("accounts.update", "PUT", "accounts/update/{account}", f"{C}.accounts.update"),
	r("accounts.delete", "DELETE", "accounts/{account}", f"{C}.accounts.delete"),
	r("accounts.entities.index", "GET", "accounts/entities/{provider}", f"{C}.accounts.entities"),
	r("accounts.entities.store", "POST", "accounts/entities/{provider}", f"{C}.accounts.store_entities"),
	r("posts.index", "GET", "posts", f"{C}.posts.index"),
	r("posts.timeline", "GET", "posts/timeline", f"{C}.calendar.timeline"),
	r("posts.create", "GET", "posts/create/{schedule_at?}", f"{C}.posts.create"),
	r("posts.store", "POST", "posts/store", f"{C}.posts.store"),
	r("posts.edit", "GET", "posts/{post}", f"{C}.posts.edit"),
	r("posts.update", "PUT", "posts/{post}", f"{C}.posts.update"),
	r("posts.scheduledAt", "PATCH", "posts/{post}/scheduled-at", f"{C}.posts.update_scheduled_at"),
	r("posts.delete", "DELETE", "posts/{post}", f"{C}.posts.destroy"),
	r("posts.schedule", "POST", "posts/schedule/{post}", f"{C}.posts.schedule"),
	r("posts.duplicate", "POST", "posts/duplicate/{post}", f"{C}.posts.duplicate"),
	r("posts.multipleDelete", "DELETE", "posts", f"{C}.posts.multiple_delete"),
	r("ai.start", "POST", "ai/start", f"{C}.ai.start"),
	r("ai.sessionPost", "GET", "ai/sessions/{session}/post", f"{C}.ai.session_post"),
	r("ai.send", "POST", "ai/sessions/{session}/send", f"{C}.ai.send"),
	r("ai.answer", "POST", "ai/sessions/{session}/answer", f"{C}.ai.answer"),
	r("ai.rewind", "POST", "ai/sessions/{session}/rewind", f"{C}.ai.rewind"),
	r("ai.chats", "GET", "ai/chats", f"{C}.ai.chats"),
	r("ai.starters", "GET", "ai/starters", f"{C}.ai.starters"),
	r("ai.nextTime", "GET", "ai/next-time", f"{C}.ai.next_time"),
	r("ai.drafts", "GET", "ai/sessions/{session}/drafts", f"{C}.ai.drafts"),
	r("ai.duplicate", "POST", "ai/drafts/{post}/duplicate", f"{C}.ai.duplicate"),
	r("chats.index", "GET", "chats", f"{C}.ai.chats_page"),
	r("chats.show", "GET", "chats/{session}", f"{C}.ai.chat_page"),
	r("ai.deleteChat", "DELETE", "ai/sessions/{session}", f"{C}.ai.delete_chat"),
	r("ai.draft", "GET", "ai/drafts/{post}", f"{C}.ai.draft"),
	r("ai.media", "GET", "ai/media", f"{C}.ai.media"),
	r("ai.brandMedia", "GET", "ai/brand-media", f"{C}.ai.brand_media"),
	r("brandKit.index", "GET", "brand-kit", f"{C}.brand_kit.index"),
	r("brandKit.update", "PUT", "brand-kit", f"{C}.brand_kit.update"),
	r("brandKit.undo", "POST", "brand-kit/undo", f"{C}.brand_kit.undo"),
	r("brandKit.learn", "POST", "brand-kit/learn", f"{C}.brand_kit.learn"),
	r("brandKit.learnStatus", "GET", "brand-kit/learn/{channel}", f"{C}.brand_kit.learn_status"),
	r("brandKit.memory.store", "POST", "brand-kit/memory", f"{C}.brand_kit.store_fact"),
	r("brandKit.memory.update", "PUT", "brand-kit/memory/{fact}", f"{C}.brand_kit.update_fact"),
	r("brandKit.memory.delete", "DELETE", "brand-kit/memory/{fact}", f"{C}.brand_kit.destroy_fact"),
	r("replies.index", "GET", "replies", f"{C}.replies.index"),
	r("replies.update", "POST", "replies/update", f"{C}.replies.update"),
	r("replies.settings", "PUT", "replies/settings", f"{C}.replies.settings"),
	r("replies.post", "POST", "replies/{reply}/post", f"{C}.replies.post"),
	r("replies.save", "PUT", "replies/{reply}/draft", f"{C}.replies.save"),
	r("replies.skip", "POST", "replies/{reply}/skip", f"{C}.replies.skip"),
	r("replies.restore", "POST", "replies/{reply}/restore", f"{C}.replies.restore"),
	r("replies.redraft", "POST", "replies/{reply}/redraft", f"{C}.replies.redraft"),
	r("calendar", "GET", "calendar/{date?}/{type?}", f"{C}.calendar.index"),
	r("calendar.slots", "GET", "posting-times/slots", f"{C}.calendar.slots"),
	r("media.index", "GET", "media", f"{C}.media.index"),
	r("media.delete", "DELETE", "media", f"{C}.media.destroy"),
	r("media.fetchUploads", "GET", "media/fetch/uploaded", f"{C}.media.fetch_uploads"),
	r("media.fetchStock", "GET", "media/fetch/stock", f"{C}.media.fetch_stock"),
	r("media.fetchGifs", "GET", "media/fetch/gifs", f"{C}.media.fetch_gifs"),
	r("media.download", "POST", "media/download", f"{C}.media.download_external"),
	r("media.upload", "POST", "media/upload", f"{C}.media.upload"),
	r("media.update", "PUT", "media/{media}", f"{C}.media.update"),
	r("tags.index", "GET", "labels", f"{C}.tags.index"),
	r("tags.store", "POST", "tags", f"{C}.tags.store"),
	r("tags.update", "PUT", "tags/{tag}", f"{C}.tags.update"),
	r("tags.delete", "DELETE", "tags/{tag}", f"{C}.tags.destroy"),
	r("profile.index", "GET", "profile", f"{C}.profile.index"),
	r("profile.updateUser", "PUT", "profile/user", f"{C}.profile.update_user"),
	r("profile.updatePassword", "PUT", "profile/password", f"{C}.profile.update_password"),
	r("profile.updatePreferences", "PUT", "profile/preferences", f"{C}.profile.update_preferences"),
	r("profile.confirmPassword", "POST", "profile/confirm-password", f"{C}.profile.confirm_password"),
	r("profile.two-factor-auth.enable", "POST", "profile/two-factor-auth/enable", f"{C}.profile.two_factor_unsupported"),
	r("profile.two-factor-auth.confirm", "POST", "profile/two-factor-auth/confirm", f"{C}.profile.two_factor_unsupported"),
	r("profile.two-factor-auth.showRecoveryCodes", "GET", "profile/two-factor-auth/recovery-codes", f"{C}.profile.two_factor_unsupported"),
	r("profile.two-factor-auth.regenerateRecoveryCodes", "POST", "profile/two-factor-auth/regenerate-recovery-codes", f"{C}.profile.two_factor_unsupported"),
	r("profile.two-factor-auth.disable", "DELETE", "profile/two-factor-auth/disable", f"{C}.profile.two_factor_unsupported"),
	r("admin", "GET", "admin", f"{C}.services.admin"),
	r("settings.index", "GET", "admin/settings", f"{C}.settings.index"),
	r("settings.update", "PUT", "admin/settings", f"{C}.settings.update"),
	r("settings.postingTimes", "PUT", "admin/settings/posting-times", f"{C}.settings.update_posting_times"),
	r("services.index", "GET", "admin/services", f"{C}.services.index"),
	r("services.update", "PUT", "admin/services/{service}", f"{C}.services.update"),
	r("services.setup.index", "GET", "admin/services/setup", f"{C}.services.setup_info"),
	r("services.setup.check", "POST", "admin/services/setup/{app}/check", f"{C}.services.setup_check"),
	r("services.setup.store", "POST", "admin/services/setup/{app}", f"{C}.services.setup_store"),
	r("services.createMastodonApp", "POST", "admin/services/create-mastodon-app", f"{C}.services.create_mastodon_app"),
	r("services.createPixelfedApp", "POST", "admin/services/create-pixelfed-app", f"{C}.services.create_pixelfed_app"),
	r("services.generateBlueskyPrivateKey", "POST", "admin/services/generate-bluesky-private-key", f"{C}.services.generate_bluesky_private_key"),
	r("services.deleteMastodonService", "DELETE", "admin/services/delete-mastodon-service", f"{C}.services.delete_server_app"),
	r("services.recreateMastodonService", "POST", "admin/services/recreate-mastodon-service", f"{C}.services.recreate_server_app"),
	r("services.deletePixelfedService", "DELETE", "admin/services/delete-pixelfed-service", f"{C}.services.delete_server_app"),
	r("services.recreatePixelfedService", "POST", "admin/services/recreate-pixelfed-service", f"{C}.services.recreate_server_app"),
	r("system.status", "GET", "admin/system/status", f"{C}.system.status"),
	Route("social.blueskyOauth.clientMeta", ("GET", "HEAD"),
		"api/method/frappe_social_media.core.providers.bluesky_oauth.client_metadata", None),
	r("callbackSocialProvider", "GET", "callback/{provider}", f"{C}.accounts.callback"),
]


@cache
def _compiled():
	compiled = []
	for route in ROUTES:
		if not route.handler:
			continue
		pattern = re.escape(route.uri)
		pattern = re.sub(r"/\\\{(\w+)\\\?\\\}", r"(?:/(?P<\1>[^/]+))?", pattern)
		pattern = re.sub(r"\\\{(\w+)\\\}", r"(?P<\1>[^/]+)", pattern)
		compiled.append((route, re.compile(f"^/?{pattern}/?$")))
	return compiled


def match(method: str, path: str):
	from urllib.parse import unquote

	method = "GET" if method == "HEAD" else method
	for route, regex in _compiled():
		m = regex.match(path)
		if m and method in route.methods:
			return route, {k: unquote(v) for k, v in m.groupdict().items() if v is not None}
	return None, {}


def ziggy() -> dict:
	import frappe

	return {
		"url": frappe.utils.get_url(),
		"port": None,
		"defaults": {},
		"routes": {
			route.name: {"uri": route.uri, "methods": list(route.methods)}
			for route in ROUTES
		},
	}
