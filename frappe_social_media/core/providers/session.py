# Copyright (c) 2026, Abraham Kalungi
# License: AGPL-3.0. See license.txt

import frappe

PREFIX = "social_media_session"
TTL = 60 * 60


def _key(name: str) -> str:
	return f"{PREFIX}:{frappe.session.user}:{name}"


def put(name: str, value, ttl: int = TTL):
	frappe.cache.set_value(_key(name), value, expires_in_sec=ttl)


def get(name: str, default=None):
	value = frappe.cache.get_value(_key(name))
	return default if value is None else value


def has(name: str) -> bool:
	return frappe.cache.get_value(_key(name)) is not None


def pull(name: str, default=None):
	value = get(name, default)
	forget(name)
	return value


def forget(*names: str):
	for name in names:
		frappe.cache.delete_value(_key(name))
