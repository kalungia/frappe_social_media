# Copyright (c) 2026, Abraham Kalungi
# License: AGPL-3.0. See license.txt

import copy
import math
import random
import re
import zlib

import frappe
from frappe.utils import cint
from PIL import Image, ImageChops, ImageColor, ImageDraw, ImageFilter, ImageStat

from frappe_social_media.core import fonts, photo
from frappe_social_media.core import media as media_lib
from frappe_social_media.core.photo import SIZES, PhotoError

DOCTYPE = media_lib.DOCTYPE
STORY_SAFE = 0.14
STORY_RATIO = 1.7
SIDE_SAFE = 0.04
MAX_LAYERS = 40
MIN_TEXT = 12
MAX_TEXT_CHARS = 600
GOOD_CONTRAST = 4.5
LARGE_CONTRAST = 3.0
SMALL_TEXT = 0.022
BODY_MAX = 0.05

TOKENS = ("primary", "secondary", "accent", "dark", "light")
TOKEN_WORDS = {
	"primary": ("primary", "main", "brand"),
	"secondary": ("secondary", "second"),
	"accent": ("accent", "highlight", "button", "cta", "link"),
	"dark": ("dark", "text", "ink", "black"),
	"light": ("light", "background", "bg", "white", "paper"),
}
FALLBACK = {"primary": "#1F2937", "secondary": "#4B5563", "accent": "#F59E0B", "dark": "#111827", "light": "#F9FAFB"}

LAYER_KEYS = {
	"text": {"id", "type", "text", "font", "weight", "size", "color", "align", "valign", "box", "line_height",
		"max_lines", "highlight", "case", "letter_spacing", "opacity", "shadow"},
	"image": {"id", "type", "media", "box", "fit", "focus", "opacity", "radius", "align", "shadow", "look"},
	"shape": {"id", "type", "shape", "box", "fill", "stroke", "opacity", "radius", "shadow", "dash", "seed",
		"from", "to", "curve", "head"},
	"chips": {"id", "type", "items", "rows", "offsets", "row_gap", "box", "font", "weight", "size", "fill", "color", "stroke", "radius", "gap",
		"align", "highlight", "highlight_fill", "highlight_color", "stagger", "opacity", "shadow"},
}
MAX_CHIPS = 40
LOW_COVERAGE = 0.3
SHAPES = ("rect", "rounded", "circle", "line", "dashed", "barcode", "arrow")
BACKGROUND_KEYS = {"color", "gradient", "angle", "photo", "fit", "focus", "overlay", "blur", "look", "texture", "zoom"}
SPEC_KEYS = {"size", "background", "layers", "name"}


class SpecError(ValueError):
	pass


def is_story(size: tuple[int, int]) -> bool:
	return size[1] / size[0] >= STORY_RATIO


def luminance(rgb) -> float:
	def channel(c):
		c = c / 255
		return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4

	r, g, b = rgb[:3]
	return 0.2126 * channel(r) + 0.7152 * channel(g) + 0.0722 * channel(b)


def contrast(a, b) -> float:
	la, lb = sorted((luminance(a), luminance(b)), reverse=True)
	return (la + 0.05) / (lb + 0.05)


def brand_colors_set() -> bool:
	from frappe_social_media.ai.brand_kit import get_kit

	return any(parse_hex(row.hex) for row in (get_kit().colors or []))


def brand_palette() -> dict[str, str]:
	from frappe_social_media.ai.brand_kit import get_kit

	rows = [row for row in (get_kit().colors or []) if parse_hex(row.hex)]
	chosen, used = {}, set()
	for token in TOKENS:
		for index, row in enumerate(rows):
			words = f"{row.role or ''} {row.color_name or ''}".lower()
			if index not in used and any(re.search(rf"\b{word}\b", words) for word in TOKEN_WORDS[token]):
				chosen[token], _ = row.hex, used.add(index)
				break
	colored = [(i, r) for i, r in enumerate(rows) if 0.03 < luminance(parse_hex(r.hex)) < 0.8]
	for token in ("primary", "secondary", "accent"):
		if token not in chosen:
			spare = next(((i, r) for i, r in colored if i not in used), None)
			if spare:
				chosen[token], _ = spare[1].hex, used.add(spare[0])
	if "dark" not in chosen and rows:
		darkest = min(rows, key=lambda r: luminance(parse_hex(r.hex)))
		if luminance(parse_hex(darkest.hex)) < 0.08:
			chosen["dark"] = darkest.hex
	if "light" not in chosen and rows:
		lightest = max(rows, key=lambda r: luminance(parse_hex(r.hex)))
		if luminance(parse_hex(lightest.hex)) > 0.8:
			chosen["light"] = lightest.hex
	if "secondary" not in chosen and "primary" in chosen:
		chosen["secondary"] = chosen["primary"]
	if "accent" not in chosen and "secondary" in chosen:
		chosen["accent"] = chosen["secondary"]
	return {token: (chosen.get(token) or FALLBACK[token]).upper() for token in TOKENS}


def parse_hex(value) -> tuple[int, int, int, int] | None:
	text = str(value or "").strip()
	if not re.fullmatch(r"#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6}|[0-9a-fA-F]{8})", text):
		return None
	if len(text) == 4:
		text = "#" + "".join(c * 2 for c in text[1:])
	r, g, b = (int(text[i : i + 2], 16) for i in (1, 3, 5))
	a = int(text[7:9], 16) if len(text) == 9 else 255
	return (r, g, b, a)


class Context:
	def __init__(self, spec: dict, size: tuple[int, int]):
		self.spec = spec
		self.size = size
		self.brand = brand_palette()
		self.warnings: list[str] = []
		self.report: list[str] = []
		self.images: dict[str, Image.Image] = {}
		self._photo_colors = None
		self.brand_missing = not brand_colors_set()
		self.used_fallback = False
		self.areas: list[tuple[int, int, int, int]] = []

	def color(self, value, where: str, default=None):
		if value in (None, ""):
			if default is None:
				raise SpecError(f"{where}: needs a color.")
			value = default
		if isinstance(value, list | tuple) and len(value) in (3, 4):
			return tuple(int(c) for c in value) + ((255,) if len(value) == 3 else ())
		text = str(value).strip()
		if text.lower() == "transparent":
			return (0, 0, 0, 0)
		if text.startswith("brand."):
			token = text[6:]
			if token not in self.brand:
				raise SpecError(f"{where}: unknown {text}. Use brand.{', brand.'.join(TOKENS)}.")
			self.used_fallback = self.used_fallback or self.brand_missing
			return parse_hex(self.brand[token])
		if text.startswith("photo."):
			colors = self.photo_colors()
			token = text[6:]
			if not colors:
				raise SpecError(f"{where}: {text} needs a photo in the design.")
			if token not in colors:
				raise SpecError(f"{where}: unknown {text}. Use photo.{', photo.'.join(colors)}.")
			return parse_hex(colors[token])
		parsed = parse_hex(text)
		if parsed:
			return parsed
		try:
			rgb = ImageColor.getrgb(text)
		except ValueError:
			raise SpecError(f"{where}: {text!r} is not a color. Use #RRGGBB or brand.primary.") from None
		return rgb if len(rgb) == 4 else (*rgb, 255)

	def media(self, value, where: str) -> Image.Image:
		key = str(value)
		if key not in self.images:
			self.images[key] = load_image(resolve_media(value, where))
		return self.images[key]

	def first_photo(self):
		background = self.spec.get("background") or {}
		if background.get("photo"):
			return background["photo"]
		for layer in self.spec.get("layers") or []:
			if layer.get("type") == "image" and str(layer.get("media", "")).split(":")[0] not in ("logo", "logo_reversed"):
				return layer.get("media")
		return None

	def photo_colors(self):
		if self._photo_colors is None:
			source = self.first_photo()
			self._photo_colors = photo.photo_colors(self.media(source, "photo colors")) if source else {}
		return self._photo_colors


def resolve_media(value, where: str = "media") -> int:
	from frappe_social_media.ai.brand_kit import get_kit

	text = str(value or "").strip().lower()
	if text in ("logo", "logo_primary", "logo_reversed", "reversed_logo"):
		kit = get_kit()
		field = "logo_reversed" if "reversed" in text else "logo_primary"
		media_id = kit.get(field) or (kit.get("logo_primary") if field == "logo_reversed" else None)
		if not media_id:
			raise SpecError(f"{where}: the brand kit has no logo. Upload one in Brand kit › Look, or leave the logo out.")
		return cint(media_id)
	media_id = cint(value)
	if not media_id or not frappe.db.exists(DOCTYPE, media_id):
		raise SpecError(f"{where}: no media {value}. Call list_media for ids.")
	return media_id


