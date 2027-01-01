# Copyright (c) 2026, Abraham Kalungi
# License: AGPL-3.0. See license.txt

import frappe
from frappe.utils import cint

from frappe_social_media.core import util
from frappe_social_media.core.providers import get_provider_class
from frappe_social_media.core.providers.base import PostConfigs

ACCOUNT_FIELDS = ["name", "uuid", "account_name", "username", "provider", "provider_id", "media", "data",
	"authorized", "creation"]


def _json(value, default=None):
	if value in (None, ""):
		return default
	return frappe.parse_json(value) if isinstance(value, str) else value


def account_image(media) -> str | None:
	media = _json(media)
	if not media:
		return None
	return media.get("path") if media.get("disk") in ("public", "external", None) else media.get("path")


def account_resource(row: dict, pivot: dict | None = None) -> dict:
	provider_class = get_provider_class(row["provider"])
	data = _json(row.get("data"), {})
	account = {
		"id": cint(row["name"]),
		"uuid": row["uuid"],
		"name": row["account_name"],
		"username": row.get("username"),
		"image": account_image(row.get("media")),
		"provider": row["provider"],
		"provider_name": provider_class.name() if provider_class else row["provider"],
		"post_configs": (provider_class.post_configs(data) if provider_class else PostConfigs()).as_dict(),
		"data": data,
		"authorized": bool(row.get("authorized")),
		"created_at": util.diff_for_humans(row.get("creation")),
	}
	account["external_account_url"] = (
		provider_class.external_account_url({**account, "provider_id": row.get("provider_id")}) if provider_class else ""
	)
	if pivot is not None:
		post_id = pivot.get("provider_post_id")
		published_url = (_json(pivot.get("data"), {}) or {}).get("url") if post_id else None
		account["external_url"] = published_url or (
			provider_class.external_post_url(account, post_id) if (post_id and provider_class) else None
		)
		account["errors"] = _json(pivot.get("errors"), []) or []
	return account


def all_accounts(order: str = "asc", names: list | None = None) -> list[dict]:
	filters = {"name": ["in", names]} if names is not None else {}
	rows = frappe.get_all("Social Account", filters=filters, fields=ACCOUNT_FIELDS, order_by=f"creation {order}, name {order}")
	return [account_resource(r) for r in rows]


def tag_resource(row: dict) -> dict:
	return {"id": cint(row["name"]), "uuid": row["uuid"], "name": row["tag_name"], "hex_color": f"#{row['hex_color']}"}


def all_tags() -> list[dict]:
	rows = frappe.get_all("Social Tag", fields=["name", "uuid", "tag_name", "hex_color"], order_by="creation desc, name desc")
	return [tag_resource(r) for r in rows]


MEDIA_FIELDS = ["name", "uuid", "media_name", "mime_type", "disk", "path", "conversions", "data"]


def media_type(mime_type: str) -> str:
	if (mime_type or "").startswith("video/"):
		return "video"
	if mime_type == "image/gif":
		return "gif"
	return "image"


def media_conversion_url(row: dict, conversion_name: str) -> str | None:
	for conversion in _json(row.get("conversions"), []) or []:
		if conversion.get("name") == conversion_name:
			return conversion.get("path")
	return None


def media_resource(row: dict, extra: dict | None = None) -> dict:
	mime = row["mime_type"]
	is_gif = mime == "image/gif"
	url = row["path"]
	data = _json(row.get("data"), {}) or {}
	resource = {
		"id": str(row["name"]),
		"name": row["media_name"],
		"mime_type": mime,
		"type": media_type(mime),
		"url": url,
		"thumb_url": url if (is_gif and row.get("disk") != "external_media") else (media_conversion_url(row, "thumb") or url),
		"is_video": mime.startswith("video/"),
		"credit_url": data.get("credit_url"),
		"download_data": data.get("download_data"),
	}
	if extra:
		resource.update(extra)
	return resource


def media_map(ids) -> dict:
	ids = {str(i) for i in ids if str(i).strip()}
	if not ids:
		return {}
	rows = frappe.get_all("Social Media Asset", filters={"name": ["in", list(ids)]}, fields=MEDIA_FIELDS)
	return {str(r["name"]): r for r in rows}


def _version_media_ids(versions: list[dict]):
	for version in versions:
		for item in _json(version.get("content"), []) or []:
			yield from item.get("media") or []


