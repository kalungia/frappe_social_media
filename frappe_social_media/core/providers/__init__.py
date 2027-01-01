# Copyright (c) 2026, Abraham Kalungi
# License: AGPL-3.0. See license.txt

import frappe

PROVIDERS = {
	"twitter": "frappe_social_media.core.providers.twitter.TwitterProvider",
	"facebook_page": "frappe_social_media.core.providers.facebook.FacebookPageProvider",
	"mastodon": "frappe_social_media.core.providers.mastodon.MastodonProvider",
	"pixelfed": "frappe_social_media.core.providers.pixelfed.PixelfedProvider",
	"bluesky": "frappe_social_media.core.providers.bluesky.BlueskyProvider",
	"instagram": "frappe_social_media.core.providers.instagram.InstagramProvider",
	"threads": "frappe_social_media.core.providers.threads.ThreadsProvider",
	"linkedin": "frappe_social_media.core.providers.linkedin.LinkedinProvider",
	"linkedin_page": "frappe_social_media.core.providers.linkedin.LinkedinPageProvider",
	"tiktok": "frappe_social_media.core.providers.tiktok.TiktokProvider",
	"youtube": "frappe_social_media.core.providers.google.YoutubeProvider",
	"gbp": "frappe_social_media.core.providers.google.GoogleBusinessProvider",
}


def get_provider_class(provider: str):
	path = PROVIDERS.get(provider)
	return frappe.get_attr(path) if path else None


def providers() -> dict:
	return {key: get_provider_class(key) for key in PROVIDERS}