def media_bytes(media_id) -> bytes:
	row = frappe.db.get_value(DOCTYPE, media_id, ["mime_type", "disk", "path", "file"], as_dict=True)
	if not row or not media_lib.is_image(row.mime_type) or media_lib.is_gif(row.mime_type):
		raise SpecError(f"Media {media_id} is not a photo or image I can edit.")
	if row.disk == media_lib.EXTERNAL_DISK:
		from frappe_social_media.core.controllers.media import download_media

		return download_media(row.path)
	if row.file and frappe.db.exists("File", row.file):
		return frappe.get_doc("File", row.file).get_content()
	with open(media_lib.file_disk_path(row.path), "rb") as file:
		return file.read()


def load_image(media_id) -> Image.Image:
	try:
		return photo.open_image(media_bytes(media_id))
	except (OSError, PhotoError) as error:
		raise SpecError(f"Media {media_id}: {error}") from None


def canvas_size(value) -> tuple[int, int]:
	try:
		return photo.target_size(value if value is not None else "square")
	except PhotoError as error:
		raise SpecError(f"size: {error}") from None


def box_of(value, where: str, line: bool = False, bleed: bool = False) -> tuple[float, float, float, float]:
	if value is None:
		return (0.0, 0.0, 1.0, 1.0)
	if isinstance(value, dict):
		value = [value.get(k) for k in ("x", "y", "w", "h")]
	try:
		x, y, w, h = (float(v) for v in value)
	except (TypeError, ValueError):
		raise SpecError(f"{where}: box must be [x, y, w, h] as 0-1 fractions of the canvas.") from None
	if w < 0 or h < 0 or (not line and (w <= 0 or h <= 0)):
		raise SpecError(f"{where}: box width and height must be above 0.")
	if bleed:
		return (min(max(x, -1.0), 1.0), min(max(y, -1.0), 1.0), min(w, 2.0), min(h, 2.0))
	x, y = min(max(x, 0.0), 1.0), min(max(y, 0.0), 1.0)
	return (x, y, min(w, 1.0 - x), min(h, 1.0 - y))


PIXEL_LIMIT = 1.5


def _fraction(value, total: float, limit: float = PIXEL_LIMIT):
	try:
		number = float(value)
	except (TypeError, ValueError):
		return value
	return number / total if abs(number) > limit else number


def _box_fractions(box, size):
	if isinstance(box, dict):
		box = [box.get(k) for k in ("x", "y", "w", "h")]
	if not isinstance(box, list | tuple) or len(box) != 4:
		return box
	try:
		numbers = [float(v) for v in box]
	except (TypeError, ValueError):
		return box
	if max(abs(v) for v in numbers) <= PIXEL_LIMIT:
		return numbers
	return [numbers[0] / size[0], numbers[1] / size[1], numbers[2] / size[0], numbers[3] / size[1]]


def _point_fractions(point, size):
	if not isinstance(point, list | tuple) or len(point) != 2:
		return point
	try:
		x, y = (float(v) for v in point)
	except (TypeError, ValueError):
		return point
	return [x / size[0], y / size[1]] if max(abs(x), abs(y)) > PIXEL_LIMIT else [x, y]


def normalize_units(spec: dict, size) -> dict:
	width, height = size
	for layer in spec.get("layers") or []:
		if not isinstance(layer, dict):
			continue
		box = layer.get("box")
		if box is not None:
			layer["box"] = _box_fractions(box, size)
		for key in ("from", "to"):
			if key in layer:
				layer[key] = _point_fractions(layer[key], size)
		for key in ("gap", "head"):
			if key in layer:
				layer[key] = _fraction(layer[key], width)
		if "row_gap" in layer:
			layer["row_gap"] = _fraction(layer["row_gap"], height)
		if isinstance(layer.get("offsets"), list):
			layer["offsets"] = [_fraction(v, width) for v in layer["offsets"]]
		stroke = layer.get("stroke")
		if isinstance(stroke, dict) and "width" in stroke:
			stroke["width"] = _fraction(stroke["width"], width, 0.2)
		shadow = layer.get("shadow")
		if isinstance(shadow, dict):
			if "blur" in shadow:
				shadow["blur"] = _fraction(shadow["blur"], max(size), 0.2)
			if "offset" in shadow:
				shadow["offset"] = _point_fractions(shadow["offset"], size)
		radius = layer.get("radius")
		if radius is not None and isinstance(layer.get("box"), list) and len(layer["box"]) == 4:
			try:
				value = float(radius)
			except (TypeError, ValueError):
				value = None
			if value is not None and value > 1:
				bw, bh = layer["box"][2] * width, layer["box"][3] * height
				layer["radius"] = min(0.5, value / max(1.0, min(bw, bh)))
	return spec


def validate(spec) -> dict:
	if isinstance(spec, str):
		try:
			spec = frappe.parse_json(spec)
		except Exception:
			raise SpecError("spec must be a JSON object.") from None
	if not isinstance(spec, dict):
		raise SpecError("spec must be an object with size, background and layers.")
	unknown = set(spec) - SPEC_KEYS
	if unknown:
		raise SpecError(f"Unknown spec keys {', '.join(sorted(unknown))}. Use size, background, layers.")
	spec = copy.deepcopy(spec)
	normalize_units(spec, canvas_size(spec.get("size")))
	background = spec.get("background") or {"color": "brand.light"}
	if isinstance(background, str):
		background = {"color": background}
	if not isinstance(background, dict):
		raise SpecError("background must be an object: {color} or {gradient} or {photo}.")
	unknown = set(background) - BACKGROUND_KEYS
	if unknown:
		raise SpecError(f"background: unknown keys {', '.join(sorted(unknown))}. Use {', '.join(sorted(BACKGROUND_KEYS))}.")
	gradient = background.get("gradient")
	if gradient is not None and (not isinstance(gradient, list) or not 2 <= len(gradient) <= 4):
		raise SpecError("background.gradient must list 2-4 colors.")
	spec["background"] = background
	layers = spec.get("layers") or []
	if not isinstance(layers, list):
		raise SpecError("layers must be a list.")
	if len(layers) > MAX_LAYERS:
		raise SpecError(f"At most {MAX_LAYERS} layers.")
	seen = set()
	for index, layer in enumerate(layers):
		where = f"layers[{index}]"
		if not isinstance(layer, dict):
			raise SpecError(f"{where}: must be an object.")
		kind = layer.get("type")
		if kind not in LAYER_KEYS:
			raise SpecError(f"{where}: type must be text, image, shape or chips.")
		unknown = set(layer) - LAYER_KEYS[kind]
		if unknown:
			raise SpecError(f"{where} ({kind}): unknown keys {', '.join(sorted(unknown))}. Use {', '.join(sorted(LAYER_KEYS[kind]))}.")
		layer.setdefault("id", f"{kind}{index + 1}")
		if layer["id"] in seen:
			raise SpecError(f"{where}: id {layer['id']!r} is used twice.")
		seen.add(layer["id"])
		box_of(layer.get("box"), where, kind == "shape" and layer.get("shape") in ("line", "dashed"), kind in ("shape", "chips"))
		if kind == "text":
			text = str(layer.get("text") or "").strip()
			if not text:
				raise SpecError(f"{where}: text is empty.")
			if len(text) > MAX_TEXT_CHARS:
				raise SpecError(f"{where}: text over {MAX_TEXT_CHARS} characters; a graphic needs far fewer words.")
		if kind == "chips":
			rows = layer.get("rows")
			if rows is not None:
				if not isinstance(rows, list) or not rows or not all(isinstance(r, list) and r for r in rows):
					raise SpecError(f"{where}: rows must be a list of rows, each a list of chips.")
				items = [item for row in rows for item in row]
			else:
				items = layer.get("items")
				if not isinstance(items, list) or not [i for i in items if _chip_text(i)]:
					raise SpecError(f"{where}: chips needs items (a list of short texts) or rows.")
			if len(items) > MAX_CHIPS:
				raise SpecError(f"{where}: at most {MAX_CHIPS} chips.")
		if kind == "shape" and layer.get("shape") == "arrow":
			for key in ("from", "to"):
				point = layer.get(key)
				if not (isinstance(point, list) and len(point) == 2):
					raise SpecError(f"{where}: arrow needs {key} as [x, y] fractions of the canvas.")
		if kind == "image" and not layer.get("media"):
			raise SpecError(f"{where}: image needs media (an id, or logo / logo_reversed).")
		if kind == "shape" and layer.get("shape", "rect") not in SHAPES:
			raise SpecError(f"{where}: shape must be one of {', '.join(SHAPES)}.")
	spec["layers"] = layers
	return spec


