# Copyright (c) 2026, Abraham Kalungi
# License: AGPL-3.0. See license.txt

import base64
import re
from urllib.parse import urlparse

import frappe
import requests

from frappe_social_media.core import service_setup, util
from frappe_social_media.core.permissions import is_admin
from frappe_social_media.core.services import DOCTYPE, ServiceManager
from frappe_social_media.inertia import Back, Json, NoContent, Page, Redirect, ValidationError, abort
from frappe_social_media.inertia.routes import PREFIX

HTTP_TIMEOUT = 30
SERVER_APP_PROVIDERS = ("mastodon", "pixelfed")


def _authorize():
	if not is_admin():
		abort(403, "This action is unauthorized.")


def admin(request):
	return Redirect(f"/{PREFIX}/admin/services")


def _server_apps(provider: str) -> list[dict]:
	names = frappe.get_all(DOCTYPE, filters={"name": ["like", f"{provider}.%"]}, pluck="name", order_by="name asc")
	return [{"id": name, "server": name[len(provider) + 1:]} for name in names]


def index(request):
	_authorize()
	return Page("Services", {
		"services": ServiceManager.all(),
		"mastodonServers": _server_apps("mastodon"),
		"pixelfedServers": _server_apps("pixelfed"),
	})


_BOOLEANS = (True, False, 0, 1, "0", "1", "true", "false")


def validate_service(name: str, configuration: dict, active) -> dict:
	definition = ServiceManager.definition(name)
	errors = {}
	if active is None or active == "":
		errors["active"] = "The active field is required."
	elif active not in _BOOLEANS:
		errors["active"] = "The active field must be true or false."

	for key in definition["form"]:
		value = configuration.get(key)
		message = definition["messages"].get(key)
		if key in definition["required"] and (value is None or (isinstance(value, str) and not value.strip())):
			errors[f"configuration.{key}"] = message or f"The configuration.{key} field is required."
		elif key in definition["choices"] and value not in (None, "") and value not in definition["choices"][key]:
			errors[f"configuration.{key}"] = message or f"The selected configuration.{key} is invalid."
	return errors


def update(request):
	_authorize()
	name = request.route("service")
	if name not in ServiceManager.names():
		abort(404, "Not Found")
	definition = ServiceManager.definition(name)

	configuration = {key: request.input(f"configuration.{key}") for key in definition["form"]}
	active = request.input("active")
	if errors := validate_service(name, configuration, active):
		raise ValidationError(errors)
	if name == "unsplash":
		from frappe_social_media.core.controllers.media import check_unsplash_key

		key = (configuration.get("client_id") or "").strip()
		configuration["client_id"] = key
		if problem := check_unsplash_key(key):
			raise ValidationError({"configuration.client_id": problem})

	ServiceManager.put(name, configuration, active=active in (True, 1, "1", "true"))
	return Back()


def _setup_app(request) -> str:
	app = request.route("app")
	if app not in service_setup.APPS:
		abort(404, "Not Found")
	return app


def _keys(request) -> tuple[str, str]:
	return service_setup.clean(request.input("client_id")), service_setup.clean(request.input("client_secret"))


def setup_info(request):
	_authorize()
	return Json(service_setup.info())


def setup_check(request):
	_authorize()
	app = _setup_app(request)
	client_id, client_secret = _keys(request)
	return Json(service_setup.check_keys(app, client_id, client_secret))


def setup_store(request):
	_authorize()
	app = _setup_app(request)
	client_id, client_secret = _keys(request)
	if errors := service_setup.format_errors(app, client_id, client_secret):
		raise ValidationError(errors)

	extra = request.input("extra") or {}
	extra = extra if isinstance(extra, dict) else {}
	services = service_setup.app_services(app)
	configurations = {}
	for service in services:
		configuration = service_setup.configuration_for(service, client_id, client_secret, extra)
		errors = validate_service(service, configuration, True)
		if errors:
			raise ValidationError({key.removeprefix("configuration."): value for key, value in errors.items()})
		configurations[service] = configuration

	for service, configuration in configurations.items():
		ServiceManager.put(service, configuration, active=True)
	frappe.db.commit()
	return Json({"services": services, "info": service_setup.info()})


