# Copyright (c) 2026, Abraham Kalungi
# License: AGPL-3.0. See license.txt

from zoneinfo import available_timezones

import frappe
from frappe.utils import validate_email_address

from frappe_social_media.core import posting_times
from frappe_social_media.core.controllers.profile import timezone_list
from frappe_social_media.core.permissions import is_admin
from frappe_social_media.core.settings import Settings
from frappe_social_media.inertia import Back, Page, ValidationError, abort


def index(request):
	if not is_admin():
		abort(403, "This action is unauthorized.")
	return Page("Settings", {
		"settings": {"admin_email": Settings.get("admin_email")},
		"posting_times": posting_times.weekly(),
		"posting_times_default": posting_times.DEFAULT_TIMES,
		"timezone": Settings.get("timezone"),
		"timezoneList": lambda: timezone_list(),
	})


def update(request):
	if not is_admin():
		abort(403, "This action is unauthorized.")
	email = request.input("admin_email")
	if not email:
		raise ValidationError({"admin_email": "The admin email field is required."})
	if not validate_email_address(email):
		raise ValidationError({"admin_email": "The admin email field must be a valid email address."})
	Settings.save({"admin_email": email})
	return Back()


def update_posting_times(request):
	if not is_admin():
		abort(403, "This action is unauthorized.")
	timezone = request.input("timezone")
	if timezone and timezone != "UTC" and timezone not in available_timezones():
		raise ValidationError({"timezone": "The timezone field must be a valid timezone."})
	try:
		posting_times.save(request.input("posting_times") or {})
	except frappe.ValidationError as error:
		frappe.clear_messages()
		raise ValidationError({"posting_times": str(error) or "The posting times are invalid."})
	if timezone and timezone != Settings.get("timezone"):
		Settings.save({"timezone": timezone})
	return Back()
