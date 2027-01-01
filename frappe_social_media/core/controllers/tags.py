# Copyright (c) 2026, Abraham Kalungi
# License: AGPL-3.0. See license.txt

import frappe

from frappe_social_media.core import util
from frappe_social_media.core.models import name_by_uuid
from frappe_social_media.core.resources import all_tags
from frappe_social_media.inertia import Back, Page, ValidationError


def index(request):
	counts = {
		str(tag): count
		for tag, count in frappe.db.sql(
			"select tag, count(distinct parent) from `tabSocial Post Tag`"
			" where parenttype = 'Social Post' group by tag"
		)
	}
	return Page("Labels", {
		"tags": [{**tag, "posts_count": counts.get(str(tag["id"]), 0)} for tag in all_tags()],
	})


def _validate_name(name, exclude=None):
	if not name or not str(name).strip():
		return "The name field is required."
	if len(str(name)) > 255:
		return "The name field must not be greater than 255 characters."
	taken = frappe.db.sql(
		"select name from `tabSocial Tag` where lower(tag_name) = %s and name != %s",
		(str(name).strip().lower(), exclude or ""),
	)
	if taken:
		return "A label with this name already exists."


def _validate_color(color):
	if not util.is_hex_color(color):
		return "The hex color must be a valid hex color."


def store(request):
	name, color = request.input("name"), request.input("hex_color")
	errors = {k: v for k, v in {"name": _validate_name(name), "hex_color": _validate_color(color)}.items() if v}
	if errors:
		raise ValidationError(errors)
	frappe.get_doc({
		"doctype": "Social Tag",
		"uuid": util.new_uuid(),
		"tag_name": name.strip(),
		"hex_color": color.lstrip("#"),
	}).insert(ignore_permissions=True)
	return Back()


def update(request):
	action = request.input("action")
	if action not in ("name", "color"):
		raise ValidationError({"action": "The selected action is invalid."})
	doc = frappe.get_doc("Social Tag", name_by_uuid("Social Tag", request.route("tag")))
	if action == "name":
		if error := _validate_name(request.input("name"), exclude=doc.name):
			raise ValidationError({"name": error})
		doc.tag_name = request.input("name").strip()
	else:
		if error := _validate_color(request.input("hex_color")):
			raise ValidationError({"hex_color": error})
		doc.hex_color = request.input("hex_color").lstrip("#")
	doc.save(ignore_permissions=True)
	return Back()


def destroy(request):
	name = frappe.db.get_value("Social Tag", {"uuid": request.route("tag")}, "name")
	if name:
		frappe.db.delete("Social Post Tag", {"tag": name})
		frappe.delete_doc("Social Tag", name, ignore_permissions=True, force=True)
	return Back()
