# Copyright (c) 2026, Abraham Kalungi
# License: AGPL-3.0. See license.txt

from datetime import datetime
from zoneinfo import ZoneInfo, available_timezones

import frappe
from frappe.utils import cint, validate_email_address
from frappe.utils.password import check_password

from frappe_social_media.core.settings import Settings
from frappe_social_media.inertia import Back, Page, ValidationError, abort

CONTINENTS = ["Africa", "America", "Antarctica", "Arctic", "Asia", "Atlantic", "Australia", "Europe", "Indian", "Pacific"]


def timezone_list() -> dict:
	listing = {"General": {"UTC": "UTC"}}
	now = datetime.now(ZoneInfo("UTC"))
	for zone in sorted(available_timezones()):
		continent, _, rest = zone.partition("/")
		if continent not in CONTINENTS or not rest:
			continue
		offset = now.astimezone(ZoneInfo(zone)).strftime("%z")
		offset = f"{offset[:3]}:{offset[3:]}"
		label = rest.replace("St_", "St. ").replace("/", " / ").replace("_", " ")
		listing.setdefault(continent, {})[zone] = f"(GMT{offset}) {label}"
	return listing


def index(request):
	return Page("Profile", {
		"settings": {
			"timezone": Settings.get("timezone"),
			"time_format": Settings.get("time_format"),
			"week_starts_on": Settings.get("week_starts_on"),
			"appearance": Settings.get("appearance"),
		},
		"timezoneList": timezone_list(),
		"isTwoFactorAuthEnabled": False,
		"userHasTwoFactorAuthEnabled": False,
	})


def update_user(request):
	name, email = (request.input("name") or "").strip(), (request.input("email") or "").strip()
	errors = {}
	if not name:
		errors["name"] = "The name field is required."
	elif len(name) > 255:
		errors["name"] = "The name field must not be greater than 255 characters."
	if not email or not validate_email_address(email):
		errors["email"] = "The email field must be a valid email address."
	elif frappe.db.exists("User", {"email": email, "name": ["!=", frappe.session.user]}):
		errors["email"] = "The email has already been taken."
	if errors:
		raise ValidationError(errors)

	user = frappe.get_doc("User", frappe.session.user)
	first, _, last = name.partition(" ")
	user.first_name, user.last_name = first, last
	if user.email != email:
		user.email = email
	user.save(ignore_permissions=True)
	return Back()


def _check_current_password(password, message):
	try:
		check_password(frappe.session.user, password or "", delete_tracker_cache=False)
	except frappe.AuthenticationError:
		return message


def update_password(request):
	errors = {}
	if not request.input("current_password"):
		errors["current_password"] = "The current password field is required."
	elif msg := _check_current_password(request.input("current_password"),
		"The current password field confirmation does not match."):
		errors["current_password"] = msg
	password = request.input("password")
	if not password:
		errors["password"] = "The password field is required."
	elif password != request.input("password_confirmation"):
		errors["password"] = "The password field confirmation does not match."
	elif len(password) < 8:
		errors["password"] = "The password field must be at least 8 characters."
	if errors:
		raise ValidationError(errors)

	from frappe.utils.password import update_password as set_password

	set_password(frappe.session.user, password)
	return Back()


def confirm_password(request):
	if not request.input("password"):
		raise ValidationError({"password": "The password field is required."})
	if msg := _check_current_password(request.input("password"), "The password is incorrect."):
		raise ValidationError({"password": msg})
	frappe.cache.set_value(f"social_media_password_confirmed:{frappe.session.user}", 1, expires_in_sec=10800)
	return Back()


def update_preferences(request):
	values = {k: request.input(k) for k in ("timezone", "time_format", "week_starts_on", "appearance")}
	errors = {}
	if values["timezone"] not in available_timezones() and values["timezone"] != "UTC":
		errors["timezone"] = "The timezone field must be a valid timezone."
	if cint(values["time_format"]) not in (12, 24):
		errors["time_format"] = "The selected time format is invalid."
	if str(values["week_starts_on"]) not in ("0", "1"):
		errors["week_starts_on"] = "The selected week starts on is invalid."
	if values["appearance"] not in ("light", "dark", "system"):
		errors["appearance"] = "The selected appearance is invalid."
	if errors:
		raise ValidationError(errors)
	Settings.save(values)
	return Back()


def two_factor_unsupported(request):
	abort(404, "Two-factor authentication is managed by Frappe (System Settings).")
