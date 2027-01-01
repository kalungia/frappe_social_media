# Copyright (c) 2026, Abraham Kalungi
# License: AGPL-3.0. See license.txt

import frappe

from frappe_social_media.inertia import Json, Location


def logout(request):
	frappe.local.login_manager.logout()
	return Location("/login")


def refresh_csrf_token(request):
	return Json({"csrf_token": frappe.sessions.get_csrf_token()})
