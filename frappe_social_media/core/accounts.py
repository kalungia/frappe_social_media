# Copyright (c) 2026, Abraham Kalungi
# License: AGPL-3.0. See license.txt

import os
from urllib.parse import urlparse

import frappe
from frappe.utils import cint
from frappe.utils.password import get_decrypted_password

from frappe_social_media.core import util

DOCTYPE = "Social Account"

ACCOUNT_RECORDS = (
	"Social Imported Post", "Social Account Metric", "Social Account Audience", "Social Facebook Insight",
	"Social Account Views",
)


def stored_access_token(account_id) -> dict | None:
	if not account_id or not frappe.db.exists(DOCTYPE, cint(account_id)):
		return None
	raw = get_decrypted_password(DOCTYPE, cint(account_id), "access_token", raise_exception=False)
	if not raw:
		return {}
	token = frappe.parse_json(raw)
	return token if isinstance(token, dict) else {}


def update_access_token(account_id, token: dict):
	if not frappe.db.exists(DOCTYPE, cint(account_id)):
		return
	doc = frappe.get_doc(DOCTYPE, cint(account_id))
	doc.access_token = frappe.as_json(token)
	doc.save(ignore_permissions=True)
	frappe.db.commit()  # nosemgrep


def set_unauthorized(account_id, dispatch_event: bool = True):
	frappe.db.set_value(DOCTYPE, cint(account_id), "authorized", 0)
	if dispatch_event:
		_send_unauthorized_notification(cint(account_id))


def _send_unauthorized_notification(account_id):
	from frappe_social_media.core.providers import get_provider_class
	from frappe_social_media.core.settings import Settings
	from frappe_social_media.inertia.routes import PREFIX

	admin_email = Settings.get("admin_email")
	if not admin_email:
		return
	account = frappe.db.get_value(DOCTYPE, account_id, ["account_name", "provider"], as_dict=True)
	if not account:
		return
	provider_class = get_provider_class(account.provider)
	provider_name = provider_class.name() if provider_class else account.provider
	url = frappe.utils.get_url(f"/{PREFIX}/accounts")
	name = frappe.utils.escape_html(account.account_name)
	message = (
		f"<p>It's looks like we've lost connection to your {name} ({provider_name}) account.</p>"
		"<p>While the connection is lost, Frappe Social Media cannot publish posts or provide analytics "
		"for this account. Please, reconnect your account as soon as possible!</p>"
		"<p>To reconnect your account, click the button below and then click the \"Add account\" button.</p>"
		f'<p><a href="{url}">Accounts</a></p>'
	)
	try:
		frappe.sendmail(recipients=[admin_email], subject="We’ve Lost Connection - Action Required", message=message)
	except Exception:
		frappe.log_error(title="Social Media: account unauthorized mail")


def update_or_create_account(provider_name: str, account: dict, access_token: dict) -> str:
	name = frappe.db.get_value(DOCTYPE, {"provider": provider_name, "provider_id": str(account["id"])}, "name")
	doc = frappe.get_doc(DOCTYPE, name) if name else frappe.new_doc(DOCTYPE)
	created = not name
	old_media = _json(doc.media) if name else None

	if created:
		doc.uuid = util.new_uuid()
		doc.provider = provider_name
		doc.provider_id = str(account["id"])
	doc.account_name = account.get("name") or account.get("username") or str(account["id"])
	doc.username = account.get("username") or None
	new_media = _store_avatar(account.get("image"), provider_name)
	doc.media = frappe.as_json(new_media) if new_media else None
	doc.data = frappe.as_json(account["data"]) if account.get("data") is not None else None
	doc.authorized = 1
	doc.access_token = frappe.as_json(access_token or {})
	if created:
		doc.insert(ignore_permissions=True)
	else:
		doc.save(ignore_permissions=True)

	if old_media and old_media != new_media:
		delete_media_file(old_media)

	if created:
		_account_added(doc.name)
	return doc.name


def _json(value):
	if not value:
		return None
	return frappe.parse_json(value) if isinstance(value, str) else value


def _store_avatar(image_url: str | None, provider_name: str) -> dict | None:
	if not image_url:
		return None
	import requests

	try:
		response = requests.get(image_url, timeout=30)
		response.raise_for_status()
	except Exception:
		frappe.log_error(title=f"Social Media: could not download the {provider_name} avatar")
		return None
	basename = os.path.basename(urlparse(image_url).path) or "avatar"
	if "." not in basename:
		ext = {"image/png": "png", "image/gif": "gif", "image/webp": "webp"}.get(
			(response.headers.get("content-type") or "").split(";")[0].strip(), "jpg"
		)
		basename = f"{basename}.{ext}"
	file = frappe.get_doc({
		"doctype": "File",
		"file_name": f"{provider_name}-{basename}"[:140],
		"content": response.content,
		"is_private": 0,
	})
	file.flags.ignore_permissions = True
	file.insert(ignore_permissions=True)
	return {"disk": "public", "path": file.file_url}


def delete_media_file(media: dict | None):
	if not media or not media.get("path"):
		return
	for file_name in frappe.get_all("File", filters={"file_url": media["path"], "attached_to_doctype": ["is", "not set"]},
		pluck="name", limit=1):
		frappe.delete_doc("File", file_name, ignore_permissions=True, force=True)


def _account_added(account_name):
	try:
		handler = frappe.get_attr("frappe_social_media.core.imports.handle_account_imports")
	except (ImportError, AttributeError):
		return
	frappe.enqueue(handler, queue="long", account=cint(account_name), enqueue_after_commit=True)


def store_provider_entities_as_accounts(provider: str, items: list, request=None):
	from frappe_social_media.core.providers import get_provider_class
	from frappe_social_media.core.providers.manager import connect

	if not get_provider_class(provider):
		raise ValueError(f"Provider [{provider}] not supported entities.")
	connection = connect(provider, request=request)
	if connection.is_only_user_account():
		raise ValueError(f"Provider [{provider}] not supported entities.")

	response = connection.get_entities(with_access_token=True)
	entities = response.context if isinstance(response.context, list) and response.is_ok() else []
	wanted = {str(i) for i in items or []}
	for entity in entities:
		if str(entity["id"]) not in wanted:
			continue
		own = dict(entity.get("access_token") or {})
		if provider == "facebook_page":
			own = {"page_access_token": own.get("access_token")}
		account = {k: v for k, v in entity.items() if k != "access_token"}
		update_or_create_account(provider, account, {**connection.get_access_token(), **own})


def delete_account(account_name):
	account_name = cint(account_name)
	media = _json(frappe.db.get_value(DOCTYPE, account_name, "media"))
	frappe.db.delete("Social Post Account", {"account": account_name, "parenttype": "Social Post"})
	for doctype in ACCOUNT_RECORDS:
		if frappe.db.table_exists(doctype):
			frappe.db.delete(doctype, {"account": account_name})
	frappe.delete_doc(DOCTYPE, account_name, ignore_permissions=True, force=True)
	delete_media_file(media)
