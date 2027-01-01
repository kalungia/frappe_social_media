# Copyright (c) 2026, Abraham Kalungi
# License: AGPL-3.0. See license.txt

import io
import json
import os
import secrets
import shutil
import subprocess
import tempfile

import filetype
import frappe
from frappe.utils import cint

from frappe_social_media.core import util

DOCTYPE = "Social Media Asset"
PUBLIC_DISK = "public"
EXTERNAL_DISK = "external_media"

THUMB_WIDTH = 430
VIDEO_THUMB_AT_SECOND = 5

_EXTENSIONS = {
	"image/jpeg": "jpg",
	"image/jpg": "jpg",
	"image/png": "png",
	"image/gif": "gif",
	"image/webp": "webp",
	"video/mp4": "mp4",
	"video/x-m4v": "m4v",
	"video/quicktime": "mov",
}


def guess_mime_type(content: bytes, filename: str | None = None) -> str | None:
	kind = filetype.guess(content[:8192])
	if kind:
		return kind.mime
	if filename:
		import mimetypes

		return mimetypes.guess_type(filename)[0]
	return None


def mime_group(mime_type: str | None) -> str:
	return (mime_type or "").split("/", 1)[0]


def is_image(mime_type: str | None) -> bool:
	return mime_group(mime_type) == "image"


def is_gif(mime_type: str | None) -> bool:
	return is_image(mime_type) and mime_type.split("/", 1)[1] == "gif"


def is_video(mime_type: str | None) -> bool:
	return mime_group(mime_type) == "video"


def max_file_size_kb(mime_type: str | None) -> int:
	size = 0
	if is_image(mime_type):
		size = util.MAX_FILE_SIZE_KB["image"]
	if is_gif(mime_type):
		size = util.MAX_FILE_SIZE_KB["gif"]
	if is_video(mime_type):
		size = util.MAX_FILE_SIZE_KB["video"]
	return size


def hash_name(mime_type: str | None) -> str:
	name = secrets.token_urlsafe(30)[:40].replace("-", "x").replace("_", "y")
	ext = _EXTENSIONS.get(mime_type or "")
	return f"{name}.{ext}" if ext else name


def save_public_file(file_name: str, content: bytes) -> "frappe.model.document.Document":
	file_doc = frappe.get_doc({
		"doctype": "File",
		"file_name": file_name,
		"content": content,
		"is_private": 0,
	})
	file_doc.flags.skip_file_size_check = True
	file_doc.insert(ignore_permissions=True)
	return file_doc


def file_disk_path(file_url: str) -> str:
	return frappe.get_site_path("public", file_url.lstrip("/"))


def delete_file(file_name: str | None = None, file_url: str | None = None):
	if not file_name and file_url:
		file_name = frappe.db.get_value("File", {"file_url": file_url}, "name")
	if file_name and frappe.db.exists("File", file_name):
		frappe.delete_doc("File", file_name, ignore_permissions=True, force=True)


def _suffixed(file_name: str, suffix: str, extension: str | None = None) -> str:
	stem, ext = os.path.splitext(file_name)
	ext = extension or ext.lstrip(".")
	return f"{stem}-{suffix}.{ext}" if ext else f"{stem}-{suffix}"


class MediaConversion:
	engine = ""

	def __init__(self, name: str):
		self.name = name

	def can_perform(self, mime_type: str) -> bool:
		raise NotImplementedError

	def handle(self, file_doc, content: bytes, mime_type: str) -> dict | None:
		raise NotImplementedError

	def perform(self, file_doc, content: bytes, mime_type: str) -> dict | None:
		if not self.can_perform(mime_type):
			return None
		try:
			return self.handle(file_doc, content, mime_type)
		except Exception:
			frappe.log_error(title=f"Social Media: {self.engine} conversion failed")
			return None

	def _data(self, thumb_doc) -> dict:
		return {
			"engine": self.engine,
			"path": thumb_doc.file_url,
			"disk": PUBLIC_DISK,
			"name": self.name,
			"file": thumb_doc.name,
		}


class MediaImageResizeConversion(MediaConversion):
	engine = "ImageResize"

	def __init__(self, name: str, width: int | None = None, height: int | None = None):
		super().__init__(name)
		self.width = width
		self.height = height

	def can_perform(self, mime_type):
		return is_image(mime_type) and not is_gif(mime_type)

	def handle(self, file_doc, content, mime_type):
		from PIL import Image, ImageOps

		image = Image.open(io.BytesIO(content))
		fmt = image.format or "PNG"
		image = ImageOps.exif_transpose(image)

		width, height = image.size
		ratio = min(
			(self.width / width) if self.width else 1,
			(self.height / height) if self.height else 1,
			1,
		)
		if ratio < 1:
			image = image.resize((max(1, round(width * ratio)), max(1, round(height * ratio))), Image.Resampling.LANCZOS)

		if fmt == "JPEG" and image.mode not in ("RGB", "L"):
			image = image.convert("RGB")
		buffer = io.BytesIO()
		image.save(buffer, format=fmt, **({"quality": 85} if fmt == "JPEG" else {}))

		thumb = save_public_file(_suffixed(file_doc.file_name, self.name), buffer.getvalue())
		return self._data(thumb)


