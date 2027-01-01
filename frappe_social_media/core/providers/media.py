# Copyright (c) 2026, Abraham Kalungi
# License: AGPL-3.0. See license.txt

import os
import tempfile
from contextlib import contextmanager

import frappe
from frappe.utils import cint

from frappe_social_media.core import util

FIELDS = ["name", "uuid", "media_name", "mime_type", "disk", "path", "size", "conversions", "data"]


def local_file_path(path: str | None) -> str | None:
	if not path or "://" in path:
		return None
	path = path.split("?", 1)[0]
	if path.startswith("/private/files/"):
		return frappe.get_site_path(path.lstrip("/"))
	if path.startswith("/files/"):
		return frappe.get_site_path("public", path.lstrip("/"))
	return None


def absolute_url(path: str | None) -> str | None:
	if not path:
		return None
	return path if "://" in path else frappe.utils.get_url(path)


class PublicUrlRequired(Exception):
	pass


class MediaItem:
	def __init__(self, row: dict):
		self.id = cint(row.get("name"))
		self.uuid = row.get("uuid")
		self.name = row.get("media_name") or ""
		self.mime_type = row.get("mime_type") or ""
		self.disk = row.get("disk")
		self.path = row.get("path") or ""
		self._size = cint(row.get("size"))
		conversions = row.get("conversions")
		self.conversions = (frappe.parse_json(conversions) if isinstance(conversions, str) else conversions) or []

	def __getitem__(self, key):
		return getattr(self, key)

	def __repr__(self):
		return f"<MediaItem {self.id} {self.name} {self.mime_type}>"

	def is_image(self) -> bool:
		return self.mime_type.split("/", 1)[0] == "image"

	def is_image_gif(self) -> bool:
		return self.is_image() and self.mime_type.split("/", 1)[-1] == "gif"

	def is_video(self) -> bool:
		return self.mime_type.split("/", 1)[0] == "video"

	def is_external(self) -> bool:
		return self.disk == "external_media"

	def get_conversion(self, name: str) -> dict | None:
		return next((c for c in self.conversions if c.get("name") == name), None)

	def _path(self, conversion: str | None = None) -> str | None:
		if conversion:
			c = self.get_conversion(conversion)
			return c.get("path") if c else None
		return self.path

	def get_url(self, conversion: str | None = None) -> str | None:
		return absolute_url(self._path(conversion))

	def public_url(self, conversion: str | None = None) -> str:
		url = self.get_url(conversion)
		if (not url or not url.startswith("https://") or not util.is_public_domain_url(url)
			or "/private/files/" in url):
			raise PublicUrlRequired(
				f"File {self.name}: the network fetches media from this site, so the site must be reachable "
				f"from the internet over https (the file address is {url or 'missing'})."
			)
		return url

	def public_jpeg_url(self) -> str:
		url = self.public_url()
		if self.mime_type in ("image/jpeg", "image/jpg") or self.is_external() or not self.is_image():
			return url
		if self.get_conversion("jpeg"):
			return self.public_url("jpeg")

		import io

		from PIL import Image

		from frappe_social_media.core.media import _suffixed, save_public_file

		data = self.read_bytes()
		if not data:
			raise FileNotFoundError(f"File {self.name} could not be read.")
		with Image.open(io.BytesIO(data)) as image:
			image.seek(0)
			rgba = image.convert("RGBA")
			flat = Image.new("RGB", rgba.size, (255, 255, 255))
			flat.paste(rgba, mask=rgba.split()[-1])
			buffer = io.BytesIO()
			flat.save(buffer, "JPEG", quality=92)
		file_doc = save_public_file(_suffixed(self.filename, "jpeg", "jpg"), buffer.getvalue())
		self.conversions.append({"disk": "public", "name": "jpeg", "path": file_doc.file_url, "file": file_doc.name})
		if self.id:
			frappe.db.set_value("Social Media Asset", self.id, "conversions", frappe.as_json(self.conversions),
				update_modified=False)
		return self.public_url("jpeg")

	def local_path(self, conversion: str | None = None) -> str | None:
		path = local_file_path(self._path(conversion))
		return path if path and os.path.exists(path) else None

	@property
	def size(self) -> int:
		if self._size:
			return self._size
		path = self.local_path()
		if path:
			self._size = os.path.getsize(path)
		else:
			self._size = len(self.read_bytes() or b"")
		return self._size

	@property
	def filename(self) -> str:
		return os.path.basename((self._path() or "").split("?", 1)[0]) or self.name or "file"

	def _download(self, url: str) -> bytes | None:
		if not url or not util.is_public_domain_url(url):
			return None
		import requests

		response = requests.get(url, timeout=60)
		response.raise_for_status()
		return response.content

	def read_bytes(self, conversion: str | None = None) -> bytes | None:
		path = self.local_path(conversion)
		if path:
			with open(path, "rb") as f:
				return f.read()
		source = self._path(conversion)
		if source and "://" in source:
			return self._download(source)
		if source and source.startswith("/"):
			return self._download(absolute_url(source))
		return None

	@contextmanager
	def open(self, conversion: str | None = None):
		path = self.local_path(conversion)
		if path:
			with open(path, "rb") as f:
				yield f
			return
		data = self.read_bytes(conversion)
		if data is None:
			raise FileNotFoundError(f"File {self.name} could not be read.")
		with tempfile.TemporaryFile() as f:
			f.write(data)
			f.seek(0)
			yield f


def format_media(ids) -> list[MediaItem]:
	ids = [str(i) for i in ids or [] if str(i).strip()]
	if not ids:
		return []
	rows = {str(r["name"]): r for r in frappe.get_all("Social Media Asset", filters={"name": ["in", ids]}, fields=FIELDS)}
	return [MediaItem(rows[i]) for i in ids if i in rows]
