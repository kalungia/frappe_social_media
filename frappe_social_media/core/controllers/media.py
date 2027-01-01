# Copyright (c) 2026, Abraham Kalungi
# License: AGPL-3.0. See license.txt

import random
from urllib.parse import urljoin, urlsplit

import frappe
import requests
from frappe.utils import cint

from frappe_social_media.core import media as media_lib
from frappe_social_media.core import util
from frappe_social_media.core.resources import MEDIA_FIELDS, media_resource
from frappe_social_media.core.services import ServiceManager
from frappe_social_media.inertia import Json, NoContent, Page, ValidationError, abort
from frappe_social_media.inertia.routes import PREFIX

DOCTYPE = media_lib.DOCTYPE
PER_PAGE = 30
HTTP_TIMEOUT = 30

EXTERNAL_MEDIA_TERMS = ["social", "mix", "content", "popular", "viral", "trend", "light", "marketing",
	"self-hosted", "ambient", "writer", "technology"]

UNSPLASH_ENDPOINT = "https://api.unsplash.com"
GIPHY_ENDPOINT = "https://api.giphy.com/v1"


def _row(name) -> dict:
	row = frappe.db.get_value(DOCTYPE, name, MEDIA_FIELDS, as_dict=True)
	if not row:
		abort(404, "Not Found")
	return row


def index(request):
	return Page("Media", {
		"is_configured_service": ServiceManager.is_active(ServiceManager.names("media")),
	})


def update(request):
	name = request.input("name")
	if name is None or (isinstance(name, str) and not name.strip()):
		raise ValidationError({"name": "The name field is required."})
	if not isinstance(name, str):
		raise ValidationError({"name": "The name field must be a string."})
	if len(name) > 255:
		raise ValidationError({"name": "The name field must not be greater than 255 characters."})

	media_id = cint(request.route("media"))
	if not media_id or not frappe.db.exists(DOCTYPE, media_id):
		abort(404, "Not Found")
	frappe.db.set_value(DOCTYPE, media_id, "media_name", name.strip())
	return Json(media_resource(_row(media_id)))


def destroy(request):
	items = request.input("items")
	if not items:
		raise ValidationError({"items": "The items field is required."})
	if not isinstance(items, list):
		raise ValidationError({"items": "The items field must be an array."})
	for media_id in items:
		media_lib.delete_media(media_id)
	return NoContent()


def upload(request):
	storage = request.file("file")
	if not storage or not getattr(storage, "filename", None):
		raise ValidationError({"file": "File is required"})

	content = storage.read()
	mime_type = media_lib.guess_mime_type(content, storage.filename)

	if mime_type not in util.MIME_TYPES:
		raise ValidationError({"file": f"The file field must be a file of type: {', '.join(util.MIME_TYPES)}."})

	max_kb = media_lib.max_file_size_kb(mime_type)
	if len(content) > max_kb * 1024:
		file_type = "image" if media_lib.is_image(mime_type) else "video"
		max_mb = max_kb / 1024
		raise ValidationError({"file": f"The {file_type} must not be greater than {max_mb:g}MB."})

	doc = (
		media_lib.MediaUploader(content, storage.filename, mime_type)
		.conversions(media_lib.default_conversions())
		.upload_and_insert()
	)
	return Json(media_resource(_row(doc.name)))


_SORTS = {
	"newest": "`creation` desc, `name` desc",
	"oldest": "`creation` asc, `name` asc",
	"name": "`media_name` asc, `name` desc",
	"size": "`size` desc, `name` desc",
}
_TYPES = ("image", "gif", "video")


def _type_conditions(value) -> str | None:
	values = value if isinstance(value, list) else [value]
	types = [t for t in _TYPES if t in values]
	if not types:
		return None
	parts = {
		"image": "(`mime_type` like 'image/%%' and `mime_type` != 'image/gif')",
		"gif": "`mime_type` = 'image/gif'",
		"video": "`mime_type` like 'video/%%'",
	}
	return "(" + " or ".join(parts[t] for t in types) + ")"


