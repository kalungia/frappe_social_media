# Copyright (c) 2026, Abraham Kalungi and contributors
# For license information, please see license.txt

import frappe
from frappe.model.document import Document


class SocialReply(Document):
	pass


def on_doctype_update():
	frappe.db.add_unique("Social Reply", ["account", "comment_id"], constraint_name="unique_account_comment")
	frappe.db.add_index("Social Reply", ["status", "commented_at"])
