# Copyright (c) 2026, Abraham Kalungi
# License: AGPL-3.0. See license.txt

import json
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import parse_qsl, urlsplit

import frappe
from frappe import _


@dataclass
class Page:
	component: str
	props: dict = field(default_factory=dict)


@dataclass
class Redirect:
	url: str
	flash: dict = field(default_factory=dict)


@dataclass
class Back:
	flash: dict = field(default_factory=dict)


@dataclass
class Json:
	data: Any = None
	status: int = 200


@dataclass
class Location:

	url: str


class NoContent(Json):
	def __init__(self):
		super().__init__(data=None, status=204)


class ValidationError(Exception):
	def __init__(self, errors: dict, message: str | None = None):
		super().__init__(message or "The given data was invalid.")
		self.errors = {k: (v[0] if isinstance(v, list) else v) for k, v in errors.items()}
		self.message = message or next(iter(self.errors.values()), "The given data was invalid.")


class HttpError(Exception):
	def __init__(self, status: int, message: str = ""):
		super().__init__(message)
		self.status = status
		self.message = message


def abort(status: int, message: str = ""):
	raise HttpError(status, message)


class _LazyProp:
	def __init__(self, callback, group: str = "default"):
		self.callback = callback
		self.group = group


class DeferProp(_LazyProp):
	pass


class OptionalProp(_LazyProp):
	pass


def defer(callback, group: str = "default"):
	return DeferProp(callback, group)


def optional(callback):
	return OptionalProp(callback)


class Request:
	def __init__(self, method: str, url: str, data: dict | None, referer: str | None, files=None):
		parts = urlsplit(url)
		self.method = method.upper()
		self.path = parts.path
		self.query = parse_query(parts.query)
		self.body = data or {}
		self.files = files or {}
		self.referer = referer
		self.params: dict = {}
		self.route_name: str | None = None
		self.url = url

	def input(self, key: str, default=None):
		value = _dig(self.body, key)
		if value is None:
			value = _dig(self.query, key)
		return default if value is None else value

	def has(self, key: str) -> bool:
		return _dig(self.body, key) is not None or _dig(self.query, key) is not None

	def all(self) -> dict:
		return {**self.query, **self.body}

	def route(self, name: str, default=None):
		value = self.params.get(name)
		return default if value in (None, "") else value

	def file(self, key: str):
		return self.files.get(key)


def _dig(data: dict, key: str):
	current = data
	for part in key.split("."):
		if isinstance(current, dict) and part in current:
			current = current[part]
		elif isinstance(current, list) and part.isdigit() and int(part) < len(current):
			current = current[int(part)]
		else:
			return None
	return current


def parse_query(query: str) -> dict:
	result: dict = {}
	for key, value in parse_qsl(query, keep_blank_values=True):
		if key.endswith("[]"):
			result.setdefault(key[:-2], []).append(value)
		elif "[" in key and key.endswith("]"):
			base, sub = key[:-1].split("[", 1)
			result.setdefault(base, {})[sub] = value
		else:
			result[key] = value
	return result


def shared_props() -> dict:
	from frappe_social_media.ai.chat import state as ai_state
	from frappe_social_media.core.settings import Settings
	from frappe_social_media.core.util import mime_types

	user = frappe.get_cached_doc("User", frappe.session.user)
	return {
		"auth": {"user": {"id": user.name, "name": user.full_name or user.name, "email": user.email}},
		"app": {"name": "Frappe Social Media"},
		"social": {
			"version": frappe.get_attr("frappe_social_media.__version__"),
			"mime_types": mime_types(),
			"settings": {
				"timezone": Settings.get("timezone"),
				"time_format": Settings.get("time_format"),
				"week_starts_on": Settings.get("week_starts_on"),
			},
		},
		"ai": ai_state(),
		"replies": {"to_answer": _replies_waiting()},
		"tasks": {"attention": _tasks_attention()},
		"flash": {"success": None, "warning": None, "error": None, "info": None},
		"errors": {},
	}


def _replies_waiting() -> int:
	from frappe_social_media.core.replies import to_answer_count

	try:
		return to_answer_count()
	except Exception:
		return 0


def _tasks_attention() -> int:
	from frappe_social_media.core.controllers.tasks import attention_count

	try:
		return attention_count()
	except Exception:
		return 0


def _resolve_props(props: dict, only: list[str], partial: bool) -> tuple[dict, dict]:
	resolved, deferred = {}, {}
	for key, value in props.items():
		if partial and key not in only:
			continue
		if isinstance(value, DeferProp):
			if partial:
				resolved[key] = value.callback()
			else:
				deferred.setdefault(value.group, []).append(key)
			continue
		if isinstance(value, OptionalProp):
			if partial:
				resolved[key] = value.callback()
			continue
		resolved[key] = value() if callable(value) else value
	return resolved, deferred


