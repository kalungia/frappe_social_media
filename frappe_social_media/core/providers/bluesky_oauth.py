# Copyright (c) 2026, Abraham Kalungi
# License: AGPL-3.0. See license.txt

import json

import frappe
from werkzeug.wrappers import Response

from frappe_social_media.core.providers.bluesky import SCOPES
from frappe_social_media.core.providers.bluesky_crypt import PrivateKey
from frappe_social_media.core.services import ServiceManager


def _json(data: dict, status: int = 200) -> Response:
	return Response(json.dumps(data), status=status, mimetype="application/json",
		headers={"Access-Control-Allow-Origin": "*", "Cache-Control": "no-store"})


def _service_ready() -> bool:
	return bool(ServiceManager.is_active("bluesky") and ServiceManager.is_configured("bluesky"))


@frappe.whitelist(allow_guest=True, methods=["GET"])
def client_metadata():
	from frappe_social_media.core.providers.manager import bluesky_client_id, callback_url

	if not _service_ready():
		return _json({"message": "Not Found"}, 404)
	return _json({
		"scope": " ".join(SCOPES),
		"application_type": "web",
		"grant_types": ["authorization_code", "refresh_token"],
		"response_types": ["code"],
		"token_endpoint_auth_method": "private_key_jwt",
		"token_endpoint_auth_signing_alg": PrivateKey.ALG,
		"client_id": bluesky_client_id(),
		"jwks_uri": frappe.utils.get_url("/api/method/frappe_social_media.core.providers.bluesky_oauth.jwks"),
		"redirect_uris": [callback_url("bluesky")],
		"dpop_bound_access_tokens": True,
		"client_name": "Frappe Social Media",
		"client_uri": frappe.utils.get_url(),
	})


@frappe.whitelist(allow_guest=True, methods=["GET"])
def jwks():
	if not _service_ready():
		return _json({"message": "Not Found"}, 404)
	return _json({"keys": [PrivateKey.load().public_jwk()]})