def normalize_server(server: str) -> str:
	server = re.sub(r"^https?://", "", server.strip(), flags=re.IGNORECASE)
	return server.split("/")[0]


def create_server_app(provider: str, server: str) -> dict:
	if provider == "pixelfed":
		server = normalize_server(server)
	label = "Pixelfed" if provider == "pixelfed" else "Mastodon"
	not_responding = f"This {label} server is not responding or does not exist."

	url = f"https://{server}/api/v1/apps"
	if not server or not util.is_public_domain_url(url) or urlparse(url).hostname != server.lower():
		return {"error": not_responding}

	try:
		response = requests.post(url, json={
			"client_name": "Frappe Social Media",
			"redirect_uris": frappe.utils.get_url(f"/{PREFIX}/callback/{provider}"),
			"scopes": "read write",
		}, timeout=HTTP_TIMEOUT, allow_redirects=False)
		configuration = response.json()
	except (requests.RequestException, ValueError):
		return {"error": not_responding}

	if not isinstance(configuration, dict) or not configuration.get("client_id"):
		error = configuration.get("error") if isinstance(configuration, dict) else None
		return {"error": error or not_responding}

	ServiceManager.put(f"{provider}.{server}", configuration, active=True)
	return configuration


def _validate_server(request) -> str:
	server = request.input("server")
	if server is None or (isinstance(server, str) and not server.strip()):
		raise ValidationError({"server": "The server field is required."})
	if not isinstance(server, str):
		raise ValidationError({"server": "The server field must be a string."})
	if len(server) > 255:
		raise ValidationError({"server": "The server field must not be greater than 255 characters."})
	return server


def _create_app(request, provider: str):
	try:
		server = _validate_server(request)
	except ValidationError as e:
		return Json({"message": e.message, "errors": {k: [v] for k, v in e.errors.items()}}, 422)
	if provider == "pixelfed":
		server = normalize_server(server)
	if ServiceManager.get(f"{provider}.{server}", "configuration"):
		return NoContent()

	result = create_server_app(provider, server)
	if "error" in result:
		return Json({"message": result["error"], "errors": {"server": [result["error"]]}}, 422)
	frappe.db.commit()
	return NoContent()


def create_mastodon_app(request):
	return _create_app(request, "mastodon")


def create_pixelfed_app(request):
	return _create_app(request, "pixelfed")


def _base64url(data: bytes) -> str:
	return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def create_bluesky_private_key() -> str:
	from cryptography.hazmat.primitives import serialization
	from cryptography.hazmat.primitives.asymmetric import ec

	key = ec.generate_private_key(ec.SECP256R1())
	pem = key.private_bytes(
		encoding=serialization.Encoding.PEM,
		format=serialization.PrivateFormat.PKCS8,
		encryption_algorithm=serialization.NoEncryption(),
	)
	return _base64url(pem)


def generate_bluesky_private_key(request):
	_authorize()
	return Json({"private_key": create_bluesky_private_key()})


def _provider(request) -> str:
	route_name = request.route_name or ""
	return "pixelfed" if "Pixelfed" in route_name else "mastodon"


def _service(request, provider: str) -> tuple[str, str]:
	server = _validate_server(request)
	name = f"{provider}.{server}"
	if not frappe.db.exists(DOCTYPE, name):
		abort(404, "Not Found")
	return name, server


def _unauthorize_accounts(provider: str, server: str):
	for account in frappe.get_all("Social Account", filters={"provider": provider, "authorized": 1},
		fields=["name", "data"]):
		data = frappe.parse_json(account.data) if account.data else {}
		if isinstance(data, dict) and data.get("server") == server:
			frappe.db.set_value("Social Account", account.name, "authorized", 0)


def delete_server_app(request):
	_authorize()
	provider = _provider(request)
	name, server = _service(request, provider)
	frappe.delete_doc(DOCTYPE, name, ignore_permissions=True, force=True)
	ServiceManager.forget(name)
	_unauthorize_accounts(provider, server)
	return Back()


def recreate_server_app(request):
	_authorize()
	provider = _provider(request)
	_name, server = _service(request, provider)
	result = create_server_app(provider, server)
	if "error" in result:
		return Json({"error": result["error"]}, 422)
	_unauthorize_accounts(provider, server)
	frappe.db.commit()
	return Json({"success": True})