def fetch_uploads(request):
	page = max(1, cint(request.input("page", 1)) or 1)

	conditions, values = [], {}
	media_type = request.input("type")
	if media_type not in (None, "", []):
		if condition := _type_conditions(media_type):
			conditions.append(condition)
	keyword = request.input("keyword")
	if isinstance(keyword, str) and keyword.strip():
		conditions.append("`media_name` like %(keyword)s")
		values["keyword"] = f"%{keyword.lower()}%"

	sort = request.input("sort")
	order_by = _SORTS.get(sort if isinstance(sort, str) else "newest", _SORTS["newest"])

	where = f"where {' and '.join(conditions)}" if conditions else ""
	rows = frappe.db.sql(
		f"""select {', '.join(f'`{f}`' for f in MEDIA_FIELDS)} from `tab{DOCTYPE}` {where}
		order by {order_by}
		limit %(limit)s offset %(offset)s""",
		{**values, "limit": PER_PAGE + 1, "offset": (page - 1) * PER_PAGE},
		as_dict=True,
	)
	has_more = len(rows) > PER_PAGE
	rows = rows[:PER_PAGE]

	path = f"/{PREFIX}/media/fetch/uploaded"
	return Json({
		"data": [media_resource(r) for r in rows],
		"links": {
			"first": f"{path}?page=1",
			"last": None,
			"prev": f"{path}?page={page - 1}" if page > 1 else None,
			"next": f"{path}?page={page + 1}" if has_more else None,
		},
		"meta": {
			"current_page": page,
			"current_page_url": f"{path}?page={page}",
			"from": (page - 1) * PER_PAGE + 1 if rows else None,
			"path": path,
			"per_page": PER_PAGE,
			"to": (page - 1) * PER_PAGE + len(rows) if rows else None,
		},
	})


def _external_media(name, mime_type, url, thumb_url, media_id, credit_url, download_data) -> dict:
	row = {
		"name": media_id,
		"media_name": name,
		"mime_type": mime_type,
		"disk": media_lib.EXTERNAL_DISK,
		"path": url,
		"conversions": [{"disk": "stock", "name": "thumb", "path": thumb_url}],
	}
	return media_resource(row, {"credit_url": credit_url, "download_data": download_data})


def _external_collection(items: list[dict], page: int) -> Json:
	return Json({"data": items, "links": {"next": f"?page={page + 1}" if items else None}})


def _external_error(message: str) -> Json:
	return Json({"data": [], "links": {"next": None}, "error": message})


class ExternalMediaError(Exception):
	pass


def _get_json(url: str, params: dict, service: str = "") -> dict:
	try:
		response = requests.get(url, params=params, timeout=HTTP_TIMEOUT)
	except requests.RequestException:
		frappe.log_error(title=f"Social Media: {service or 'external media'} request failed")
		raise ExternalMediaError(f"Couldn't reach {service or 'the media service'}. Try again in a moment.")
	try:
		data = response.json() if response.content else {}
	except ValueError:
		data = {}
	if response.status_code in (401, 403):
		raise ExternalMediaError(_refused_message(service))
	if not response.ok:
		detail = ""
		if isinstance(data, dict):
			errors = data.get("errors") or data.get("message") or (data.get("meta") or {}).get("msg")
			detail = errors[0] if isinstance(errors, list) and errors else errors if isinstance(errors, str) else ""
		frappe.log_error(title=f"Social Media: {service} returned {response.status_code}", message=response.text[:1000])
		raise ExternalMediaError(f"{service} returned an error{': ' + detail if detail else ''}. Try again in a moment.")
	return data


def _refused_message(service: str) -> str:
	if service == "Unsplash":
		return (
			"Unsplash refused the key. In Admin › Services › Unsplash, paste the Access Key "
			"from your Unsplash app, not the Secret key."
		)
	return f"{service} refused the API key. Check it in Admin › Services › {service}."


def check_unsplash_key(access_key: str) -> str | None:
	try:
		_get_json(f"{UNSPLASH_ENDPOINT}/photos", {"client_id": access_key, "per_page": 1}, "Unsplash")
	except ExternalMediaError as error:
		message = str(error)
		return message if "refused" in message else None
	return None


def unsplash_client_id() -> str:
	client_id = ServiceManager.get("unsplash", "configuration.client_id")
	if not client_id:
		abort(403, "Unsplash is not configured.")
	return client_id


def search_unsplash(client_id: str, keyword: str, page: int = 1, per_page: int = PER_PAGE) -> list[dict]:
	result = _get_json(f"{UNSPLASH_ENDPOINT}/search/photos", {
		"client_id": client_id,
		"query": keyword or random.choice(EXTERNAL_MEDIA_TERMS),
		"page": page,
		"per_page": per_page,
	}, "Unsplash")
	items = result.get("results") if isinstance(result, dict) else None
	return items or []


def fetch_stock(request):
	client_id = unsplash_client_id()
	page = max(1, cint(request.input("page", 1)) or 1)
	keyword = request.input("keyword") or ""
	try:
		items = search_unsplash(client_id, keyword, page)
	except ExternalMediaError as error:
		return _external_error(str(error))

	media = [
		_external_media(
			name=item["user"]["name"],
			mime_type="image/jpeg",
			url=item["urls"]["regular"],
			thumb_url=item["urls"]["thumb"],
			media_id=item["id"],
			credit_url=item["user"]["links"]["html"],
			download_data={"download_location": item["links"]["download_location"]},
		)
		for item in items
	]
	return _external_collection(media, page)


