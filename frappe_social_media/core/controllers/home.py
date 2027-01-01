# Copyright (c) 2026, Abraham Kalungi
# License: AGPL-3.0. See license.txt

import frappe
from frappe.utils import cint

from frappe_social_media.core import overview, widgets
from frappe_social_media.core.resources import all_accounts
from frappe_social_media.inertia import Json, Page, defer, optional


def _rescue(fn):

	def wrapped():
		try:
			return fn()
		except Exception:
			frappe.log_error(title="Social Media dashboard widget failed")
			return None

	return wrapped


def _posts_args(request) -> dict:
	return {
		"query": str(request.input("query", "") or "")[:200],
		"sort": request.input("sort", "recent"),
		"network": str(request.input("network", "") or ""),
		"limit": min(max(cint(request.input("limit", overview.POSTS_LIMIT)), 1), 50),
	}


def index(request):
	requested = request.input("runway_accounts", []) or []
	requested = [cint(a) for a in (requested if isinstance(requested, list) else [requested])]
	runway_ids = (
		frappe.get_all("Social Account", filters={"name": ["in", requested]}, pluck="name") if requested else []
	)
	props = {
		"overview": defer(_rescue(overview.overview), "overview"),
		"posts": defer(_rescue(lambda: overview.posts(**_posts_args(request))), "posts"),
		"updating": overview.is_updating(),
		"attention": defer(_rescue(widgets.attention_items)),
		"timeline": defer(_rescue(widgets.schedule_timeline), "planning"),
		"runway": defer(_rescue(lambda: widgets.content_runway([cint(a) for a in runway_ids])), "planning"),
		"consistency": defer(_rescue(widgets.consistency), "insights"),
		"accounts": optional(lambda: all_accounts("asc")),
	}
	return Page("Home", props)


def posts(request):
	return Json(overview.posts(**_posts_args(request)))


def update(request):
	overview.update()
	return Json({"updating": True})
