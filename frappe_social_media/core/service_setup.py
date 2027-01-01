# Copyright (c) 2026, Abraham Kalungi
# License: AGPL-3.0. See license.txt

import re
from urllib.parse import urlparse

import frappe
import requests

from frappe_social_media.core.services import FACEBOOK_VERSIONS, ServiceManager

HTTP_TIMEOUT = 15

VALID = "valid"
INVALID = "invalid"
UNVERIFIED = "unverified"

APPS = {
	"meta": {
		"name": "Facebook",
		"services": ("facebook", "instagram"),
		"providers": (("facebook_page", "Facebook Pages"), ("instagram", "Instagram")),
		"labels": ("App ID", "App secret"),
		"check": "meta",
	},
	"threads": {
		"name": "Threads",
		"services": ("threads",),
		"providers": (("threads", "Threads"),),
		"labels": ("Threads app ID", "Threads app secret"),
		"check": "threads",
	},
	"twitter": {
		"name": "X",
		"services": ("twitter",),
		"providers": (("twitter", "X"),),
		"labels": ("Client ID", "Client secret"),
		"check": None,
	},
	"linkedin": {
		"name": "LinkedIn",
		"services": ("linkedin",),
		"providers": (("linkedin", "Profiles"),),
		"labels": ("Client ID", "Client secret"),
		"check": None,
	},
	"linkedin_page": {
		"name": "LinkedIn Pages",
		"services": ("linkedin_page",),
		"providers": (("linkedin_page", "Company pages"),),
		"labels": ("Client ID", "Client secret"),
		"check": None,
	},
	"tiktok": {
		"name": "TikTok",
		"services": ("tiktok",),
		"providers": (("tiktok", "TikTok"),),
		"labels": ("Client key", "Client secret"),
		"check": "tiktok",
	},
	"google": {
		"name": "Google",
		"services": ("google",),
		"providers": (("youtube", "YouTube"), ("gbp", "Google Business Profile")),
		"labels": ("Client ID", "Client secret"),
		"check": "google",
	},
}

EXTRA_FIELDS = {"twitter": ("tier",)}

FORMATS = {
	"meta": (r"\d{8,20}", r"[0-9a-f]{32}"),
	"threads": (r"\d{8,20}", r"[0-9a-f]{32}"),
	"twitter": (r"[A-Za-z0-9_\-]{15,80}", r"[A-Za-z0-9_\-]{20,100}"),
	"linkedin": (r"[A-Za-z0-9]{8,32}", r"\S{8,100}"),
	"linkedin_page": (r"[A-Za-z0-9]{8,32}", r"\S{8,100}"),
	"tiktok": (r"[A-Za-z0-9]{8,40}", r"[A-Za-z0-9_\-]{16,80}"),
	"google": (r"[0-9]+-[a-z0-9]+\.apps\.googleusercontent\.com", r"[A-Za-z0-9_\-]{16,80}"),
}

FORMAT_HINTS = {
	"meta": ("The App ID is a number, like 1234567890123456.", "The App secret is 32 letters and numbers."),
	"threads": ("The Threads app ID is a number, like 1234567890123456.",
		"The Threads app secret is 32 letters and numbers."),
	"twitter": ("This doesn't look like an OAuth 2.0 Client ID.", "This doesn't look like a Client secret."),
	"linkedin": ("This doesn't look like a LinkedIn Client ID.", "This doesn't look like a Client secret."),
	"linkedin_page": ("This doesn't look like a LinkedIn Client ID.", "This doesn't look like a Client secret."),
	"tiktok": ("This doesn't look like a TikTok Client key.", "This doesn't look like a Client secret."),
	"google": ("The Client ID ends with .apps.googleusercontent.com.", "This doesn't look like a Client secret."),
}


def definition(app: str) -> dict:
	return APPS[app]


def callback_url(provider: str) -> str:
	from frappe_social_media.core.providers.manager import callback_url as url

	return url(provider)


def is_ready(service: str) -> bool:
	return ServiceManager.is_active(service) and ServiceManager.is_configured(service)


def _instagram_follows_meta() -> bool:
	configuration = ServiceManager.configuration("instagram")
	return not ServiceManager.is_configured("instagram") or configuration.get("login") == "facebook"


def app_services(app: str) -> list[str]:
	services = list(APPS[app]["services"])
	if app == "meta" and not _instagram_follows_meta():
		services.remove("instagram")
	return services


def scopes(app: str) -> list[str]:
	from frappe_social_media.core.providers import get_provider_class

	if app == "meta":
		from types import SimpleNamespace

		from frappe_social_media.core.providers.facebook import MetaProvider, api_version
		from frappe_social_media.core.providers.instagram import FACEBOOK_LOGIN_SCOPES

		page_scopes = MetaProvider.get_supported_scope_list(SimpleNamespace(api_version=api_version()))
		names = [*page_scopes, *FACEBOOK_LOGIN_SCOPES]
	elif app == "threads":
		from frappe_social_media.core.providers.threads import SCOPES

		names = list(SCOPES)
	elif app == "twitter":
		from frappe_social_media.core.providers.twitter import SCOPES

		names = list(SCOPES)
	else:
		names = [scope for provider, _label in APPS[app]["providers"]
			for scope in getattr(get_provider_class(provider), "scopes", ())]
	return list(dict.fromkeys(names))


