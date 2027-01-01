# Copyright (c) 2026, Abraham Kalungi and contributors
# For license information, please see license.txt

import frappe
from frappe.model.document import Document

from frappe_social_media.core import social_tasks


class SocialTask(Document):
	def validate(self):
		social_tasks.validate_task(self)

	def on_update(self):
		social_tasks.clear_map()

	def on_trash(self):
		frappe.db.delete(social_tasks.RUN, {"task": self.name})
		frappe.db.set_value("Social Post", {"social_task": self.name}, "social_task", None, update_modified=False)
		social_tasks.clear_map()