def _page_response(request: Request, page: Page, only: list[str], partial_component: str | None, extra: dict):
	partial = bool(only) and partial_component == page.component
	props = {**shared_props(), **page.props}
	props, deferred = _resolve_props(props, only, partial)
	if partial:
		props.update({k: v for k, v in extra.items() if k in ("errors", "flash")})
	else:
		for key, value in extra.items():
			props[key] = {**props.get(key, {}), **value} if isinstance(value, dict) else value
	return {
		"status": 200,
		"type": "page",
		"page": {
			"component": page.component,
			"props": frappe.parse_json(frappe.as_json(props)),
			"url": request.url,
			"deferredProps": deferred,
		},
	}


def _run(method: str, url: str, data: dict, referer: str | None, files=None) -> tuple[Request, Any]:
	from frappe_social_media.inertia.routes import match

	request = Request(method, url, data, referer, files)
	route, params = match(request.method, request.path)
	if not route:
		abort(404, _("Page not found"))
	request.params = params
	request.route_name = route.name
	return request, frappe.get_attr(route.handler)(request)


def handle(method: str, url: str, data: dict, referer: str | None, only=None, partial_component=None,
	inertia=True, files=None) -> dict:
	only = only or []
	try:
		request, result = _run(method, url, data, referer, files)
	except ValidationError as e:
		frappe.db.rollback()
		if not inertia:
			errors = {k: v if isinstance(v, list) else [v] for k, v in e.errors.items()}
			return {"status": 422, "type": "json", "data": {"message": e.message, "errors": errors}}
		return _follow(referer or url, {"errors": e.errors}, only=[], partial_component=None)
	except HttpError as e:
		frappe.db.rollback()
		if inertia and e.status in (403, 404) and method.upper() == "GET":
			return _error_page(url, e.status, e.message)
		return {"status": e.status, "type": "json", "data": {"message": e.message}}
	except frappe.PermissionError:
		frappe.db.rollback()
		if inertia and method.upper() == "GET":
			return _error_page(url, 403, _("You are not permitted to access this page."))
		return {"status": 403, "type": "json", "data": {"message": _("Not permitted")}}
	except Exception:
		frappe.db.rollback()
		frappe.log_error(title=f"Social Media: {method} {url}")
		message = _("Something went wrong. The error has been logged.")
		if inertia and method.upper() == "GET":
			return _error_page(url, 500, message)
		return {"status": 500, "type": "json", "data": {"message": message}}

	if isinstance(result, Page):
		return _page_response(request, result, only, partial_component, {})
	if isinstance(result, Location):
		return {"status": 409, "type": "location", "url": result.url}
	if isinstance(result, Redirect | Back):
		frappe.db.commit()
		target = result.url if isinstance(result, Redirect) else (referer or url)
		if not inertia:
			return {"status": 302, "type": "json", "data": {"redirect": target}}
		extra = {"flash": result.flash} if result.flash else {}
		return _follow(target, extra, only=only if target == referer else [], partial_component=partial_component)
	if isinstance(result, Json):
		return {"status": result.status, "type": "json", "data": frappe.parse_json(frappe.as_json(result.data))}
	return {"status": 200, "type": "json", "data": frappe.parse_json(frappe.as_json(result))}


def _follow(url: str, extra: dict, only, partial_component) -> dict:
	try:
		request, result = _run("GET", url, {}, None)
	except HttpError as e:
		return _error_page(url, e.status, e.message)
	except Exception:
		frappe.log_error(title=f"Social Media: GET {url}")
		return _error_page(url, 500, _("Something went wrong. The error has been logged."))
	if isinstance(result, Page):
		return _page_response(request, result, only, partial_component, extra)
	if isinstance(result, Redirect):
		return _follow(result.url, extra, only, partial_component)
	return {"status": 200, "type": "json", "data": None}


def _error_page(url: str, status: int, message: str) -> dict:
	titles = {403: "Forbidden", 404: "Page Not Found", 500: "Server Error", 503: "Service Unavailable"}
	request = Request("GET", url, {}, None)
	page = Page("ErrorPage", {"status": status, "title": titles.get(status, "Error"), "text": message})
	return _page_response(request, page, [], None, {})


@frappe.whitelist(methods=["POST"])
def dispatch(request: dict | str | None = None):
	from frappe_social_media.core.permissions import check_app_permission

	check_app_permission()

	files = {}
	if request is None:
		form = frappe.form_dict
		request = {
			"method": form.get("_method", "POST"),
			"url": form.get("_url"),
			"referer": form.get("_referer"),
			"only": json.loads(form.get("_only") or "[]"),
			"partial_component": form.get("_partial_component") or None,
			"inertia": form.get("_inertia") not in ("false", "0", False),
			"data": {k: v for k, v in form.items() if not k.startswith("_") and k not in ("cmd",)},
		}
		files = dict(frappe.request.files) if frappe.request else {}
	request = frappe.parse_json(request)

	return handle(
		method=request.get("method", "GET"),
		url=request["url"],
		data=request.get("data") or {},
		referer=request.get("referer"),
		only=request.get("only") or [],
		partial_component=request.get("partial_component"),
		inertia=request.get("inertia", True),
		files=files,
	)
