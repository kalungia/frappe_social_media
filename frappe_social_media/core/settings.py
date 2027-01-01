# Copyright (c) 2026, Abraham Kalungi
# License: AGPL-3.0. See license.txt

import frappe
from frappe.utils import cint

DOCTYPE = "Social Media Settings"

FORM = {
	"timezone": "UTC",
	"date_format": "human",
	"time_format": 12,
	"week_starts_on": 1,
	"admin_email": "",
	"default_accounts": [],
	"appearance": "light",
}

INT_FIELDS = {"time_format", "week_starts_on"}
STORED = {"timezone", "time_format", "week_starts_on", "admin_email", "default_accounts", "appearance"}


class Settings:
	@staticmethod
	def form() -> dict:
		form = dict(FORM)
		form["timezone"] = frappe.utils.get_system_timezone() or "UTC"
		return form

	@staticmethod
	def get(name: str):
		if name not in STORED:
			return frappe.cache.hget("social_media_settings_runtime", name) or Settings.form().get(name)
		value = frappe.db.get_single_value(DOCTYPE, name)
		if value in (None, ""):
			return Settings.form()[name]
		if name in INT_FIELDS:
			return cint(value)
		if name == "default_accounts":
			return [cint(v) for v in (frappe.parse_json(value) or [])]
		return value

	@staticmethod
	def get_from_cache(name: str, default=None):
		value = frappe.cache.hget("social_media_settings_runtime", f"{frappe.session.user}:{name}")
		return default if value is None else value

	@staticmethod
	def put(name: str, value):
		if name in STORED:
			Settings.save({name: value})
		else:
			frappe.cache.hset("social_media_settings_runtime", f"{frappe.session.user}:{name}", value)

	@staticmethod
	def save(values: dict):
		doc = frappe.get_single(DOCTYPE)
		for name, value in values.items():
			if name not in STORED:
				continue
			if name == "default_accounts":
				value = frappe.as_json(value or [])
			doc.set(name, str(value) if name in INT_FIELDS else value)
		doc.save(ignore_permissions=True)

	@staticmethod
	def all() -> dict:
		return {name: Settings.get(name) for name in FORM}