def load_posts(names: list[str]) -> dict[str, dict]:
	if not names:
		return {}
	posts = {
		p["name"]: {**p, "accounts": [], "versions": [], "tags": []}
		for p in frappe.get_all("Social Post", filters={"name": ["in", names]},
			fields=["name", "status", "schedule_status", "scheduled_at", "published_at", "creation", "social_task"])
	}
	task_ids = list({p["social_task"] for p in posts.values() if p.get("social_task")})
	task_names = dict(frappe.get_all("Social Task", filters={"name": ["in", task_ids]}, fields=["name", "task_name"],
		as_list=True)) if task_ids else {}
	for post in posts.values():
		task = post.get("social_task")
		post["task"] = {"id": task, "name": task_names.get(task) or task} if task else None
	accounts = frappe.get_all("Social Post Account", filters={"parent": ["in", names], "parenttype": "Social Post"},
		fields=["parent", "account", "provider_post_id", "data", "errors", "idx"], order_by="idx asc")
	account_rows = {
		r["name"]: r for r in frappe.get_all("Social Account",
			filters={"name": ["in", list({a["account"] for a in accounts})]}, fields=ACCOUNT_FIELDS)
	} if accounts else {}
	for a in accounts:
		row = account_rows.get(cint(a["account"])) or account_rows.get(a["account"])
		if row:
			posts[a["parent"]]["accounts"].append(account_resource(row, pivot=a))

	versions = frappe.get_all("Social Post Version", filters={"parent": ["in", names], "parenttype": "Social Post"},
		fields=["parent", "account_id", "is_original", "content", "idx"], order_by="idx asc")
	for v in versions:
		posts[v["parent"]]["versions"].append(v)

	tags = frappe.get_all("Social Post Tag", filters={"parent": ["in", names], "parenttype": "Social Post"},
		fields=["parent", "tag", "idx"], order_by="idx asc")
	tag_rows = {
		r["name"]: r for r in frappe.get_all("Social Tag", filters={"name": ["in", list({t["tag"] for t in tags})]},
			fields=["name", "uuid", "tag_name", "hex_color"])
	} if tags else {}
	for t in tags:
		row = tag_rows.get(cint(t["tag"])) or tag_rows.get(t["tag"])
		if row:
			posts[t["parent"]]["tags"].append(tag_resource(row))

	media = media_map(_version_media_ids(versions))
	for post in posts.values():
		post["_media"] = media
	return posts


def post_version_resource(post: dict, version: dict, route_name: str | None) -> dict:
	media = post.get("_media", {})
	content = []
	for item in _json(version.get("content"), []) or []:
		data = {
			"body": str(item.get("body") or ""),
			"media": [media_resource(media[str(m)]) if str(m) in media else m for m in item.get("media") or []],
		}
		if route_name in ("social.posts.index", "social.posts.timeline"):
			data["excerpt"] = util.str_limit(util.remove_html_tags(item.get("body")), 150)
		elif route_name == "social.calendar":
			data["excerpt"] = util.str_limit(util.remove_html_tags(item.get("body")), 50)
		content.append(data)
	return {
		"post_id": post["name"],
		"account_id": cint(version.get("account_id")),
		"is_original": bool(version.get("is_original")),
		"content": content,
		"options": version_options(version),
	}


def version_options(version: dict) -> dict:
	content = _json(version.get("content"), []) or []
	options = content[0].get("options") if content and isinstance(content[0], dict) else None
	return options if isinstance(options, dict) else {}


def post_resource(post: dict, route_name: str | None = None) -> dict:
	local = util.to_local(post.get("scheduled_at"))
	return {
		"id": post["name"],
		"status": "PUBLISHING" if post.get("schedule_status") == "Processing" else (post.get("status") or "Draft").upper(),
		"accounts": post["accounts"],
		"versions": [post_version_resource(post, v, route_name) for v in post["versions"]],
		"tags": post["tags"],
		"task": post.get("task"),
		"scheduled_at": {
			"date": local.date().isoformat() if local else None,
			"time": local.strftime("%H:%M") if local else None,
			"human": util.date_time_format(post["scheduled_at"]) if post.get("scheduled_at") else None,
		},
		"published_at": {
			"human": util.published_format(post["published_at"]) if post.get("published_at") else None,
		},
	}


def post_collection(names: list[str], route_name: str | None = None, filter_accounts=None, meta=None, links=None) -> dict:
	loaded = load_posts(names)
	data = [post_resource(loaded[n], route_name) for n in names if n in loaded]
	collection = {"data": data, "filter": {"accounts": [cint(a) for a in (filter_accounts or [])]}}
	if meta is not None:
		collection["meta"] = meta
	if links is not None:
		collection["links"] = links
	return collection


def single_post(name: str, route_name: str | None = None) -> dict:
	loaded = load_posts([name])
	if name not in loaded:
		frappe.throw("Post not found", frappe.DoesNotExistError)
	return post_resource(loaded[name], route_name)
