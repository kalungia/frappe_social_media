# Copyright (c) 2026, Abraham Kalungi
# License: AGPL-3.0. See license.txt

import html
import ipaddress
import re
from datetime import datetime
from urllib.parse import urlparse
from zoneinfo import ZoneInfo

import frappe
from frappe.utils import get_datetime

from frappe_social_media.core.settings import Settings

MIME_TYPES = ["image/jpg", "image/jpeg", "image/gif", "image/png", "video/mp4", "video/x-m4v"]
MAX_FILE_SIZE_KB = {"image": 1024 * 5, "gif": 1024 * 15, "video": 1024 * 200}


def mime_types() -> list[str]:
	return list(MIME_TYPES)


def tz() -> ZoneInfo:
	try:
		return ZoneInfo(Settings.get("timezone") or "UTC")
	except Exception:
		return ZoneInfo("UTC")


def utc_now() -> datetime:
	return datetime.now(ZoneInfo("UTC"))


def as_utc(value) -> datetime | None:
	if not value:
		return None
	value = get_datetime(value)
	return value.replace(tzinfo=ZoneInfo("UTC")) if value.tzinfo is None else value.astimezone(ZoneInfo("UTC"))


def to_local(value) -> datetime | None:
	value = as_utc(value)
	return value.astimezone(tz()) if value else None


def convert_time_to_utc(value: str, timezone: str | None = None) -> datetime:
	local = get_datetime(value).replace(tzinfo=ZoneInfo(timezone) if timezone else tz())
	return local.astimezone(ZoneInfo("UTC")).replace(tzinfo=None)


def time_format() -> str:
	return "%H:%M" if int(Settings.get("time_format")) == 24 else "%I:%M%p"


def _fmt_time(value: datetime) -> str:
	text = value.strftime(time_format())
	return text.lower() if int(Settings.get("time_format")) != 24 else text


def date_time_format(value) -> str:
	local = to_local(value)
	date = f"{local.strftime('%b')} {local.day}"
	if local.year != datetime.now(tz()).year:
		date += f", {local.year}"
	return f"{date}, {_fmt_time(local)}"


def published_format(value) -> str:
	local = to_local(value)
	return f"{local.strftime('%a')}, {local.strftime('%b')} {local.day}, {_fmt_time(local)}"


def remove_html_tags(value: str | None) -> str:
	if not value:
		return ""
	return html.unescape(re.sub(r"<[^>]*>", "", value).strip())


def str_limit(value: str, limit: int, end: str = "...") -> str:
	return value if len(value) <= limit else value[:limit].rstrip() + end


def diff_for_humans(value) -> str:
	return frappe.utils.pretty_date(value)


def is_public_domain_url(url: str) -> bool:
	parsed = urlparse(url)
	host = parsed.hostname
	if not host or parsed.scheme not in ("http", "https"):
		return False
	try:
		ipaddress.ip_address(host)
		return False
	except ValueError:
		pass
	return host not in ("localhost",)


def is_hex_color(value: str | None) -> bool:
	return bool(value) and bool(re.fullmatch(r"#?([0-9a-fA-F]{3}|[0-9a-fA-F]{6})", value))


def new_uuid() -> str:
	import uuid

	return str(uuid.uuid4())