def _px_box(box, size) -> tuple[int, int, int, int]:
	x, y, w, h = box
	return (round(x * size[0]), round(y * size[1]), max(1, round(w * size[0])), max(1, round(h * size[1])))


def gradient(size, colors, angle: float) -> Image.Image:
	diagonal = int((size[0] ** 2 + size[1] ** 2) ** 0.5) + 2
	theta = math.radians(float(angle))
	length = max(1.0, abs(size[0] * math.sin(theta)) + abs(size[1] * math.cos(theta)))
	start = (diagonal - length) / 2
	column = Image.new("L", (1, diagonal))
	column.putdata([round(max(0.0, min(1.0, (y + 0.5 - start) / length)) * 255) for y in range(diagonal)])
	ramp = column.resize((diagonal, diagonal), Image.NEAREST)
	ramp = ramp.rotate(180 - float(angle), resample=Image.BILINEAR)
	left, top = (diagonal - size[0]) // 2, (diagonal - size[1]) // 2
	ramp = ramp.crop((left, top, left + size[0], top + size[1]))
	result = Image.new("RGBA", size, colors[0])
	steps = len(colors) - 1
	for index in range(1, len(colors)):
		low, high = (index - 1) / steps, index / steps
		mask = ramp.point(lambda v, lo=low, hi=high: round(max(0.0, min(1.0, (v / 255 - lo) / (hi - lo))) * 255))
		result = Image.composite(Image.new("RGBA", size, colors[index]), result, mask)
	return result


