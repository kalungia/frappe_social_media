# Copyright (c) 2026, Abraham Kalungi
# License: AGPL-3.0. See license.txt

import frappe
from frappe.utils.password import get_decrypted_password

DOCTYPE = "Social Media Service"
CACHE_KEY = "social_media_services"

FACEBOOK_VERSIONS = ["v27.0", "v26.0", "v25.0", "v24.0", "v23.0", "v22.0", "v21.0"]

SERVICES = {
	"facebook": {
		"group": "social",
		"form": {"client_id": "", "client_secret": "", "api_version": FACEBOOK_VERSIONS[0]},
		"required": ["client_id", "client_secret", "api_version"],
		"choices": {"api_version": FACEBOOK_VERSIONS},
		"messages": {
			"client_id": "The App ID is required.",
			"client_secret": "The APP Secret is required.",
			"api_version": "The API Version is required.",
		},
		"exposed": [],
	},
	"twitter": {
		"group": "social",
		"form": {"client_id": "", "client_secret": "", "tier": "pay_as_you_go"},
		"required": ["client_id", "client_secret", "tier"],
		"choices": {"tier": ["free", "basic", "pay_as_you_go"]},
		"messages": {
			"client_id": "The Client ID is required.",
			"client_secret": "The Client Secret is required.",
			"tier": "Tier is invalid.",
		},
		"exposed": ["tier"],
	},
	"bluesky": {
		"group": "social",
		"form": {"private_key": ""},
		"required": ["private_key"],
		"choices": {},
		"messages": {"private_key": "The private key is required. Generate one."},
		"exposed": [],
	},
	"instagram": {
		"group": "social",
		"form": {"login": "instagram", "client_id": "", "client_secret": ""},
		"required": ["login", "client_id", "client_secret"],
		"choices": {"login": ["instagram", "facebook"]},
		"messages": {
			"login": "Choose how people sign in.",
			"client_id": "The App ID is required.",
			"client_secret": "The App secret is required.",
		},
		"exposed": ["login"],
	},
	"threads": {
		"group": "social",
		"form": {"client_id": "", "client_secret": ""},
		"required": ["client_id", "client_secret"],
		"choices": {},
		"messages": {"client_id": "The Threads App ID is required.", "client_secret": "The Threads App secret is required."},
		"exposed": [],
	},
	"linkedin": {
		"group": "social",
		"form": {"client_id": "", "client_secret": ""},
		"required": ["client_id", "client_secret"],
		"choices": {},
		"messages": {"client_id": "The Client ID is required.", "client_secret": "The Client secret is required."},
		"exposed": [],
	},
	"linkedin_page": {
		"group": "social",
		"form": {"client_id": "", "client_secret": ""},
		"required": ["client_id", "client_secret"],
		"choices": {},
		"messages": {"client_id": "The Client ID is required.", "client_secret": "The Client secret is required."},
		"exposed": [],
	},
	"tiktok": {
		"group": "social",
		"form": {"client_id": "", "client_secret": ""},
		"required": ["client_id", "client_secret"],
		"choices": {},
		"messages": {"client_id": "The Client key is required.", "client_secret": "The Client secret is required."},
		"exposed": [],
	},
	"google": {
		"group": "social",
		"form": {"client_id": "", "client_secret": ""},
		"required": ["client_id", "client_secret"],
		"choices": {},
		"messages": {"client_id": "The Client ID is required.", "client_secret": "The Client secret is required."},
		"exposed": [],
	},
	"unsplash": {
		"group": "media",
		"form": {"client_id": ""},
		"required": ["client_id"],
		"choices": {},
		"messages": {"client_id": "The Access Key is required."},
		"exposed": [],
	},
	"giphy": {
		"group": "media",
		"form": {"client_id": ""},
		"required": ["client_id"],
		"choices": {},
		"messages": {"client_id": "The API Key is required."},
		"exposed": [],
	},
}


def _is_server_app(name: str) -> bool:
	return name.startswith(("mastodon.", "pixelfed."))


class ServiceManager:
	@staticmethod
	def names(group: str | None = None) -> list[str]:
		return [n for n, d in SERVICES.items() if group is None or d["group"] == group]

	@staticmethod
	def definition(name: str) -> dict:
		if name not in SERVICES:
			frappe.throw(f"Service [{name}] is not registered.")
		return SERVICES[name]

	@staticmethod
	def get(name: str, key: str | None = None):
		cached = frappe.cache.hget(CACHE_KEY, name)
		if cached is None:
			server_app = _is_server_app(name)
			default = {"configuration": {} if server_app else dict(ServiceManager.definition(name)["form"]),
				"active": server_app}
			if frappe.db.exists(DOCTYPE, name):
				active = bool(frappe.db.get_value(DOCTYPE, name, "active"))
				raw = get_decrypted_password(DOCTYPE, name, "configuration", raise_exception=False)
				stored = frappe.parse_json(raw) if raw else {}
				cached = {"configuration": {**default["configuration"], **(stored or {})}, "active": active}
			else:
				cached = default
			frappe.cache.hset(CACHE_KEY, name, cached)
		if key is None:
			return cached
		value = cached
		for part in key.split("."):
			value = value.get(part) if isinstance(value, dict) else None
		return value

	@staticmethod
	def put(name: str, configuration: dict, active: bool = False):
		if frappe.db.exists(DOCTYPE, name):
			doc = frappe.get_doc(DOCTYPE, name)
		else:
			doc = frappe.new_doc(DOCTYPE)
			doc.service_name = name
		doc.active = 1 if active else 0
		doc.configuration = frappe.as_json(configuration)
		doc.save(ignore_permissions=True)
		ServiceManager.forget(name)

	@staticmethod
	def forget(name: str | None = None):
		if name:
			frappe.cache.hdel(CACHE_KEY, name)
		else:
			frappe.cache.delete_value(CACHE_KEY)

	@staticmethod
	def is_active(name: str | list | None = None):
		if isinstance(name, str):
			return bool(ServiceManager.get(name, "active"))
		names = name if isinstance(name, list) else ServiceManager.names()
		return {n: ServiceManager.is_active(n) for n in names}

	@staticmethod
	def is_configured(name: str | list | None = None):
		if isinstance(name, str):
			configuration = ServiceManager.get(name, "configuration") or {}
			return all(configuration.get(f) for f in ServiceManager.definition(name)["required"])
		names = name if isinstance(name, list) else ServiceManager.names()
		return {n: ServiceManager.is_configured(n) for n in names}

	@staticmethod
	def exposed_configuration(name: str | list | None = None):
		if isinstance(name, str):
			configuration = ServiceManager.get(name, "configuration") or {}
			return {k: configuration.get(k) for k in ServiceManager.definition(name)["exposed"]}
		names = name if isinstance(name, list) else ServiceManager.names()
		return {n: ServiceManager.exposed_configuration(n) for n in names}

	@staticmethod
	def all() -> dict:
		return {name: ServiceManager.get(name) for name in ServiceManager.names()}

	@staticmethod
	def configuration(name: str) -> dict:
		return ServiceManager.get(name, "configuration") or {}
