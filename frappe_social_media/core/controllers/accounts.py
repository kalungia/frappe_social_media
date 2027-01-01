# Copyright (c) 2026, Abraham Kalungi
# License: AGPL-3.0. See license.txt

import frappe

from frappe_social_media.core import accounts as account_actions
from frappe_social_media.core.models import name_by_uuid
from frappe_social_media.core.permissions import is_admin
from frappe_social_media.core.providers import get_provider_class, session
from frappe_social_media.core.providers.manager import connect, connect_account
from frappe_social_media.core.resources import all_accounts
from frappe_social_media.core.services import ServiceManager
from frappe_social_media.inertia import Back, Location, Page, Redirect, ValidationError, abort
from frappe_social_media.inertia.routes import PREFIX

ACCOUNTS_URL = f"/{PREFIX}/accounts"
CALLBACK_RESPONSE = "callback_response"


def _provider_name(request) -> str:
	provider = request.route("provider")
	if not get_provider_class(provider):
		abort(404, "Not Found")
	return provider


def index(request):
	social = ServiceManager.names("social")
	return Page("Accounts/Accounts", {
		"accounts": all_accounts("desc"),
		"is_configured_service": ServiceManager.is_configured(social),
		"is_service_active": ServiceManager.is_active(social),
		"can_set_up_services": is_admin(),
	})


def update(request):
	name = name_by_uuid("Social Account", request.route("account"))
	account = frappe.get_doc("Social Account", name)
	connection = connect_account(account, request)
	try:
		response = connection.get_account()
	except Exception:
		frappe.log_error(title=f"Social Media: could not update the {account.provider} account")
		return Back(flash={"error": "The account cannot be updated."})

	if response.has_error():
		if response.is_unauthorized():
			return Back(flash={"error": "The account cannot be updated. Re-authenticate your account."})
		return Back(flash={"error": "The account cannot be updated."})

	account_actions.update_or_create_account(account.provider, response.context, connection.get_access_token())
	return Back()


def delete(request):
	name = name_by_uuid("Social Account", request.route("account"))
	connection = connect_account(name, request)
	if callable(getattr(connection, "revoke_token", None)):
		try:
			connection.revoke_token()
		except Exception:
			frappe.log_error(title="Social Media: could not revoke the token")
	account_actions.delete_account(name)
	return Back()


def add(request):
	provider = connect(_provider_name(request), request=request)
	return Location(provider.get_auth_url())


def callback(request):
	provider_name = _provider_name(request)
	provider = connect(provider_name, request=request)
	callback_response = provider.get_callback_response()

	if not callback_response:
		return Redirect(ACCOUNTS_URL)

	if error := request.input("error"):
		return Redirect(ACCOUNTS_URL, flash={"error": error})

	if not provider.is_only_user_account():
		session.put(CALLBACK_RESPONSE, callback_response, ttl=10 * 60)
		return Redirect(f"{ACCOUNTS_URL}/entities/{provider_name}")

	try:
		access_token = provider.request_access_token(callback_response)
	except Exception:
		frappe.log_error(title=f"Social Media: {provider_name} token request failed")
		access_token = {"error": "It's something wrong. Try again."}

	if access_token.get("error"):
		return Redirect(ACCOUNTS_URL, flash={"error": access_token["error"]})

	provider.set_access_token(access_token)

	try:
		account = provider.get_account()
	except Exception:
		frappe.log_error(title=f"Social Media: could not read the {provider_name} account")
		account = None

	if account is None or account.has_error():
		return Redirect(ACCOUNTS_URL, flash={"error": "It's something wrong. Try again."})

	account_actions.update_or_create_account(provider_name, account.context, access_token)
	provider.forget_access_token()
	return Redirect(ACCOUNTS_URL)


def entities(request):
	provider_name = _provider_name(request)
	if not session.has(CALLBACK_RESPONSE):
		return Redirect(ACCOUNTS_URL)

	provider = connect(provider_name, request=request)
	try:
		access_token = provider.request_access_token(session.pull(CALLBACK_RESPONSE) or {})
	except Exception:
		frappe.log_error(title=f"Social Media: {provider_name} token request failed")
		access_token = {"error": "It's something wrong. Try again."}

	if access_token.get("error"):
		return Redirect(ACCOUNTS_URL, flash={"error": access_token["error"]})

	provider.set_access_token(access_token)

	try:
		response = provider.get_entities()
	except Exception:
		frappe.log_error(title=f"Social Media: could not read the {provider_name} entities")
		response = None

	if response is None or response.has_error():
		return Redirect(ACCOUNTS_URL, flash={"warning": "It's something wrong. Try again."})

	existing = {
		str(r.provider_id)
		for r in frappe.get_all("Social Account", filters={"provider": provider_name}, fields=["provider_id"])
	}
	items = [{**entity, "connected": str(entity["id"]) in existing} for entity in (response.context or [])]
	items.sort(key=lambda entity: entity["connected"])

	if not items:
		return Redirect(ACCOUNTS_URL, flash={"warning": "The account has no entities."})

	return Page("Accounts/AccountEntities", {"provider": provider_name, "entities": items})


def store_entities(request):
	provider_name = _provider_name(request)
	items = request.input("items")
	if not isinstance(items, list) or not items:
		raise ValidationError({"items": "The items field is required."})
	try:
		account_actions.store_provider_entities_as_accounts(provider_name, items, request)
	except ValueError as e:
		abort(400, str(e))
	except Exception as e:
		if str(e) == "Missing Access Token.":
			return Redirect(ACCOUNTS_URL, flash={"error": "The page expired. Please try again."})
		raise
	return Redirect(ACCOUNTS_URL)