class MediaVideoThumbConversion(MediaConversion):
	engine = "VideoThumb"

	def __init__(self, name: str, at_second: float = 0):
		super().__init__(name)
		self.at_second = at_second

	def can_perform(self, mime_type):
		return is_video(mime_type) and bool(shutil.which(_ffmpeg()) and shutil.which(_ffprobe()))

	def handle(self, file_doc, content, mime_type):
		with tempfile.TemporaryDirectory(prefix="social-media-") as tmp:
			source = os.path.join(tmp, "source")
			target = os.path.join(tmp, "thumb.jpg")
			with open(source, "wb") as f:
				f.write(content)

			duration = _video_duration(source)
			seconds = min(self.at_second, int(duration)) if (duration > 0 and self.at_second > 0) else 0

			_extract_frame(source, target, seconds)
			if seconds and not os.path.exists(target):
				_extract_frame(source, target, 0)
			if not os.path.exists(target):
				return None

			with open(target, "rb") as f:
				thumb = save_public_file(_suffixed(file_doc.file_name, self.name, "jpg"), f.read())
		return self._data(thumb)


def _ffmpeg() -> str:
	return frappe.conf.get("social_media_ffmpeg_path") or "ffmpeg"


def _ffprobe() -> str:
	return frappe.conf.get("social_media_ffprobe_path") or "ffprobe"


def _video_duration(path: str) -> float:
	result = subprocess.run(
		[_ffprobe(), "-v", "error", "-show_entries", "format=duration", "-of", "json", path],
		capture_output=True, timeout=60, check=False,
	)
	try:
		return float(json.loads(result.stdout or b"{}").get("format", {}).get("duration") or 0)
	except (ValueError, TypeError):
		return 0


def _extract_frame(source: str, target: str, seconds: float):
	subprocess.run(
		[_ffmpeg(), "-y", "-v", "error", "-ss", str(seconds), "-i", source, "-frames:v", "1", "-q:v", "2", target],
		capture_output=True, timeout=120, check=False,
	)


def default_conversions() -> list[MediaConversion]:
	return [
		MediaImageResizeConversion("thumb", width=THUMB_WIDTH),
		MediaVideoThumbConversion("thumb", at_second=VIDEO_THUMB_AT_SECOND),
	]


class MediaUploader:

	def __init__(self, content: bytes, name: str, mime_type: str | None = None):
		self.content = content
		self.name = name
		self.mime_type = mime_type or guess_mime_type(content, name) or "application/octet-stream"
		self._conversions: list[MediaConversion] = []

	def conversions(self, conversions: list[MediaConversion]) -> "MediaUploader":
		self._conversions = conversions
		return self

	def upload(self) -> dict:
		file_doc = save_public_file(hash_name(self.mime_type), self.content)
		size = len(self.content)
		return {
			"media_name": self.name,
			"mime_type": self.mime_type,
			"size": size,
			"size_total": size,
			"disk": PUBLIC_DISK,
			"path": file_doc.file_url,
			"file": file_doc.name,
			"conversions": self._perform_conversions(file_doc),
		}

	def _perform_conversions(self, file_doc) -> list[dict]:
		results = []
		for conversion in self._conversions:
			data = conversion.perform(file_doc, self.content, self.mime_type)
			if data:
				results.append(data)
		return results

	def upload_and_insert(self):
		values = self.upload()
		doc = frappe.get_doc({
			"doctype": DOCTYPE,
			"uuid": util.new_uuid(),
			**values,
			"conversions": frappe.as_json(values["conversions"]),
		})
		doc.insert(ignore_permissions=True)
		return doc


def _json(value, default=None):
	if value in (None, ""):
		return default
	return frappe.parse_json(value) if isinstance(value, str) else value


def delete_media_files(doc):
	if doc.disk == EXTERNAL_DISK:
		return
	delete_file(doc.file, doc.path)
	for conversion in _json(doc.conversions, []) or []:
		if conversion.get("disk") != EXTERNAL_DISK:
			delete_file(conversion.get("file"), conversion.get("path"))


def remove_media_from_versions(media_id):
	media_id = str(media_id)
	rows = frappe.get_all(
		"Social Post Version",
		filters={"content": ["like", f"%{media_id}%"]},
		fields=["name", "content"],
	)
	for row in rows:
		content = _json(row.content, []) or []
		changed = False
		for item in content:
			media = item.get("media") or []
			kept = [m for m in media if str(m) != media_id]
			if len(kept) != len(media):
				item["media"] = kept
				changed = True
		if changed:
			frappe.db.set_value("Social Post Version", row.name, "content", frappe.as_json(content), update_modified=False)


def delete_media(media_id) -> bool:
	name = cint(media_id)
	if not name or not frappe.db.exists(DOCTYPE, name):
		return False
	doc = frappe.get_doc(DOCTYPE, name)
	remove_media_from_versions(doc.name)
	delete_media_files(doc)
	frappe.delete_doc(DOCTYPE, doc.name, ignore_permissions=True, force=True)
	return True
