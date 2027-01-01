# Copyright (c) 2026, Abraham Kalungi
# License: AGPL-3.0. See license.txt

import frappe
from frappe import _

APP_ROLES = ("System Manager", "Social Media Manager")


def has_app_permission() -> bool:
	if frappe.session.user == "Guest":
		return False
	return frappe.session.user == "Administrator" or bool(set(frappe.get_roles()) & set(APP_ROLES))


def check_app_permission():
	if not has_app_permission():
		frappe.throw(_("You do not have permission to access Frappe Social Media"), frappe.PermissionError)


def is_admin() -> bool:
	return frappe.session.user == "Administrator" or "System Manager" in frappe.get_roles()
