# Copyright (c) 2026, Abraham Kalungi
# License: AGPL-3.0. See license.txt

import os
import re
from functools import lru_cache

import frappe
import requests
from PIL import ImageFont

GOOGLE_FONTS = "https://raw.githubusercontent.com/google/fonts/main/{licence}/{folder}/{file}"
LICENCES = ("ofl", "apache", "ufl")
MISS_KEY = "social_font_miss"
MISS_SECONDS = 24 * 60 * 60
TIMEOUT = 10
MAX_FONT_BYTES = 8 * 1024 * 1024
DEFAULT_FAMILY = "Inter"

SYSTEM = {
	"sans": {
		"regular": ["/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf", "/usr/share/fonts/truetype/freefont/FreeSans.ttf"],
		"bold": ["/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf", "/usr/share/fonts/truetype/freefont/FreeSansBold.ttf"],
	},
	"serif": {
		"regular": ["/usr/share/fonts/truetype/liberation/LiberationSerif-Regular.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf", "/usr/share/fonts/truetype/freefont/FreeSerif.ttf"],
		"bold": ["/usr/share/fonts/truetype/liberation/LiberationSerif-Bold.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf", "/usr/share/fonts/truetype/freefont/FreeSerifBold.ttf"],
	},
	"mono": {
		"regular": ["/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf", "/usr/share/fonts/truetype/liberation/LiberationMono-Regular.ttf", "/usr/share/fonts/truetype/freefont/FreeMono.ttf"],
		"bold": ["/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf", "/usr/share/fonts/truetype/liberation/LiberationMono-Bold.ttf", "/usr/share/fonts/truetype/freefont/FreeMonoBold.ttf"],
	},
}

SERIF_WORDS = ("serif", "playfair", "merriweather", "lora", "garamond", "georgia", "times", "baskerville",
	"crimson", "bodoni", "didot", "caslon", "cormorant", "prata", "spectral", "fraunces", "dm serif", "slab",
	"libre caslon", "abril", "cinzel", "eb garamond", "noto serif", "source serif", "pt serif", "domine")
MONO_WORDS = ("mono", "code", "courier", "typewriter", "special elite")

WEIGHTS = {"thin": 100, "light": 300, "regular": 400, "normal": 400, "medium": 500, "semibold": 600,
	"bold": 700, "extrabold": 800, "black": 900}


def weight_value(weight) -> int:
	if isinstance(weight, int | float):
		return max(100, min(900, int(weight)))
	return WEIGHTS.get(str(weight or "regular").lower().replace("-", "").replace(" ", ""), 400)


def style_of(family: str) -> str:
	name = (family or "").lower()
	if any(word in name for word in MONO_WORDS):
		return "mono"
	if "sans" not in name and any(word in name for word in SERIF_WORDS):
		return "serif"
	return "sans"


def cache_dir() -> str:
	path = os.path.abspath(frappe.get_site_path("private", "social_fonts"))
	os.makedirs(path, exist_ok=True)
	return path


def folder_of(family: str) -> str:
	return re.sub(r"[^a-z0-9]", "", (family or "").lower())


def _get(url: str) -> bytes | None:
	try:
		response = requests.get(url, timeout=TIMEOUT)
	except requests.RequestException:
		return None
	if response.status_code != 200 or len(response.content) > MAX_FONT_BYTES:
		return None
	return response.content


def _metadata(folder: str) -> tuple[str, str] | None:
	for licence in LICENCES:
		text = _get(GOOGLE_FONTS.format(licence=licence, folder=folder, file="METADATA.pb"))
		if text:
			return licence, text.decode("utf-8", "ignore")
	return None


def _entries(metadata: str) -> list[dict]:
	entries = []
	for block in re.findall(r"fonts \{(.*?)\n\}", metadata, re.DOTALL):
		style = re.search(r'style: "(\w+)"', block)
		weight = re.search(r"weight: (\d+)", block)
		filename = re.search(r'filename: "([^"]+)"', block)
		if filename:
			entries.append({
				"style": style.group(1) if style else "normal",
				"weight": int(weight.group(1)) if weight else 400,
				"filename": filename.group(1),
			})
	return entries


def download(family: str, weight: int) -> str | None:
	folder = folder_of(family)
	if not folder:
		return None
	miss = f"{MISS_KEY}:{folder}"
	if frappe.cache.get_value(miss):
		return None
	directory = cache_dir()
	found = _metadata(folder)
	if not found:
		frappe.cache.set_value(miss, 1, expires_in_sec=MISS_SECONDS)
		return None
	licence, metadata = found
	entries = [e for e in _entries(metadata) if e["style"] == "normal"] or _entries(metadata)
	if not entries:
		frappe.cache.set_value(miss, 1, expires_in_sec=MISS_SECONDS)
		return None
	entry = min(entries, key=lambda e: abs(e["weight"] - weight))
	path = os.path.join(directory, entry["filename"].replace("/", "_"))
	if os.path.exists(path):
		return path
	content = _get(GOOGLE_FONTS.format(licence=licence, folder=folder, file=entry["filename"]))
	if not content:
		frappe.cache.set_value(miss, 1, expires_in_sec=MISS_SECONDS)
		return None
	with open(path, "wb") as file:
		file.write(content)
	return path


def cached(family: str, weight: int) -> str | None:
	folder = folder_of(family)
	directory = os.path.abspath(frappe.get_site_path("private", "social_fonts"))
	if not folder or not os.path.isdir(directory):
		return None
	candidates = [name for name in os.listdir(directory) if folder_of(name.split("[")[0].split("-")[0]) == folder]
	if not candidates:
		return None
	variable = [name for name in candidates if "[" in name]
	if variable:
		return os.path.join(directory, variable[0])
	label = "bold" if weight >= 600 else "regular"
	best = next((name for name in candidates if label in name.lower()), None)
	return os.path.join(directory, best) if best else None


def system_font(style: str, weight: int) -> str | None:
	label = "bold" if weight >= 600 else "regular"
	return next((path for path in SYSTEM[style][label] if os.path.exists(path)), None)


def resolve(family: str | None, weight=400) -> tuple[str | None, bool]:
	return _resolve(frappe.local.site, (family or DEFAULT_FAMILY).strip(), weight_value(weight))


@lru_cache(maxsize=128)
def _resolve(site: str, family: str, value: int) -> tuple[str | None, bool]:
	path = cached(family, value)
	if not path:
		path = download(family, value)
	if path:
		return path, True
	return system_font(style_of(family), value), False


def clear_cache():
	_resolve.cache_clear()
	_load.cache_clear()


@lru_cache(maxsize=256)
def _load(path: str | None, size: int, weight: int):
	if not path:
		return ImageFont.load_default(size)
	font = ImageFont.truetype(path, size)
	if "[" in os.path.basename(path):
		try:
			axes = font.get_variation_axes()
			values = []
			for axis in axes:
				name = axis.get("name")
				name = name.decode() if isinstance(name, bytes) else str(name or "")
				if name.lower() in ("weight", "wght"):
					values.append(max(axis["minimum"], min(axis["maximum"], weight)))
				else:
					values.append(axis.get("default", axis["minimum"]))
			font.set_variation_by_axes(values)
		except OSError:
			pass
	return font


def font(family: str | None, size: int, weight=400):
	path, _exact = resolve(family, weight)
	return _load(path, max(1, int(size)), weight_value(weight))
