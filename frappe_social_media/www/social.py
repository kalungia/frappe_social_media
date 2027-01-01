# Copyright (c) 2026, Abraham Kalungi
# License: AGPL-3.0. See license.txt

import frappe
from frappe import _

from frappe_social_media.core.permissions import has_app_permission

no_cache = 1


def get_context(context=None):
	if frappe.session.user == "Guest":
		frappe.local.flags.redirect_location = f"/login?redirect-to={frappe.request.path}"
		raise frappe.Redirect
	if not has_app_permission():
		frappe.throw(_("You do not have permission to access Frappe Social Media"), frappe.PermissionError)

	frappe.db.commit()  # nosemgrep
	context = frappe._dict()
	context.boot = get_boot()
	return context


@frappe.whitelist(methods=["POST"])
def get_context_for_dev():
	if not frappe.conf.developer_mode:
		frappe.throw(_("This method is only meant for developer mode"))
	return get_boot()


def get_boot():
	from frappe_social_media.core.settings import Settings
	from frappe_social_media.inertia.routes import ziggy

	return frappe._dict(
		{
			"frappe_version": frappe.__version__,
			"site_name": frappe.local.site,
			"socketio_port": frappe.conf.socketio_port,
			"csrf_token": frappe.sessions.get_csrf_token(),
			"ziggy": ziggy(),
			"appearance": Settings.get("appearance"),
		}
	)
