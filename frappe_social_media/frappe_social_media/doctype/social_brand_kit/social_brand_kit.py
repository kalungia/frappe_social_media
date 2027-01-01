# Copyright (c) 2026, Abraham Kalungi and contributors
# For license information, please see license.txt

import re

import frappe
from frappe import _
from frappe.model.document import Document

HEX = re.compile(r"^#[0-9a-fA-F]{6}$")


class SocialBrandKit(Document):
	def validate(self):
		from frappe_social_media.ai.brand_kit import category_of, clean_fact, rule_key

		for row in self.colors:
			row.hex = (row.hex or "").strip()
			if not row.hex.startswith("#"):
				row.hex = f"#{row.hex}"
			if len(row.hex) == 4:
				row.hex = "#" + "".join(c * 2 for c in row.hex[1:])
			if not HEX.match(row.hex):
				frappe.throw(_("{0} is not a color like #4F46E5.").format(row.hex))
			row.hex = row.hex.upper()
		seen = set()
		facts = []
		for row in self.memory:
			row.fact = clean_fact(row.fact)
			row.category = category_of(row.category)
			key = rule_key(row.fact)
			if row.fact and key not in seen:
				seen.add(key)
				facts.append(row)
		self.memory = facts

	def on_update(self):
		from frappe_social_media.ai.brand_kit import clear_cache

		clear_cache()