def fetch_gifs(request):
	client_id = ServiceManager.get("giphy", "configuration.client_id")
	if not client_id:
		abort(403)
	page = max(1, cint(request.input("page", 1)) or 1)
	keyword = request.input("keyword") or ""
	try:
		result = _get_json(f"{GIPHY_ENDPOINT}/gifs/search", {
			"api_key": client_id,
			"q": keyword or random.choice(EXTERNAL_MEDIA_TERMS),
			"limit": PER_PAGE,
			"offset": (page - 1) * PER_PAGE,
		}, "Giphy")
	except ExternalMediaError as error:
		return _external_error(str(error))
	items = result.get("data") if isinstance(result, dict) else None

	media = [
		_external_media(
			name=item.get("title") or "",
			mime_type="image/gif",
			url=item["images"]["original"]["url"],
			thumb_url=item["images"]["fixed_height"]["url"],
			media_id=item["id"],
			credit_url=item.get("url") or "",
			download_data="false",
		)
		for item in items or []
	]
	return _external_collection(media, page)


def _blank(value) -> bool:
	return value in (None, "", "0", 0, False, [], {})


def _validate_download(request) -> tuple[str, list[dict]]:
	source = request.input("from")
	if _blank(source):
		raise ValidationError({"from": "The from field is required."})
	if source not in ("stock", "gifs"):
		raise ValidationError({"from": "The selected from is invalid."})

	items = request.input("items")
	if _blank(items):
		raise ValidationError({"items": "The items field is required."})
	if not isinstance(items, list):
		raise ValidationError({"items": "The items field must be an array."})

	valid_keys = ("id", "url", "download_data")
	for item in items:
		if not isinstance(item, dict):
			raise ValidationError({"items": "The items field must be an array."})
		extra = [k for k in item if k not in valid_keys]
		if extra:
			raise ValidationError({"items": f"The items item contains invalid keys: {', '.join(extra)}"})
		for key in valid_keys:
			if _blank(item.get(key)):
				raise ValidationError({"items": f'The items item must have a non-empty "{key}" key.'})
		if not isinstance(item["url"], str) or not util.is_public_domain_url(item["url"]):
			raise ValidationError({"items": "The items contains non-public domain URLs."})
	return source, items


def _download(url: str, max_bytes: int) -> bytes:
	for _hop in range(5):
		with requests.get(url, timeout=HTTP_TIMEOUT, stream=True, allow_redirects=False) as response:
			if response.is_redirect:
				url = urljoin(url, response.headers.get("location", ""))
				if not util.is_public_domain_url(url):
					raise ValueError("Redirect to a non-public URL")
				continue
			response.raise_for_status()
			chunks, size = [], 0
			for chunk in response.iter_content(64 * 1024):
				size += len(chunk)
				if size > max_bytes:
					raise ValueError("File too large")
				chunks.append(chunk)
			return b"".join(chunks)
	raise ValueError("Too many redirects")


def download_external(request):
	source, items = _validate_download(request)
	max_bytes = max(util.MAX_FILE_SIZE_KB.values()) * 1024

	media = []
	for item in items:
		try:
			content = _download(item["url"], max_bytes)
		except (requests.RequestException, ValueError):
			frappe.log_error(title="Social Media: downloading external media failed")
			abort(500, "Error downloading media.")

		try:
			doc = save_media(content)
		except ValueError:
			abort(422, "The downloaded file is not a supported media file.")
		if source == "stock":
			_download_action_stock(item)
		media.append(media_resource(_row(doc.name)))

	return Json(media)


def save_media(content: bytes, name: str | None = None):
	mime_type = media_lib.guess_mime_type(content)
	if mime_type not in util.MIME_TYPES or len(content) > media_lib.max_file_size_kb(mime_type) * 1024:
		raise ValueError("Not a supported media file")
	return (
		media_lib.MediaUploader(content, name or media_lib.hash_name(mime_type), mime_type)
		.conversions([media_lib.MediaImageResizeConversion("thumb", width=media_lib.THUMB_WIDTH)])
		.upload_and_insert()
	)


def download_media(url: str):
	if not util.is_public_domain_url(url):
		raise ValueError("Not a public URL")
	return _download(url, max(util.MAX_FILE_SIZE_KB.values()) * 1024)


def _download_action_stock(item: dict):
	data = item.get("download_data")
	location = data.get("download_location") if isinstance(data, dict) else None
	if location:
		frappe.enqueue(
			"frappe_social_media.core.controllers.media.trigger_unsplash_download",
			download_location=location,
			enqueue_after_commit=True,
		)


def trigger_unsplash_download(download_location: str):
	client_id = ServiceManager.get("unsplash", "configuration.client_id")
	if not client_id:
		return
	parts = urlsplit(download_location)
	url = f"{UNSPLASH_ENDPOINT}{parts.path}" + (f"?{parts.query}" if parts.query else "")
	try:
		_get_json(url, {"client_id": client_id}, "Unsplash")
	except ExternalMediaError:
		pass
