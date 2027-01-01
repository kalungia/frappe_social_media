# Copyright (c) 2026, Abraham Kalungi
# License: AGPL-3.0. See license.txt

import frappe
from frappe.utils import cint

from frappe_social_media.core import util
from frappe_social_media.inertia import abort

DRAFT, SCHEDULED, PUBLISHED, FAILED = "Draft", "Scheduled", "Published", "Failed"
PENDING, PROCESSING, PROCESSED = "Pending", "Processing", "Processed"


def name_by_uuid(doctype: str, uuid: str) -> str:
	name = frappe.db.get_value(doctype, {"uuid": uuid}, "name")
	if not name:
		abort(404, "Not Found")
	return name


def get_post(uuid: str):
	if not uuid or not frappe.db.exists("Social Post", uuid):
		abort(404, "Not Found")
	return frappe.get_doc("Social Post", uuid)


def is_in_history(post) -> bool:
	return post.status in (PUBLISHED, FAILED)


def is_schedule_processing(post) -> bool:
	return post.schedule_status == PROCESSING


def set_draft(post):
	post.status = DRAFT
	post.schedule_status = PENDING


def set_scheduled(post, datetime=None, status=SCHEDULED):
	post.scheduled_at = datetime
	if status:
		post.status = status


def can_schedule(post) -> bool:
	scheduled = util.as_utc(post.scheduled_at)
	return bool(scheduled and scheduled > util.utc_now() and post.accounts)


def set_accounts(post, account_ids):
	existing = {cint(row.account): row for row in post.accounts}
	post.set("accounts", [])
	for account_id in account_ids or []:
		row = existing.get(cint(account_id))
		post.append("accounts", {
			"account": cint(account_id),
			"provider_post_id": row.provider_post_id if row else None,
			"data": row.data if row else None,
			"errors": row.errors if row else None,
		})


def set_tags(post, tag_ids):
	post.set("tags", [{"tag": cint(t)} for t in tag_ids or []])


def set_versions(post, versions):
	post.set("versions", [])
	for version in versions or []:
		content = []
		for item in version.get("content") or []:
			content.append({
				"body": item.get("body") or "",
				"media": [str(m) for m in item.get("media") or []],
				**({k: v for k, v in item.items() if k not in ("body", "media", "options")}),
			})
		options = version.get("options")
		if content and isinstance(options, dict) and options:
			content[0]["options"] = options
		post.append("versions", {
			"account_id": cint(version.get("account_id")),
			"is_original": 1 if version.get("is_original") else 0,
			"content": frappe.as_json(content),
		})


def editable_errors(post) -> dict:
	errors = {}
	if is_in_history(post):
		errors["in_history"] = "in_history"
	if is_schedule_processing(post):
		errors["publishing"] = "publishing"
	return errors


def create_post(accounts, versions, tags=None, scheduled_at=None, ai_session=None):
	post = frappe.new_doc("Social Post")
	post.status = DRAFT
	post.scheduled_at = scheduled_at
	post.ai_session = ai_session
	set_accounts(post, accounts)
	set_tags(post, tags or [])
	set_versions(post, versions)
	post.insert(ignore_permissions=True)
	return post


def update_post(post, accounts, versions, tags=None, scheduled_at=None):
	if not accounts or not scheduled_at:
		set_draft(post)
	set_accounts(post, accounts)
	if tags is not None:
		set_tags(post, tags)
	set_versions(post, versions)
	set_scheduled(post, scheduled_at, status=None)
	post.save(ignore_permissions=True)
	return post


def refetch():
	frappe.publish_realtime("social_media_refetch", {}, after_commit=True)