def texture(image: Image.Image, kind, seed: int) -> Image.Image:
	if kind in (None, False, "", "none"):
		return image
	if isinstance(kind, int | float) and not isinstance(kind, bool):
		return photo.grain(image.convert("RGB"), float(kind), seed).convert("RGBA")
	if kind == "grain":
		return photo.grain(image.convert("RGB"), 0.25, seed).convert("RGBA")
	if kind == "paper":
		rng = random.Random(seed)
		w, h = image.size
		fibers = Image.frombytes("L", (w // 4, h // 4), rng.randbytes((w // 4) * (h // 4)))
		fibers = fibers.filter(ImageFilter.GaussianBlur(1.2)).resize((w, h), Image.BICUBIC)
		fibers = fibers.point(lambda v: 128 + (v - 128) // 3)
		base = image.convert("RGB")
		textured = ImageChops.soft_light(base, Image.merge("RGB", (fibers, fibers, fibers)))
		textured = photo.grain(textured, 0.18, seed)
		return photo.vignette(textured, 0.12).convert("RGBA")
	raise SpecError("background.texture must be paper, grain or a 0-1 grain amount.")


def render_background(ctx: Context, seed: int) -> Image.Image:
	spec = ctx.spec["background"]
	size = ctx.size
	if spec.get("photo"):
		source = ctx.media(spec["photo"], "background.photo")
		focus = _focus(spec.get("focus"), "background.focus")
		if spec.get("fit") == "contain":
			base = photo.cover(source.convert("RGB"), size, focus).filter(ImageFilter.GaussianBlur(max(size) / 30)).convert("RGBA")
			fitted = photo.contain(source, size).convert("RGBA")
			base.alpha_composite(fitted, ((size[0] - fitted.width) // 2, (size[1] - fitted.height) // 2))
		else:
			base = photo.cover(source, size, focus, float(spec.get("zoom") or 1)).convert("RGBA")
		if spec.get("look"):
			base = _look(base, spec["look"], "background.look")
		if spec.get("blur"):
			base = base.filter(ImageFilter.GaussianBlur(max(0.0, min(float(spec["blur"]), 1.0)) * max(size) / 40))
		overlay = spec.get("overlay")
		if overlay:
			if not isinstance(overlay, dict):
				raise SpecError("background.overlay must be {color, opacity, fade}.")
			color = ctx.color(overlay.get("color"), "background.overlay.color", "brand.dark")
			opacity = max(0.0, min(float(overlay.get("opacity", 0.45)), 0.95))
			fade = overlay.get("fade")
			if fade:
				angle = {"bottom": 180, "top": 0, "left": 270, "right": 90}.get(fade)
				if angle is None:
					raise SpecError("background.overlay.fade must be top, bottom, left or right.")
				layer = gradient(size, [(*color[:3], 0), (*color[:3], round(255 * opacity))], angle)
			else:
				layer = Image.new("RGBA", size, (*color[:3], round(255 * opacity)))
			base.alpha_composite(layer)
	elif spec.get("gradient"):
		colors = [ctx.color(c, f"background.gradient[{i}]") for i, c in enumerate(spec["gradient"])]
		base = gradient(size, colors, float(spec.get("angle", 180)))
	else:
		base = Image.new("RGBA", size, ctx.color(spec.get("color"), "background.color", "brand.light"))
	return texture(base, spec.get("texture"), seed)


def _focus(value, where):
	try:
		return photo.focus_of(value)
	except PhotoError as error:
		raise SpecError(f"{where}: {error}") from None


def _look(image, name, where):
	try:
		return photo.look(image, str(name))
	except PhotoError as error:
		raise SpecError(f"{where}: {error}") from None


def safe_box(ctx: Context, layer: dict, box, where: str):
	x, y, w, h = box
	full = w >= 0.98 and h >= 0.98
	if layer["type"] == "shape" or full:
		return box
	if is_story(ctx.size):
		top, bottom = STORY_SAFE, 1 - STORY_SAFE
		if (y < top or y + h > bottom) and _sits_on_shape(ctx, layer, box):
			ctx.warnings.append(
				f"{layer['id']} and the shape behind it are outside the story safe zone "
				f"({top:.2f}-{bottom:.2f} of the height): move both"
			)
		elif y < top or y + h > bottom:
			nh = min(h, bottom - top)
			ny = min(max(y, top), bottom - nh)
			ctx.warnings.append(f"{layer['id']} moved into the story safe zone")
			y, h = ny, nh
	return (x, y, w, h)


def _sits_on_shape(ctx: Context, layer: dict, box) -> bool:
	cx, cy = box[0] + box[2] / 2, box[1] + box[3] / 2
	for other in ctx.spec.get("layers") or []:
		if other is layer or other.get("type") not in ("shape", "chips") or not isinstance(other.get("box"), list):
			continue
		try:
			ox, oy, ow, oh = (float(v) for v in other["box"])
		except (TypeError, ValueError):
			continue
		if ow < 0.95 and ox <= cx <= ox + ow and oy <= cy <= oy + oh:
			return True
	return False


def font_family(role) -> str:
	from frappe_social_media.ai.brand_kit import get_kit

	kit = get_kit()
	role = str(role or "heading")
	if role == "heading":
		return kit.get("heading_font") or kit.get("body_font") or fonts.DEFAULT_FAMILY
	if role == "body":
		return kit.get("body_font") or kit.get("heading_font") or fonts.DEFAULT_FAMILY
	return role


def _spaced_width(font, text: str, spacing: float) -> float:
	if not spacing:
		return font.getlength(text)
	return sum(font.getlength(ch) for ch in text) + spacing * max(0, len(text) - 1)


def wrap(text: str, font, width: int, spacing: float = 0) -> list[str]:
	lines = []
	for paragraph in text.split("\n"):
		words = paragraph.split()
		if not words:
			lines.append("")
			continue
		line = ""
		for word in words:
			candidate = f"{line} {word}" if line else word
			if _spaced_width(font, candidate, spacing) <= width:
				line = candidate
				continue
			if line:
				lines.append(line)
			while _spaced_width(font, word, spacing) > width and len(word) > 1:
				cut = len(word) - 1
				while cut > 1 and _spaced_width(font, word[:cut], spacing) > width:
					cut -= 1
				lines.append(word[:cut])
				word = word[cut:]
			line = word
		lines.append(line)
	return lines


def bold_of(weight) -> int:
	return min(900, fonts.weight_value(weight) + 300)


def _rich_words(paragraph: str) -> list[list[tuple[str, bool]]]:
	words, current, strong = [], [], False
	for index, part in enumerate(paragraph.split("**")):
		strong = index % 2 == 1
		pieces = part.split(" ")
		for number, piece in enumerate(pieces):
			if number > 0 and current:
				words.append(current)
				current = []
			if piece:
				current.append((piece, strong))
	if current:
		words.append(current)
	return words


def _word_width(word, font, bold) -> float:
	return sum((bold if strong else font).getlength(text) for text, strong in word)


def _rich_wrap(text: str, font, bold, width: int) -> list[list[list[tuple[str, bool]]]]:
	space = font.getlength(" ")
	lines = []
	for paragraph in text.split("\n"):
		words = _rich_words(paragraph)
		line, used = [], 0.0
		for word in words:
			size = _word_width(word, font, bold)
			wanted = size if not line else used + space + size
			if line and wanted > width:
				lines.append(line)
				line, used = [word], size
			else:
				line.append(word)
				used = wanted
		lines.append(line)
	return lines


def line_width(line, font, spacing: float = 0, bold=None) -> float:
	if isinstance(line, str):
		return _spaced_width(font, line, spacing)
	space = font.getlength(" ")
	return sum(_word_width(word, font, bold or font) for word in line) + space * max(0, len(line) - 1)


def _layout(text, family, weight, size, box_px, line_height, max_lines, spacing):
	font = fonts.font(family, size, weight)
	if "**" in text:
		bold = fonts.font(family, size, bold_of(weight))
		lines = _rich_wrap(text, font, bold, box_px[2])
		widest = max((line_width(line, font, 0, bold) for line in lines), default=0)
	else:
		lines = wrap(text, font, box_px[2], spacing * size)
		widest = max((_spaced_width(font, line, spacing * size) for line in lines), default=0)
	ascent, descent = font.getmetrics()
	height = (len(lines) - 1) * size * line_height + ascent + descent
	fits = len(lines) <= max_lines and height <= box_px[3] and widest <= box_px[2]
	return font, lines, height, fits


def fit_text(text, family, weight, wanted, box_px, line_height, max_lines, spacing):
	high = int(wanted) if wanted else max(MIN_TEXT, min(box_px[3], 600))
	high = max(MIN_TEXT, min(high, box_px[3] * 2, 800))
	result = _layout(text, family, weight, high, box_px, line_height, max_lines, spacing)
	if result[3]:
		return high, result, False
	low = MIN_TEXT
	best = None
	while low <= high:
		middle = (low + high) // 2
		attempt = _layout(text, family, weight, middle, box_px, line_height, max_lines, spacing)
		if attempt[3]:
			best = (middle, attempt)
			low = middle + 1
		else:
			high = middle - 1
	if best:
		return best[0], best[1], bool(wanted)
	font, lines, height, _fits = _layout(text, family, weight, MIN_TEXT, box_px, line_height, max_lines, spacing)
	lines = lines[:max_lines]
	if lines and isinstance(lines[-1], str):
		lines[-1] = lines[-1].rstrip(" .,") + "…"
	return MIN_TEXT, (font, lines, height, False), True


def region_stats(image: Image.Image, box_px) -> tuple[tuple, float, float]:
	x, y, w, h = box_px
	crop = image.crop((x, y, x + w, y + h)).convert("RGB").resize((max(1, min(w, 64)), max(1, min(h, 64))))
	mean = tuple(round(c) for c in ImageStat.Stat(crop).mean)
	lums = sorted(luminance(px) for px in crop.getdata())
	return mean, lums[int(len(lums) * 0.1)], lums[int(len(lums) * 0.9) - 1 if len(lums) > 1 else 0]


def auto_text_color(ctx: Context, stats) -> tuple:
	mean = stats[0]
	dark, light = parse_hex(ctx.brand["dark"]), parse_hex(ctx.brand["light"])
	options = [dark, light, (17, 17, 17, 255), (255, 255, 255, 255)]
	return max(options, key=lambda c: (min(contrast(c, mean), _worst(c, stats)), c in (dark, light)))


def _worst(color, stats) -> float:
	lum = luminance(color)
	other = stats[2] if lum > 0.5 else stats[1]
	la, lb = sorted((lum, other), reverse=True)
	return (la + 0.05) / (lb + 0.05)


def _shadow_layer(ctx, source: Image.Image, spec, where) -> Image.Image:
	if spec is True:
		spec = {}
	if not isinstance(spec, dict):
		raise SpecError(f"{where}.shadow must be true or {{blur, offset, opacity, color}}.")
	blur = float(spec.get("blur", 0.012)) * max(ctx.size)
	offset = spec.get("offset", [0, 0.008])
	dx, dy = round(float(offset[0]) * ctx.size[0]), round(float(offset[1]) * ctx.size[1])
	opacity = max(0.0, min(float(spec.get("opacity", 0.35)), 1.0))
	color = ctx.color(spec.get("color"), f"{where}.shadow.color", "#000000")
	alpha = source.getchannel("A").point(lambda v: round(v * opacity))
	shadow = Image.new("RGBA", ctx.size, (*color[:3], 0))
	shadow.putalpha(ImageChops.offset(alpha, dx, dy))
	return shadow.filter(ImageFilter.GaussianBlur(max(0.5, blur)))


def _composite(ctx, canvas, layer_image, spec, where):
	if spec.get("shadow"):
		canvas.alpha_composite(_shadow_layer(ctx, layer_image, spec["shadow"], where))
	opacity = spec.get("opacity")
	if opacity is not None and float(opacity) < 1:
		layer_image.putalpha(layer_image.getchannel("A").point(lambda v: round(v * max(0.0, float(opacity)))))
	canvas.alpha_composite(layer_image)


def draw_text(ctx: Context, canvas: Image.Image, layer: dict, where: str):
	box = safe_box(ctx, layer, box_of(layer.get("box", [0.08, 0.08, 0.84, 0.84]), where), where)
	box_px = _px_box(box, ctx.size)
	text = str(layer["text"]).replace("\\n", "\n").strip()
	if layer.get("case") == "upper":
		text = text.upper()
	elif layer.get("case") == "lower":
		text = text.lower()
	role = layer.get("font", "heading")
	family = font_family(role)
	weight = layer.get("weight", "bold" if role == "heading" else "regular")
	line_height = max(0.8, min(float(layer.get("line_height", 1.12 if role == "heading" else 1.3)), 2.5))
	max_lines = max(1, min(cint(layer.get("max_lines") or 8), 30))
	spacing = max(-0.1, min(float(layer.get("letter_spacing") or 0), 1.0))
	wanted = layer.get("size")
	wanted = None if wanted in (None, "auto") else max(MIN_TEXT, int(float(wanted)))
	explicit = wanted is not None
	if wanted is None and role == "body":
		wanted = round(BODY_MAX * ctx.size[0])
	highlight = layer.get("highlight")
	pad = 0
	if highlight:
		if not isinstance(highlight, dict):
			highlight = {"color": highlight}
		pad = round(float(highlight.get("padding", 0.025)) * ctx.size[0])
		box_px = (box_px[0] + pad, box_px[1] + pad, max(1, box_px[2] - 2 * pad), max(1, box_px[3] - 2 * pad))
	size, (font, lines, height, _fits), shrunk = fit_text(text, family, weight, wanted, box_px, line_height, max_lines, spacing)
	align = layer.get("align", "left")
	valign = layer.get("valign", "top")
	if align not in ("left", "center", "right") or valign not in ("top", "middle", "bottom"):
		raise SpecError(f"{where}: align is left/center/right and valign top/middle/bottom.")
	x0, y0, bw, bh = box_px
	top = y0 + {"top": 0, "middle": (bh - height) / 2, "bottom": bh - height}[valign]
	pitch = size * line_height
	bold = fonts.font(family, size, bold_of(weight)) if "**" in text else None
	widths = [line_width(line, font, spacing * size, bold) for line in lines]
	starts = [x0 + {"left": 0, "center": (bw - w) / 2, "right": bw - w}[align] for w in widths]
	layer_image = Image.new("RGBA", ctx.size, (0, 0, 0, 0))
	draw = ImageDraw.Draw(layer_image)
	ascent, descent = font.getmetrics()
	behind = (round(min(starts, default=x0)) - pad, round(top) - pad, round(max(widths, default=0)) + 2 * pad, round(height) + 2 * pad)
	behind = (max(0, behind[0]), max(0, behind[1]), min(behind[2], ctx.size[0] - max(0, behind[0])), min(behind[3], ctx.size[1] - max(0, behind[1])))
	if highlight:
		fill = ctx.color(highlight.get("color"), f"{where}.highlight.color", "brand.accent")
		radius = round(float(highlight.get("radius", 0.3)) * min(pitch, height + 2 * pad))
		if highlight.get("per_line"):
			for index in range(len(lines)):
				ly = top + index * pitch
				draw.rounded_rectangle((starts[index] - pad, ly - pad / 2, starts[index] + widths[index] + pad, ly + ascent + descent + pad / 2), radius=radius, fill=fill)
		else:
			draw.rounded_rectangle((behind[0], behind[1], behind[0] + behind[2], behind[1] + behind[3]), radius=radius, fill=fill)
		stats = region_stats(Image.alpha_composite(canvas, layer_image), (behind[0], behind[1], max(1, behind[2]), max(1, behind[3])))
	else:
		stats = region_stats(canvas, (behind[0], behind[1], max(1, behind[2]), max(1, behind[3])))
	color_value = layer.get("color", "auto")
	color = auto_text_color(ctx, stats) if color_value in (None, "auto") else ctx.color(color_value, f"{where}.color")
	for index, line in enumerate(lines):
		ly = top + index * pitch
		if not isinstance(line, str):
			cx = starts[index]
			for word in line:
				for piece, strong in word:
					face = bold if strong else font
					draw.text((cx, ly), piece, font=face, fill=color, anchor="la")
					cx += face.getlength(piece)
				cx += font.getlength(" ")
		elif spacing:
			cx = starts[index]
			for ch in line:
				draw.text((cx, ly), ch, font=font, fill=color, anchor="la")
				cx += font.getlength(ch) + spacing * size
		else:
			draw.text((starts[index], ly), line, font=font, fill=color, anchor="la")
	_composite(ctx, canvas, layer_image, layer, where)
	ctx.areas.append(behind)
	ratio = min(contrast(color, stats[0]), _worst(color, stats))
	_check_text(ctx, layer, size, ratio, shrunk and explicit, len(lines), family)


def _check_text(ctx, layer, size, ratio, shrunk, count, family):
	note = f"{layer['id']} {size}px {count}l c{ratio:.1f}"
	ctx.report.append(note)
	large = size >= 0.045 * ctx.size[0]
	if ratio < (LARGE_CONTRAST if large else GOOD_CONTRAST):
		ctx.warnings.append(f"{layer['id']} contrast {ratio:.1f} is low: use color auto, a highlight or a darker overlay")
	if size < SMALL_TEXT * ctx.size[0]:
		ctx.warnings.append(f"{layer['id']} is {size}px, too small on a phone: fewer words or a bigger box")
	if shrunk:
		ctx.warnings.append(f"{layer['id']} shrunk to {size}px to fit its box")


def draw_image(ctx: Context, canvas: Image.Image, layer: dict, where: str):
	box = safe_box(ctx, layer, box_of(layer.get("box", [0.0, 0.0, 1.0, 1.0]), where), where)
	x, y, w, h = _px_box(box, ctx.size)
	media = str(layer["media"]).strip().lower()
	if media in ("logo", "logo:auto"):
		stats = region_stats(canvas, (x, y, w, h))
		from frappe_social_media.ai.brand_kit import get_kit

		if luminance(stats[0]) < 0.3 and get_kit().get("logo_reversed"):
			media = "logo_reversed"
		else:
			media = "logo"
	source = ctx.media(media if media.startswith("logo") else layer["media"], f"{where}.media")
	if layer.get("look"):
		source = _look(source, layer["look"], f"{where}.look")
	fit = layer.get("fit", "contain")
	if fit == "cover":
		placed = photo.cover(source, (w, h), _focus(layer.get("focus"), f"{where}.focus")).convert("RGBA")
		px, py = x, y
	elif fit == "contain":
		placed = photo.contain(source, (w, h)).convert("RGBA")
		corner = layer.get("align", "center")
		if corner not in (*photo.CORNERS, "left", "right"):
			raise SpecError(f"{where}: align must be one of {', '.join(photo.CORNERS)}, left, right.")
		dx = 0 if "left" in corner else w - placed.width if "right" in corner else (w - placed.width) // 2
		dy = 0 if "top" in corner else h - placed.height if "bottom" in corner else (h - placed.height) // 2
		px, py = x + dx, y + dy
	else:
		raise SpecError(f"{where}: fit must be cover or contain.")
	if layer.get("radius"):
		placed = photo.round_corners(placed, max(0.0, min(float(layer["radius"]), 0.5)))
	layer_image = Image.new("RGBA", ctx.size, (0, 0, 0, 0))
	layer_image.alpha_composite(placed, (px, py))
	_composite(ctx, canvas, layer_image, layer, where)
	if placed.width * placed.height < 0.9 * ctx.size[0] * ctx.size[1]:
		ctx.areas.append((px, py, placed.width, placed.height))


def draw_shape(ctx: Context, canvas: Image.Image, layer: dict, where: str):
	kind = layer.get("shape", "rect")
	box = box_of(layer.get("box"), where, kind in ("line", "dashed"), bleed=True)
	x, y, w, h = _px_box(box, ctx.size)
	scale = 2
	layer_image = Image.new("RGBA", (ctx.size[0] * scale, ctx.size[1] * scale), (0, 0, 0, 0))
	draw = ImageDraw.Draw(layer_image)
	fill = ctx.color(layer.get("fill"), f"{where}.fill", "transparent") if kind not in ("line", "dashed") else None
	stroke = layer.get("stroke")
	stroke_color, stroke_width = None, 0
	if stroke:
		if not isinstance(stroke, dict):
			stroke = {"color": stroke}
		stroke_color = ctx.color(stroke.get("color"), f"{where}.stroke.color", "brand.dark")
		stroke_width = max(1, round(float(stroke.get("width", 0.004)) * ctx.size[0] * scale))
	rect = (x * scale, y * scale, (x + w) * scale, (y + h) * scale)
	if kind == "rect":
		draw.rectangle(rect, fill=fill, outline=stroke_color, width=stroke_width)
	elif kind == "rounded":
		radius = round(float(layer.get("radius", 0.2)) * min(w, h) * scale)
		draw.rounded_rectangle(rect, radius=radius, fill=fill, outline=stroke_color, width=stroke_width)
	elif kind == "circle":
		draw.ellipse(rect, fill=fill, outline=stroke_color, width=stroke_width)
	elif kind in ("line", "dashed"):
		color = stroke_color or ctx.color(layer.get("fill"), f"{where}.fill", "brand.dark")
		width = stroke_width or max(2, round(0.004 * ctx.size[0] * scale))
		start, end = (rect[0], rect[1]), (rect[2], rect[3])
		if h <= 2:
			start, end = (rect[0], rect[1]), (rect[2], rect[1])
		if kind == "line":
			draw.line((start, end), fill=color, width=width)
		else:
			dash = max(2, float(layer.get("dash", 0.012)) * ctx.size[0] * scale)
			length = ((end[0] - start[0]) ** 2 + (end[1] - start[1]) ** 2) ** 0.5
			steps = int(length // (dash * 2)) + 1
			for index in range(steps):
				a, b = index * 2 * dash / length, min(1.0, (index * 2 + 1) * dash / length)
				draw.line(((start[0] + (end[0] - start[0]) * a, start[1] + (end[1] - start[1]) * a), (start[0] + (end[0] - start[0]) * b, start[1] + (end[1] - start[1]) * b)), fill=color, width=width)
	elif kind == "arrow":
		color = stroke_color or ctx.color(layer.get("fill"), f"{where}.fill", "brand.dark")
		width = stroke_width or max(2, round(0.005 * ctx.size[0] * scale))
		(ax, ay), (bx, by) = ([float(v) for v in layer[key]] for key in ("from", "to"))
		ax, ay, bx, by = ax * ctx.size[0] * scale, ay * ctx.size[1] * scale, bx * ctx.size[0] * scale, by * ctx.size[1] * scale
		bend = max(-1.0, min(float(layer.get("curve", 0.4)), 1.0))
		mx, my = (ax + bx) / 2, (ay + by) / 2
		cx, cy = mx - (by - ay) * bend / 2, my + (bx - ax) * bend / 2
		points = [((1 - t) ** 2 * ax + 2 * (1 - t) * t * cx + t ** 2 * bx, (1 - t) ** 2 * ay + 2 * (1 - t) * t * cy + t ** 2 * by)
			for t in (i / 48 for i in range(49))]
		draw.line(points, fill=color, width=width, joint="curve")
		head = float(layer.get("head", 0.035)) * ctx.size[0] * scale
		dx, dy = bx - points[-4][0], by - points[-4][1]
		angle = math.atan2(dy, dx)
		for side in (-0.5, 0.5):
			draw.line(((bx, by), (bx - head * math.cos(angle + side), by - head * math.sin(angle + side))), fill=color, width=width)
		for px_, py_ in (points[0], points[-1]):
			draw.ellipse((px_ - width / 2, py_ - width / 2, px_ + width / 2, py_ + width / 2), fill=color)
	elif kind == "barcode":
		color = ctx.color(layer.get("fill"), f"{where}.fill", "brand.dark")
		rng = random.Random(str(layer.get("seed", layer["id"])))
		cx = rect[0]
		while cx < rect[2]:
			bar = rng.choice((1, 1, 2, 3)) * scale * max(1, w // 120)
			gap = rng.choice((1, 2, 2, 3)) * scale * max(1, w // 120)
			draw.rectangle((cx, rect[1], min(rect[2], cx + bar), rect[3]), fill=color)
			cx += bar + gap
	layer_image = layer_image.resize(ctx.size, Image.LANCZOS)
	_composite(ctx, canvas, layer_image, layer, where)
	if (w * h) < 0.9 * ctx.size[0] * ctx.size[1]:
		ctx.areas.append((x, y, w, h))


def _chip_rows(widths, gap, width):
	rows, row, used = [], [], 0
	for index, chip in enumerate(widths):
		extra = chip if not row else used + gap + chip
		if row and extra > width:
			rows.append(row)
			row, used = [index], chip
		else:
			row.append(index)
			used = extra
	if row:
		rows.append(row)
	return rows


def _chip_text(item) -> str:
	value = item.get("text") if isinstance(item, dict) else item
	return str(value or "").replace("\\n", " ").strip()


def _draw_chip_rows(ctx, canvas, layer, where):
	rows = [[item for item in row if _chip_text(item)] for row in layer["rows"]]
	rows = [row for row in rows if row]
	x0, y0, bw, bh = _px_box(box_of(layer.get("box", [0.0, 0.3, 1.0, 0.5]), where, bleed=True), ctx.size)
	family = font_family(layer.get("font", "body"))
	weight = layer.get("weight", "semibold")
	gap = max(2, round(float(layer.get("gap", 0.018)) * ctx.size[0]))
	offsets = layer.get("offsets") or []
	row_gap = max(2, round(float(layer.get("row_gap", layer.get("gap", 0.018))) * ctx.size[1]))
	height = round((bh - row_gap * (len(rows) - 1)) / len(rows))
	wanted = layer.get("size")
	size = max(MIN_TEXT, int(float(wanted)) if wanted not in (None, "auto") else round(height / 2.4))
	font = fonts.font(family, size, weight)
	pad = round(max(size * 1.1, height * 0.45))
	fill = ctx.color(layer.get("fill"), f"{where}.fill", "brand.light")
	strong = ctx.color(layer.get("highlight_fill"), f"{where}.highlight_fill", "brand.dark")
	stroke = layer.get("stroke")
	stroke_color = ctx.color(stroke.get("color") if isinstance(stroke, dict) else stroke, f"{where}.stroke", "brand.dark") if stroke else None
	stroke_width = max(1, round(float(stroke.get("width", 0.003) if isinstance(stroke, dict) else 0.003) * ctx.size[0])) if stroke else 0
	radius = round(float(layer.get("radius", 0.5)) * height)
	marked_texts = {str(h) for h in (layer.get("highlight") or []) if not isinstance(h, int)}
	layer_image = Image.new("RGBA", ctx.size, (0, 0, 0, 0))
	draw = ImageDraw.Draw(layer_image)
	ascent, descent = font.getmetrics()
	total = len(rows) * height + (len(rows) - 1) * row_gap
	top = y0
	worst = 21.0
	cut = []
	for number, row in enumerate(rows):
		offset = float(offsets[number]) if number < len(offsets) else 0.0
		left = x0 + offset * ctx.size[0]
		y = top + number * (height + row_gap)
		for item in row:
			text = _chip_text(item)
			marked = (isinstance(item, dict) and item.get("highlight")) or text in marked_texts
			chip_fill = ctx.color(item.get("fill"), f"{where}.fill") if isinstance(item, dict) and item.get("fill") else strong if marked else fill
			width = round(font.getlength(text)) + 2 * pad
			draw.rounded_rectangle((left, y, left + width, y + height), radius=radius, fill=chip_fill,
				outline=stroke_color, width=stroke_width)
			value = layer.get("highlight_color" if marked else "color", "auto")
			color = max(((17, 17, 17, 255), (255, 255, 255, 255)), key=lambda c: contrast(c, chip_fill)) if value in (None, "auto") else ctx.color(value, f"{where}.color")
			if 0 <= left and left + width <= ctx.size[0]:
				worst = min(worst, contrast(color, chip_fill))
			elif left + pad < 0 or left + width - pad > ctx.size[0]:
				cut.append(text)
			draw.text((left + pad, y + (height - (ascent + descent)) / 2), text, font=font, fill=color, anchor="la")
			left += width + gap
	_composite(ctx, canvas, layer_image, layer, where)
	ctx.areas.append((x0, round(top), bw, round(total)))
	ctx.report.append(f"{layer['id']} {size}px {len(rows)}rows c{worst:.1f}")
	if worst < GOOD_CONTRAST:
		ctx.warnings.append(f"{layer['id']} chip text contrast {worst:.1f} is low: use color auto")
	if size < SMALL_TEXT * ctx.size[0]:
		ctx.warnings.append(f"{layer['id']} chips are {size}px, too small: fewer rows or a taller box")
	if cut:
		ctx.warnings.append(
			f"{layer['id']} text cut by the canvas edge: {'; '.join(cut)}. Fine for decoration, "
			"but every item the user listed must be fully visible: change that row's offset"
		)


def draw_chips(ctx: Context, canvas: Image.Image, layer: dict, where: str):
	if layer.get("rows"):
		return _draw_chip_rows(ctx, canvas, layer, where)
	items = [_chip_text(i) for i in layer["items"] if _chip_text(i)]
	x0, y0, bw, bh = _px_box(box_of(layer.get("box", [0.06, 0.4, 0.88, 0.45]), where), ctx.size)
	family = font_family(layer.get("font", "body"))
	weight = layer.get("weight", "semibold")
	gap = max(2, round(float(layer.get("gap", 0.018)) * ctx.size[0]))
	wanted = layer.get("size")
	top_size = int(float(wanted)) if wanted not in (None, "auto") else round(min(0.06 * ctx.size[0], bh / 2.4))
	size = max(MIN_TEXT, top_size)
	stagger = bool(layer.get("stagger"))
	while True:
		font = fonts.font(family, size, weight)
		height = round(size * 2.2)
		pad = round(size * 1.1)
		widths = [round(font.getlength(item)) + 2 * pad for item in items]
		shift = round(min(widths) / 2) if stagger else 0
		rows = _chip_rows(widths, gap, bw - shift)
		total = len(rows) * height + (len(rows) - 1) * gap
		if (total <= bh and max(widths) <= bw - shift) or size <= MIN_TEXT:
			break
		size = max(MIN_TEXT, int(size * 0.92))
	highlight = layer.get("highlight") or []
	if not isinstance(highlight, list):
		highlight = [highlight]
	marked = {i for i, item in enumerate(items) if i in highlight or item in [str(h) for h in highlight]}
	fill = ctx.color(layer.get("fill"), f"{where}.fill", "brand.light")
	strong = ctx.color(layer.get("highlight_fill"), f"{where}.highlight_fill", "brand.dark")
	stroke = layer.get("stroke")
	stroke_color = ctx.color(stroke.get("color") if isinstance(stroke, dict) else stroke, f"{where}.stroke", "brand.dark") if stroke else None
	stroke_width = max(1, round(float(stroke.get("width", 0.003) if isinstance(stroke, dict) else 0.003) * ctx.size[0])) if stroke else 0
	radius = round(float(layer.get("radius", 0.5)) * height)
	align = layer.get("align", "center")
	if align not in ("left", "center", "right"):
		raise SpecError(f"{where}: align is left/center/right.")
	layer_image = Image.new("RGBA", ctx.size, (0, 0, 0, 0))
	draw = ImageDraw.Draw(layer_image)
	ascent, descent = font.getmetrics()
	top = y0 + (bh - total) / 2
	worst = 21.0
	for number, row in enumerate(rows):
		row_width = sum(widths[i] for i in row) + gap * (len(row) - 1)
		room = bw - shift
		left = x0 + {"left": 0, "center": (room - row_width) / 2, "right": room - row_width}[align]
		if number % 2:
			left += shift
		if align == "right":
			left += shift - (shift if number % 2 else 0) * 2
		y = top + number * (height + gap)
		for index in row:
			chip_fill = strong if index in marked else fill
			draw.rounded_rectangle((left, y, left + widths[index], y + height), radius=radius, fill=chip_fill,
				outline=stroke_color, width=stroke_width)
			color_key = "highlight_color" if index in marked else "color"
			value = layer.get(color_key, "auto")
			if value in (None, "auto"):
				color = max(((17, 17, 17, 255), (255, 255, 255, 255)), key=lambda c: contrast(c, chip_fill))
			else:
				color = ctx.color(value, f"{where}.{color_key}")
			worst = min(worst, contrast(color, chip_fill))
			text_top = y + (height - (ascent + descent)) / 2
			draw.text((left + pad, text_top), items[index], font=font, fill=color, anchor="la")
			left += widths[index] + gap
	_composite(ctx, canvas, layer_image, layer, where)
	ctx.areas.append((x0, round(top), bw, round(total)))
	ctx.report.append(f"{layer['id']} {size}px {len(rows)}rows c{worst:.1f}")
	if worst < GOOD_CONTRAST:
		ctx.warnings.append(f"{layer['id']} chip text contrast {worst:.1f} is low: use color auto")
	if size < SMALL_TEXT * ctx.size[0]:
		ctx.warnings.append(f"{layer['id']} chips are {size}px, too small: fewer items or a taller box")


def coverage(ctx: Context) -> float:
	cells = 40
	cw, ch = ctx.size[0] / cells, ctx.size[1] / cells
	filled = set()
	for x, y, w, h in ctx.areas:
		for cx in range(max(0, int(x // cw)), min(cells, int((x + w) // cw) + 1)):
			for cy in range(max(0, int(y // ch)), min(cells, int((y + h) // ch) + 1)):
				filled.add((cx, cy))
	return len(filled) / (cells * cells)


DRAWERS = {"text": draw_text, "image": draw_image, "shape": draw_shape, "chips": draw_chips}


def render(spec) -> tuple[Image.Image, dict, list[str], list[str]]:
	spec = validate(spec)
	size = canvas_size(spec.get("size"))
	ctx = Context(spec, size)
	seed = zlib.crc32(frappe.as_json(spec, indent=None).encode())
	canvas = render_background(ctx, seed)
	for index, layer in enumerate(spec["layers"]):
		DRAWERS[layer["type"]](ctx, canvas, layer, f"layers[{index}]")
	if not (spec["background"] or {}).get("photo"):
		used = coverage(ctx)
		if used < LOW_COVERAGE:
			ctx.warnings.append(
				f"content covers only {round(used * 100)}% of the canvas: bigger headline, chips, shapes or a photo"
			)
	if ctx.used_fallback:
		ctx.warnings.append(
			"brand kit has no colours, so brand.* used grey defaults: ask the user once for their brand colours, "
			"save them with set_brand_colors, then redo this design"
		)
	return canvas.convert("RGB"), spec, ctx.report, ctx.warnings


def merge(base, changes):
	if not isinstance(changes, dict) or not isinstance(base, dict):
		return copy.deepcopy(changes)
	result = copy.deepcopy(base)
	for key, value in changes.items():
		if value is None:
			result.pop(key, None)
		elif isinstance(value, dict) and isinstance(result.get(key), dict):
			result[key] = merge(result[key], value)
		else:
			result[key] = copy.deepcopy(value)
	return result


BACKGROUND_KINDS = ("color", "gradient", "photo")


def apply_changes(spec: dict, changes) -> dict:
	if isinstance(changes, str):
		try:
			changes = frappe.parse_json(changes)
		except Exception:
			raise SpecError("changes must be a JSON object.") from None
	if not isinstance(changes, dict):
		raise SpecError("changes must be an object like {layers: [{id, ...}], background: {...}}.")
	unknown = set(changes) - {"size", "background", "layers", "order"}
	if unknown:
		raise SpecError(f"Unknown changes {', '.join(sorted(unknown))}. Use size, background, layers, order.")
	result = copy.deepcopy(spec)
	if "size" in changes:
		result["size"] = changes["size"]
	if "background" in changes:
		new = changes["background"] or {}
		if isinstance(new, str):
			new = {"color": new}
		old = result.get("background") or {}
		new_kind = next((k for k in BACKGROUND_KINDS if new.get(k)), None)
		old_kind = next((k for k in BACKGROUND_KINDS if old.get(k)), None)
		result["background"] = new if new_kind and new_kind != old_kind else merge(old, new)
	layers = result.get("layers") or []
	for index, layer in enumerate(layers):
		layer.setdefault("id", f"{layer.get('type', 'layer')}{index + 1}")
	for change in changes.get("layers") or []:
		if not isinstance(change, dict):
			raise SpecError("Each layer change must be an object with id (or index).")
		target = None
		if change.get("id") is not None:
			target = next((layer for layer in layers if layer.get("id") == change["id"]), None)
		elif change.get("index") is not None:
			position = cint(change["index"])
			target = layers[position] if 0 <= position < len(layers) else None
			if target is None:
				raise SpecError(f"No layer at index {change['index']}; there are {len(layers)}.")
		update = {k: v for k, v in change.items() if k not in ("index", "remove")}
		if change.get("remove"):
			if target is None:
				raise SpecError(f"No layer {change.get('id')!r} to remove. Layers: {', '.join(l['id'] for l in layers)}.")
			layers.remove(target)
		elif target is not None:
			if update.get("type") and update["type"] != target.get("type"):
				layers[layers.index(target)] = update
			else:
				layers[layers.index(target)] = merge(target, update)
		elif change.get("type"):
			layers.append(update)
		else:
			raise SpecError(f"No layer {change.get('id')!r}. Layers: {', '.join(l['id'] for l in layers)}. Give type to add one.")
	order = changes.get("order")
	if order:
		by_id = {layer["id"]: layer for layer in layers}
		missing = [i for i in order if i not in by_id]
		if missing:
			raise SpecError(f"order: unknown ids {', '.join(map(str, missing))}.")
		layers = [by_id[i] for i in order] + [layer for layer in layers if layer["id"] not in order]
	result["layers"] = layers
	return result


def compact(spec: dict) -> str:
	return frappe.as_json(spec, indent=None, separators=(",", ":"), ensure_ascii=False)


def stored(media_id) -> dict:
	value = frappe.db.get_value(DOCTYPE, media_id, "design_spec")
	data = frappe.parse_json(value) if value else None
	return data if isinstance(data, dict) else {}


def save(image: Image.Image, name: str, design: dict, source=None, prefer="png") -> tuple:
	from frappe_social_media.core.controllers import media as media_controller

	content, extension = photo.encode(image, prefer)
	stem = re.sub(r"\s+", " ", re.sub(r"[\\/:*?\"<>|\n\r\t]", " ", name or "Graphic")).strip()[:120] or "Graphic"
	doc = media_controller.save_media(content, f"{stem}.{extension}")
	values = {"design_spec": compact(design)}
	if source:
		values["source_media"] = cint(source)
	frappe.db.set_value(DOCTYPE, doc.name, values, update_modified=False)
	return doc, len(content)


def default_name(spec: dict) -> str:
	text = next((str(layer.get("text")) for layer in spec.get("layers") or [] if layer.get("type") == "text"), "")
	words = " ".join(text.split()[:8])
	return f"Graphic - {words}" if words else "Graphic"


def make(spec, name: str | None = None) -> tuple:
	image, spec, report, warnings = render(spec)
	prefer = "jpeg" if (spec["background"].get("photo") or any(l["type"] == "image" and l.get("fit") == "cover" for l in spec["layers"])) else "png"
	doc, _size = save(image, name or spec.get("name") or default_name(spec), {"kind": "graphic", "spec": spec}, prefer=prefer)
	return doc, image.size, report, warnings


OPERATIONS = ("crop", "resize", "expand", "rotate", "flip", "adjust", "look", "auto_enhance", "white_balance",
	"bw", "denoise", "sharpen", "vignette", "grain", "blur_background", "upscale", "restore", "smooth_skin",
	"remove_background", "product_photo", "match_colors", "logo", "frame", "round_corners")


def apply_operations(image: Image.Image, operations, ctx: Context | None = None) -> tuple[Image.Image, list[str]]:
	if isinstance(operations, dict):
		operations = [operations]
	if not isinstance(operations, list) or not operations:
		raise SpecError("operations must be a list like [{op: 'auto_enhance'}, {op: 'crop', size: 'portrait'}].")
	ctx = ctx or Context({"background": {}, "layers": []}, image.size)
	notes = []
	for index, operation in enumerate(operations):
		where = f"operations[{index}]"
		if not isinstance(operation, dict) or operation.get("op") not in OPERATIONS:
			raise SpecError(f"{where}: op must be one of {', '.join(OPERATIONS)}.")
		try:
			image, note = _operate(image, operation, ctx, where)
		except PhotoError as error:
			raise SpecError(f"{where} ({operation['op']}): {error}") from None
		if note:
			notes.append(note)
	return image, notes


def _operate(image, op: dict, ctx: Context, where: str):
	name = op["op"]
	if name == "crop":
		size = photo.target_size(op.get("size") or op.get("ratio") or "square", image if op.get("ratio") or ":" in str(op.get("size")) else None)
		if op.get("size") in SIZES:
			return photo.cover(image, size, photo.focus_of(op.get("focus")), float(op.get("zoom") or 1)), None
		w, h = size
		scale = min(image.width / w, image.height / h)
		crop = (round(w * scale), round(h * scale))
		return photo.cover(image, crop, photo.focus_of(op.get("focus")), float(op.get("zoom") or 1)), None
	if name == "resize":
		w, h = cint(op.get("width")) or image.width * 10, cint(op.get("height")) or image.height * 10
		if w >= image.width * 10 and h >= image.height * 10:
			raise PhotoError("give width or height in pixels.")
		return photo.contain(image, (min(w, photo.MAX_SIDE), min(h, photo.MAX_SIDE))), None
	if name == "expand":
		fill = op.get("fill", "blur")
		color = ctx.color(op.get("color"), f"{where}.color", "brand.light")[:3] if fill == "color" else None
		return photo.expand(image, op.get("size") or op.get("ratio") or "square", fill, color), None
	if name == "rotate":
		return photo.straighten(image, op.get("degrees", 90)), None
	if name == "flip":
		direction = op.get("direction", "horizontal")
		if direction not in ("horizontal", "vertical"):
			raise PhotoError("direction is horizontal or vertical.")
		return (image.transpose(Image.Transpose.FLIP_LEFT_RIGHT if direction == "horizontal" else Image.Transpose.FLIP_TOP_BOTTOM)), None
	if name == "adjust":
		return photo.adjust(image, {k: v for k, v in op.items() if k != "op"}), None
	if name == "look":
		return photo.look(image, str(op.get("name") or "auto"), op.get("strength", 1)), None
	if name == "auto_enhance":
		return photo.auto_enhance(image, op.get("strength", 1)), None
	if name == "white_balance":
		return photo.white_balance(image, photo._clamp(op.get("strength", 1), 0, 1, "strength")), None
	if name == "bw":
		return photo.bw(image), None
	if name == "denoise":
		return photo.denoise(image, op.get("strength", 0.5)), None
	if name == "sharpen":
		return photo.sharpen(image, op.get("amount", 0.5), op.get("radius", 2)), None
	if name == "vignette":
		return photo.vignette(image, op.get("strength", 0.3)), None
	if name == "grain":
		return photo.grain(image, op.get("amount", 0.2)), None
	if name == "blur_background":
		result, how = photo.blur_background(image, op.get("strength", 0.5), op.get("focus"), op.get("size", 0.45))
		return result, f"background blurred around the {how}"
	if name == "upscale":
		return photo.upscale(image, op.get("factor", 2)), None
	if name == "restore":
		return photo.restore(image, op.get("strength", 0.6)), None
	if name == "smooth_skin":
		return photo.smooth_skin(image, op.get("strength", 0.3)), None
	if name == "remove_background":
		return photo.remove_background(image), None
	if name == "product_photo":
		size = photo.target_size(op.get("size") or "square")
		background = op.get("background") or "brand.light"
		if isinstance(background, list):
			colors = [ctx.color(c, f"{where}.background[{i}]") for i, c in enumerate(background)]
			canvas = gradient(size, colors, float(op.get("angle", 180)))
		else:
			canvas = Image.new("RGBA", size, ctx.color(background, f"{where}.background"))
		return photo.product_photo(image, canvas, op.get("padding", 0.12), op.get("shadow", True) is not False), None
	if name == "match_colors":
		reference = ctx.media(op.get("reference"), f"{where}.reference")
		return photo.match_colors(image, reference, op.get("strength", 0.8)), None
	if name == "logo":
		if op.get("corner", "bottom-right") not in photo.CORNERS:
			raise PhotoError(f"corner must be one of {', '.join(photo.CORNERS)}.")
		media = str(op.get("media") or "logo:auto").strip().lower()
		if media == "logo:auto":
			media = _logo_for(image, op.get("corner", "bottom-right"))
		logo = ctx.media(media, f"{where}.media")
		return photo.watermark(image, logo, op.get("corner", "bottom-right"), op.get("size", 0.14), op.get("padding", 0.04), op.get("opacity", 0.9)), None
	if name == "frame":
		color = ctx.color(op.get("color"), f"{where}.color", "brand.light")
		return photo.frame(image, color[:3], op.get("width", 0.03)), None
	if name == "round_corners":
		return photo.round_corners(image, op.get("radius", 0.05)), None
	raise PhotoError("unknown op.")


def _logo_for(image: Image.Image, corner: str) -> str:
	from frappe_social_media.ai.brand_kit import get_kit

	if not get_kit().get("logo_reversed"):
		return "logo"
	w, h = image.size
	x = 0 if "left" in corner else w * 2 // 3 if "right" in corner else w // 3
	y = 0 if "top" in corner else h * 3 // 4 if "bottom" in corner else h // 3
	stats = region_stats(image.convert("RGB"), (x, y, max(1, w // 3), max(1, h // 4)))
	return "logo_reversed" if luminance(stats[0]) < 0.3 else "logo"


def edit(media_id, operations, from_original: bool = False) -> tuple:
	media_id = resolve_media(media_id, "media_id")
	design = stored(media_id)
	source = media_id
	history = []
	if design.get("kind") == "photo" and design.get("source") and frappe.db.exists(DOCTYPE, design["source"]):
		source = cint(design["source"])
		history = [] if from_original else list(design.get("operations") or [])
	if isinstance(operations, dict):
		operations = [operations]
	ctx = Context({"background": {}, "layers": []}, (1080, 1080))
	image = ctx.media(source, "media_id")
	ops = [*history, *(operations or [])]
	before = image.size
	result, notes = apply_operations(image, ops, ctx)
	original_name = frappe.db.get_value(DOCTYPE, source, "media_name") or "Photo"
	stem = original_name.rsplit(".", 1)[0]
	stem = re.sub(r"\s*\(edited\)$", "", stem)
	prefer = "png" if photo.has_alpha(result) else "jpeg"
	doc, _size = save(result, f"{stem} (edited)", {"kind": "photo", "source": source, "operations": ops}, source=source, prefer=prefer)
	return doc, before, result.size, notes
