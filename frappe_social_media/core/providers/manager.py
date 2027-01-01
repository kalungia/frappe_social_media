# Copyright (c) 2026, Abraham Kalungi
# License: AGPL-3.0. See license.txt

from urllib.parse import urlparse

import frappe

from frappe_social_media.core.providers import get_provider_class, session
from frappe_social_media.core.services import ServiceManager
from frappe_social_media.inertia import ValidationError

ADD_ROUTE = "social.accounts.add"
CALLBACK_ROUTE = "social.callbackSocialProvider"


def callback_url(provider: str) -> str:
	from frappe_social_media.inertia.routes import PREFIX

	return frappe.utils.get_url(f"/{PREFIX}/callback/{provider}")


def _route_name(request) -> str | None:
	return getattr(request, "route_name", None) if request is not None else None


def connect(provider: str, values: dict | None = None, request=None):
	provider_class = get_provider_class(provider)
	if not provider_class:
		raise ValueError(f"Provider [{provider}] not supported.")
	values = dict(values or {})

	if provider == "twitter":
		config = dict(ServiceManager.get("twitter", "configuration") or {})
	elif provider == "facebook_page":
		config = dict(ServiceManager.get("facebook", "configuration") or {})
	elif provider in ("mastodon", "pixelfed"):
		config, values = _server_provider(provider, values, request)
	elif provider == "bluesky":
		config, values = _bluesky_provider(values, request)
	elif callable(getattr(provider_class, "credentials", None)):
		config = provider_class.credentials()
	else:
		config = {}

	config["redirect"] = callback_url(provider)
	return provider_class(config=config, values=values, request=request)


def _merge_data(values: dict, data: dict) -> dict:
	return {**values, "data": {**(values.get("data") or {}), **data}}


def _server_provider(provider: str, values: dict, request):
	session_key = f"{provider}_server"
	route_name = _route_name(request)
	if route_name == ADD_ROUTE:
		server = request.input("server")
		session.put(session_key, server)
	elif route_name == CALLBACK_ROUTE:
		server = session.get(session_key)
	else:
		server = (values.get("data") or {}).get("server")

	config = dict(ServiceManager.get(f"{provider}.{server}", "configuration") or {}) if server else {}

	if not config.get("client_id") and route_name == ADD_ROUTE:
		raise ValidationError({
			"server": "There is no app on this server yet. Use Connect account to add the account again.",
		})

	return config, _merge_data(values, {"server": server})


def bluesky_client_id() -> str:
	return frappe.utils.get_url("/api/method/frappe_social_media.core.providers.bluesky_oauth.client_metadata")


def _bluesky_provider(values: dict, request):
	from frappe_social_media.core.providers.bluesky import DEFAULT_SERVER

	session_key = "bluesky_server"
	route_name = _route_name(request)
	server = (values.get("data") or {}).get("server") or DEFAULT_SERVER

	if route_name == ADD_ROUTE:
		service = request.input("service")
		errors = {}
		if not service:
			errors["service"] = "The service field is required."
		elif service not in ("bluesky", "custom"):
			errors["service"] = "The selected service is invalid."
		custom = None
		if service == "custom":
			custom = request.input("server")
			if not custom or not isinstance(custom, str):
				errors["server"] = "The server field is required."
			elif len(custom) > 255:
				errors["server"] = "The server field must not be greater than 255 characters."
			else:
				parsed = urlparse(custom)
				if parsed.scheme != "https" or not parsed.hostname:
					errors["server"] = "Enter the server address starting with https://"
		if errors:
			raise ValidationError(errors)
		server = custom.rstrip("/") if service == "custom" else DEFAULT_SERVER
		session.put(session_key, server)
	elif route_name == CALLBACK_ROUTE:
		server = session.pull(session_key, DEFAULT_SERVER)

	config = {"client_id": bluesky_client_id(), "client_secret": ""}
	return config, _merge_data(values, {"server": server})


def account_values(account) -> dict:
	data = account.get("data")
	if isinstance(data, str):
		data = frappe.parse_json(data) if data else {}
	return {
		"account_id": frappe.utils.cint(account.get("name")),
		"provider_id": account.get("provider_id"),
		"provider": account.get("provider"),
		"name": account.get("account_name"),
		"username": account.get("username"),
		"data": data or {},
	}


def connect_account(account, request=None):
	from frappe_social_media.core.accounts import stored_access_token

	if isinstance(account, str | int):
		account = frappe.get_doc("Social Account", account)
	provider = connect(account.get("provider"), account_values(account), request)
	return provider.use_access_token(stored_access_token(account.get("name")) or {})
