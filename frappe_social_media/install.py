# Copyright (c) 2026, Abraham Kalungi
# License: AGPL-3.0. See license.txt

import frappe

from frappe_social_media.core import util

STARTER_LABELS = (
	("Promotion", "ef4444"),
	("Product", "3b82f6"),
	("Tip", "15803d"),
	("Announcement", "ea580c"),
	("Event", "8b5cf6"),
	("Holiday", "0d9488"),
	("Behind the scenes", "b45309"),
	("Customer story", "ec4899"),
)


def after_install():
	create_starter_labels()


def create_starter_labels():
	if frappe.db.count("Social Tag"):
		return
	for name, color in reversed(STARTER_LABELS):
		frappe.get_doc(
			{"doctype": "Social Tag", "uuid": util.new_uuid(), "tag_name": name, "hex_color": color}
		).insert(ignore_permissions=True)