def info() -> dict:
	site_url = frappe.utils.get_url()
	apps = {}
	for app, item in APPS.items():
		services = app_services(app)
		main = ServiceManager.configuration(services[0])
		apps[app] = {
			"name": item["name"],
			"labels": list(item["labels"]),
			"ready": all(is_ready(service) for service in services),
			"client_id": main.get("client_id") or "",
			"extra": {key: main.get(key) for key in EXTRA_FIELDS.get(item["services"][0], ())},
			"redirect_uris": [{"provider": provider, "label": label, "url": callback_url(provider)}
				for provider, label in item["providers"]],
			"scopes": scopes(app),
		}
	return {"site_url": site_url, "domain": urlparse(site_url).hostname or "", "apps": apps}


def clean(value) -> str:
	return value.strip() if isinstance(value, str) else ""


def format_errors(app: str, client_id: str, client_secret: str) -> dict:
	labels = APPS[app]["labels"]
	errors = {}
	if not client_id:
		errors["client_id"] = f"Paste the {labels[0]}."
	elif not re.fullmatch(FORMATS[app][0], client_id):
		errors["client_id"] = FORMAT_HINTS[app][0]
	if not client_secret:
		errors["client_secret"] = f"Paste the {labels[1]}."
	elif not re.fullmatch(FORMATS[app][1], client_secret):
		errors["client_secret"] = FORMAT_HINTS[app][1]
	if not errors and client_id == client_secret:
		errors["client_secret"] = f"The {labels[1]} is a different value from the {labels[0]}."
	return errors


def _unreachable(name: str) -> dict:
	return {"status": UNVERIFIED,
		"message": f"We couldn't reach {name} to check the keys right now. You can still continue: "
		"they'll be checked when you log in."}


def _rejected(name: str, labels: tuple, detail: str | None = None) -> dict:
	message = f"{name} didn't accept these keys. Check the {labels[0]} and {labels[1]}, then try again."
	return {"status": INVALID, "message": message, "detail": detail or ""}


def _meta_app_token(url: str, client_id: str, client_secret: str):
	response = requests.get(url, params={"client_id": client_id, "client_secret": client_secret,
		"grant_type": "client_credentials"}, timeout=HTTP_TIMEOUT)
	body = _json(response)
	if body.get("access_token"):
		return True, ""
	error = body.get("error")
	return False, (error.get("message") if isinstance(error, dict) else body.get("error_message")) or ""


def _tiktok_app_token(client_id: str, client_secret: str):
	response = requests.post("https://open.tiktokapis.com/v2/oauth/token/", data={
		"client_key": client_id, "client_secret": client_secret, "grant_type": "client_credentials",
	}, headers={"Content-Type": "application/x-www-form-urlencoded"}, timeout=HTTP_TIMEOUT)
	body = _json(response)
	if body.get("access_token"):
		return True, ""
	return False, body.get("error_description") or body.get("error") or ""


def _google_client(client_id: str, client_secret: str):
	response = requests.post("https://oauth2.googleapis.com/token", data={
		"client_id": client_id, "client_secret": client_secret, "grant_type": "authorization_code",
		"code": "frappe-social-media-key-check", "redirect_uri": callback_url("youtube"),
	}, timeout=HTTP_TIMEOUT)
	body = _json(response)
	error = body.get("error")
	if error in ("invalid_client", "unauthorized_client"):
		return False, body.get("error_description") or ""
	if error == "invalid_grant" or body.get("access_token"):
		return True, ""
	return None, ""


def _json(response) -> dict:
	try:
		body = response.json()
	except ValueError:
		return {}
	return body if isinstance(body, dict) else {}


def check_keys(app: str, client_id: str, client_secret: str) -> dict:
	item = APPS[app]
	name, labels = item["name"], item["labels"]
	errors = format_errors(app, client_id, client_secret)
	if errors:
		return {"status": INVALID, "message": next(iter(errors.values())), "errors": errors}

	checks = {
		"meta": lambda: _meta_app_token("https://graph.facebook.com/oauth/access_token", client_id, client_secret),
		"threads": lambda: _meta_app_token("https://graph.threads.net/oauth/access_token", client_id, client_secret),
		"tiktok": lambda: _tiktok_app_token(client_id, client_secret),
		"google": lambda: _google_client(client_id, client_secret),
	}
	if not item["check"]:
		return {"status": UNVERIFIED,
			"message": f"These keys look right. {name} checks them when you log in."}

	try:
		accepted, detail = checks[item["check"]]()
	except requests.RequestException:
		return _unreachable(name)

	if accepted is None:
		return _unreachable(name)
	if not accepted:
		return _rejected(name, labels, detail)
	return {"status": VALID, "message": f"{name} accepted these keys."}


def configuration_for(service: str, client_id: str, client_secret: str, extra: dict) -> dict:
	configuration = {**ServiceManager.definition(service)["form"], **ServiceManager.configuration(service)}
	configuration.update({"client_id": client_id, "client_secret": client_secret})
	for key in EXTRA_FIELDS.get(service, ()):
		if extra.get(key) not in (None, ""):
			configuration[key] = extra[key]
	if service == "facebook" and configuration.get("api_version") not in FACEBOOK_VERSIONS:
		configuration["api_version"] = FACEBOOK_VERSIONS[0]
	if service == "instagram":
		configuration["login"] = "facebook"
	return configuration
