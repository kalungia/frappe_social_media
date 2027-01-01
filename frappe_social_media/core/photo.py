# Copyright (c) 2026, Abraham Kalungi
# License: AGPL-3.0. See license.txt

import colorsys
import functools
import io
import math
import operator
import os
from importlib.util import find_spec

import frappe
from PIL import Image, ImageChops, ImageDraw, ImageEnhance, ImageFilter, ImageOps, ImageStat

MAX_SIDE = 4096
MAX_PIXELS = 16_000_000
MAX_UPSCALE = 2.0
UPSCALE_LIMIT = 2400
JPEG_QUALITY = 90
MAX_BYTES = 5 * 1024 * 1024
REMBG_MODEL = "u2netp"

SIZES = {
	"square": (1080, 1080),
	"portrait": (1080, 1350),
	"story": (1080, 1920),
	"landscape": (1200, 630),
	"linkedin": (1200, 627),
	"x": (1600, 900),
}

LOOKS = {
	"auto": {"auto": 1.0},
	"warm_golden": {"warmth": 0.35, "vibrance": 0.15},
	"bright_airy": {"warmth": 0.15, "saturation": -0.1, "vibrance": 0.1, "brightness": 0.12, "shadows": 0.25},
	"moody_cinematic": {"warmth": -0.15, "saturation": -0.2, "contrast": 0.25, "highlights": -0.2},
	"cool_fresh": {"warmth": -0.35, "vibrance": 0.1},
	"vibrant_punchy": {"vibrance": 0.3, "saturation": 0.15, "contrast": 0.1},
	"muted_film": {"saturation": -0.35, "vibrance": -0.1, "contrast": 0.1, "fade": 0.15, "grain": 0.15},
	"bw": {"bw": 1.0, "contrast": 0.1},
	"sepia": {"sepia": 1.0},
}

ADJUSTMENTS = ("brightness", "contrast", "saturation", "vibrance", "warmth", "tint", "exposure", "shadows",
	"highlights", "sharpness", "clarity", "fade")

CORNERS = ("top-left", "top-right", "bottom-left", "bottom-right", "top", "bottom", "center")


class PhotoError(ValueError):
	pass


def has_cv2() -> bool:
	return find_spec("cv2") is not None and find_spec("numpy") is not None


def has_rembg() -> bool:
	return find_spec("rembg") is not None


def open_image(content: bytes) -> Image.Image:
	try:
		image = Image.open(io.BytesIO(content))
		image.load()
	except Exception as error:
		raise PhotoError("That media is not an image I can open.") from error
	image = ImageOps.exif_transpose(image)
	if image.mode not in ("RGB", "RGBA"):
		image = image.convert("RGBA" if "A" in image.getbands() or image.mode == "P" else "RGB")
	return fit_limits(image)


def fit_limits(image: Image.Image) -> Image.Image:
	scale = min(1.0, MAX_SIDE / max(image.size), math.sqrt(MAX_PIXELS / (image.width * image.height)))
	if scale < 1:
		image = image.resize((max(1, round(image.width * scale)), max(1, round(image.height * scale))), Image.LANCZOS)
	return image


def has_alpha(image: Image.Image) -> bool:
	return image.mode == "RGBA" and image.getchannel("A").getextrema()[0] < 255


def encode(image: Image.Image, prefer: str = "jpeg") -> tuple[bytes, str]:
	if has_alpha(image) or prefer == "png":
		buffer = io.BytesIO()
		image.save(buffer, "PNG", optimize=True)
		if buffer.tell() <= MAX_BYTES or has_alpha(image):
			return buffer.getvalue(), "png"
	flat = image.convert("RGB") if image.mode != "RGB" else image
	for quality in (JPEG_QUALITY, 84, 76, 68):
		buffer = io.BytesIO()
		flat.save(buffer, "JPEG", quality=quality, optimize=True, progressive=True)
		if buffer.tell() <= MAX_BYTES:
			break
	return buffer.getvalue(), "jpg"


def target_size(value, image: Image.Image | None = None) -> tuple[int, int]:
	if isinstance(value, str) and value in SIZES:
		return SIZES[value]
	if isinstance(value, str) and ":" in value:
		try:
			a, b = (float(part) for part in value.split(":", 1))
		except ValueError:
			raise PhotoError(f"Ratio {value!r} must look like 4:5.") from None
		if a <= 0 or b <= 0:
			raise PhotoError(f"Ratio {value!r} must be positive.")
		if image is None:
			return (1080, round(1080 * b / a))
		width, height = image.size
		if width / height > a / b:
			return (round(height * a / b), height)
		return (width, round(width * b / a))
	if isinstance(value, dict | list | tuple):
		w, h = (value.get("w") or value.get("width"), value.get("h") or value.get("height")) if isinstance(value, dict) else value[:2]
		try:
			w, h = int(w), int(h)
		except (TypeError, ValueError):
			raise PhotoError("Size needs w and h in pixels.") from None
		if not (64 <= w <= MAX_SIDE and 64 <= h <= MAX_SIDE):
			raise PhotoError(f"Size must be 64-{MAX_SIDE} px per side.")
		return (w, h)
	raise PhotoError(f"Unknown size {value!r}. Use {', '.join(SIZES)}, a ratio like 4:5, or {{w, h}}.")


def focus_of(value) -> tuple[float, float]:
	if value is None:
		return (0.5, 0.5)
	if isinstance(value, dict):
		value = (value.get("x", 0.5), value.get("y", 0.5))
	try:
		x, y = float(value[0]), float(value[1])
	except (TypeError, ValueError, IndexError):
		raise PhotoError("focus must be [x, y] with 0-1 fractions.") from None
	return (min(1.0, max(0.0, x)), min(1.0, max(0.0, y)))


def cover(image: Image.Image, size: tuple[int, int], focus=(0.5, 0.5), zoom: float = 1.0) -> Image.Image:
	width, height = size
	scale = max(width / image.width, height / image.height) * max(1.0, zoom)
	crop_w, crop_h = width / scale, height / scale
	left = max(0.0, min(focus[0] * image.width - crop_w / 2, image.width - crop_w))
	top = max(0.0, min(focus[1] * image.height - crop_h / 2, image.height - crop_h))
	crop_w, crop_h = min(crop_w, image.width - left), min(crop_h, image.height - top)
	return image.resize(size, Image.LANCZOS, box=(left, top, left + crop_w, top + crop_h))


def contain(image: Image.Image, size: tuple[int, int]) -> Image.Image:
	scale = min(size[0] / image.width, size[1] / image.height)
	return image.resize((max(1, round(image.width * scale)), max(1, round(image.height * scale))), Image.LANCZOS)


def _lut(fn) -> list[int]:
	return [max(0, min(255, round(fn(x / 255) * 255))) for x in range(256)]


def _per_channel(image: Image.Image, luts: list[list[int]]) -> Image.Image:
	alpha = image.getchannel("A") if image.mode == "RGBA" else None
	rgb = image.convert("RGB").point(luts[0] + luts[1] + luts[2])
	if alpha:
		rgb.putalpha(alpha)
	return rgb


def _curve(image: Image.Image, fn) -> Image.Image:
	lut = _lut(fn)
	return _per_channel(image, [lut, lut, lut])


def _rgb(image: Image.Image):
	alpha = image.getchannel("A") if image.mode == "RGBA" else None
	return image.convert("RGB"), alpha


def _with_alpha(rgb: Image.Image, alpha) -> Image.Image:
	if alpha is not None:
		rgb = rgb.convert("RGBA")
		rgb.putalpha(alpha)
	return rgb


def _clamp(value, low=-1.0, high=1.0, name="value") -> float:
	try:
		value = float(value)
	except (TypeError, ValueError):
		raise PhotoError(f"{name} must be a number.") from None
	return min(high, max(low, value))


def vibrance(image: Image.Image, amount: float) -> Image.Image:
	rgb, alpha = _rgb(image)
	h, s, v = rgb.convert("HSV").split()
	s = s.point(_lut(lambda x: x + amount * x * (1 - x) * 1.6 if amount > 0 else x * (1 + amount * (1 - x))))
	return _with_alpha(Image.merge("HSV", (h, s, v)).convert("RGB"), alpha)


def adjust(image: Image.Image, values: dict) -> Image.Image:
	unknown = set(values) - set(ADJUSTMENTS) - {"op", "auto", "bw", "sepia", "grain"}
	if unknown:
		raise PhotoError(f"Unknown adjustment {', '.join(sorted(unknown))}. Use {', '.join(ADJUSTMENTS)}.")
	v = {key: _clamp(values[key], -2 if key == "exposure" else -1, 2 if key == "exposure" else 1, key) for key in ADJUSTMENTS if key in values}
	if v.get("exposure"):
		gain = 2 ** v["exposure"]
		image = _curve(image, lambda x: x * gain)
	if v.get("warmth") or v.get("tint"):
		warm, tint = v.get("warmth", 0) * 0.12, v.get("tint", 0) * 0.08
		image = _per_channel(image, [
			_lut(lambda x: x + warm * (1 - x) if warm > 0 else x * (1 + warm)),
			_lut(lambda x: x - tint * x if tint > 0 else x - tint * (1 - x)),
			_lut(lambda x: x * (1 - warm) if warm > 0 else x - warm * (1 - x)),
		])
	if v.get("shadows"):
		s = v["shadows"]
		image = _curve(image, lambda x: x + s * 0.6 * x * (1 - x) ** 2 * 2.5)
	if v.get("highlights"):
		hl = v["highlights"]
		image = _curve(image, lambda x: x + hl * 0.6 * x ** 2 * (1 - x) * 2.5)
	if v.get("brightness"):
		image = _enhance(image, ImageEnhance.Brightness, 1 + v["brightness"] * 0.6)
	if v.get("contrast"):
		image = _enhance(image, ImageEnhance.Contrast, 1 + v["contrast"] * 0.7)
	if v.get("saturation"):
		image = _enhance(image, ImageEnhance.Color, 1 + v["saturation"])
	if v.get("vibrance"):
		image = vibrance(image, v["vibrance"])
	if v.get("fade"):
		f = v["fade"]
		image = _curve(image, lambda x: x * (1 - 0.25 * f) + 0.12 * f) if f > 0 else image
	if v.get("clarity"):
		c = v["clarity"]
		rgb, alpha = _rgb(image)
		if c > 0:
			rgb = rgb.filter(ImageFilter.UnsharpMask(radius=max(8, rgb.width // 60), percent=round(70 * c), threshold=2))
		else:
			rgb = Image.blend(rgb, rgb.filter(ImageFilter.GaussianBlur(max(2, rgb.width // 300))), -c * 0.6)
		image = _with_alpha(rgb, alpha)
	if v.get("sharpness"):
		image = _enhance(image, ImageEnhance.Sharpness, 1 + v["sharpness"])
	return image


def _enhance(image: Image.Image, kind, factor: float) -> Image.Image:
	rgb, alpha = _rgb(image)
	return _with_alpha(kind(rgb).enhance(factor), alpha)


def white_balance(image: Image.Image, strength: float = 1.0) -> Image.Image:
	rgb, alpha = _rgb(image)
	means = ImageStat.Stat(rgb.resize((128, 128))).mean
	gray = sum(means) / 3
	gains = [min(1.4, max(0.7, gray / max(1.0, m))) for m in means]
	gains = [1 + (g - 1) * strength for g in gains]
	balanced = rgb.point(functools.reduce(operator.iadd, (_lut(lambda x, g=g: x * g) for g in gains), []))
	return _with_alpha(balanced, alpha)


def auto_enhance(image: Image.Image, strength: float = 1.0) -> Image.Image:
	strength = _clamp(strength, 0, 1, "strength")
	rgb, alpha = _rgb(image)
	result = ImageOps.autocontrast(rgb, cutoff=0.5, preserve_tone=True)
	result = white_balance(result, 0.6)
	result = vibrance(result, 0.15)
	return _with_alpha(Image.blend(rgb, result.convert("RGB"), strength), alpha)


def bw(image: Image.Image) -> Image.Image:
	rgb, alpha = _rgb(image)
	return _with_alpha(ImageOps.grayscale(rgb).convert("RGB"), alpha)


def sepia(image: Image.Image) -> Image.Image:
	rgb, alpha = _rgb(image)
	return _with_alpha(ImageOps.colorize(ImageOps.grayscale(rgb), "#2b1d0e", "#f4e6c8", mid="#a0815a"), alpha)


def grain(image: Image.Image, amount: float = 0.2, seed: int = 7) -> Image.Image:
	import random

	amount = _clamp(amount, 0, 1, "amount")
	rgb, alpha = _rgb(image)
	noise = Image.frombytes("L", rgb.size, random.Random(seed).randbytes(rgb.width * rgb.height))
	noise = noise.filter(ImageFilter.GaussianBlur(0.6))
	overlay = Image.merge("RGB", (noise, noise, noise))
	return _with_alpha(Image.blend(rgb, ImageChops.overlay(rgb, overlay), amount * 0.5), alpha)


def look(image: Image.Image, name: str, strength: float = 1.0) -> Image.Image:
	if name not in LOOKS:
		raise PhotoError(f"Unknown look {name!r}. Use {', '.join(LOOKS)}.")
	strength = _clamp(strength, 0, 1, "strength")
	values = LOOKS[name]
	result = image
	if values.get("auto"):
		result = auto_enhance(result, strength)
	if values.get("bw"):
		result = bw(result)
	if values.get("sepia"):
		result = sepia(result)
	result = adjust(result, {key: value * strength for key, value in values.items() if key in ADJUSTMENTS})
	if values.get("grain"):
		result = grain(result, values["grain"] * strength)
	return result


def denoise(image: Image.Image, strength: float = 0.5) -> Image.Image:
	strength = _clamp(strength, 0, 1, "strength")
	rgb, alpha = _rgb(image)
	if has_cv2():
		import cv2
		import numpy

		array = cv2.cvtColor(numpy.asarray(rgb), cv2.COLOR_RGB2BGR)
		h = 3 + 9 * strength
		array = cv2.fastNlMeansDenoisingColored(array, None, h, h, 7, 21)
		result = Image.fromarray(cv2.cvtColor(array, cv2.COLOR_BGR2RGB))
	else:
		result = Image.blend(rgb, rgb.filter(ImageFilter.MedianFilter(3 if strength < 0.6 else 5)), 0.5 + strength / 2)
	return _with_alpha(result, alpha)


def sharpen(image: Image.Image, amount: float = 0.5, radius: float = 2) -> Image.Image:
	amount = _clamp(amount, 0, 1, "amount")
	rgb, alpha = _rgb(image)
	radius = _clamp(radius, 0.5, 10, "radius")
	return _with_alpha(rgb.filter(ImageFilter.UnsharpMask(radius=radius, percent=round(40 + 160 * amount), threshold=3)), alpha)


def vignette(image: Image.Image, strength: float = 0.3) -> Image.Image:
	strength = _clamp(strength, 0, 1, "strength")
	rgb, alpha = _rgb(image)
	mask = Image.radial_gradient("L").resize(rgb.size, Image.BILINEAR)
	mask = mask.point(_lut(lambda x: max(0.0, (x - 0.45) / 0.55) ** 1.5 * strength))
	dark = Image.new("RGB", rgb.size, (0, 0, 0))
	return _with_alpha(Image.composite(dark, rgb, mask), alpha)


def upscale(image: Image.Image, factor: float = 2.0) -> Image.Image:
	factor = _clamp(factor, 1, MAX_UPSCALE, "factor")
	if max(image.size) >= UPSCALE_LIMIT:
		raise PhotoError(f"The photo is already {image.width}x{image.height}; it cannot be upscaled further.")
	width, height = round(image.width * factor), round(image.height * factor)
	scale = min(1.0, MAX_SIDE / max(width, height), math.sqrt(MAX_PIXELS / (width * height)))
	width, height = round(width * scale), round(height * scale)
	if width <= image.width:
		raise PhotoError(f"The photo is already {image.width}x{image.height}; it cannot be upscaled further.")
	rgb, alpha = _rgb(image)
	bigger = rgb.resize((width, height), Image.LANCZOS).filter(ImageFilter.UnsharpMask(radius=1.5, percent=60, threshold=2))
	return _with_alpha(bigger, alpha.resize((width, height), Image.LANCZOS) if alpha else None)


def restore(image: Image.Image, strength: float = 0.6) -> Image.Image:
	strength = _clamp(strength, 0, 1, "strength")
	rgb, alpha = _rgb(image)
	if has_cv2():
		import cv2
		import numpy

		array = cv2.cvtColor(numpy.asarray(rgb), cv2.COLOR_RGB2BGR)
		gray = cv2.cvtColor(array, cv2.COLOR_BGR2GRAY)
		kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
		specks = cv2.add(cv2.morphologyEx(gray, cv2.MORPH_TOPHAT, kernel), cv2.morphologyEx(gray, cv2.MORPH_BLACKHAT, kernel))
		_threshold, mask = cv2.threshold(specks, 40 - 15 * strength, 255, cv2.THRESH_BINARY)
		mask = cv2.dilate(mask, numpy.ones((2, 2), numpy.uint8))
		if mask.mean() < 25:
			array = cv2.inpaint(array, mask, 3, cv2.INPAINT_TELEA)
		rgb = Image.fromarray(cv2.cvtColor(array, cv2.COLOR_BGR2RGB))
	else:
		rgb = rgb.filter(ImageFilter.MedianFilter(3))
	rgb = _rgb(denoise(rgb, strength * 0.7))[0]
	rgb = ImageOps.autocontrast(rgb, cutoff=1, preserve_tone=True)
	return _with_alpha(white_balance(rgb, 0.5 * strength).convert("RGB"), alpha)


def skin_mask(rgb: Image.Image) -> Image.Image:
	_y, cb, cr = rgb.convert("YCbCr").split()
	cb_ok = cb.point(lambda x: 255 if 77 <= x <= 127 else 0)
	cr_ok = cr.point(lambda x: 255 if 133 <= x <= 173 else 0)
	return ImageChops.multiply(cb_ok, cr_ok).filter(ImageFilter.GaussianBlur(max(2, rgb.width // 200)))


def smooth_skin(image: Image.Image, strength: float = 0.3) -> Image.Image:
	strength = _clamp(strength, 0, 0.6, "strength")
	rgb, alpha = _rgb(image)
	if has_cv2():
		import cv2
		import numpy

		smooth = Image.fromarray(cv2.bilateralFilter(numpy.asarray(rgb), 9, 45, 45))
	else:
		smooth = rgb.filter(ImageFilter.GaussianBlur(max(1.5, rgb.width / 600)))
	mask = skin_mask(rgb).point(lambda x: round(x * strength * 0.8))
	return _with_alpha(Image.composite(smooth, rgb, mask), alpha)


_rembg_session = None


def subject_mask(image: Image.Image) -> Image.Image:
	global _rembg_session
	if not has_rembg():
		raise PhotoError("Background removal is not installed on this server (the rembg package).")
	os.environ.setdefault("U2NET_HOME", os.path.abspath(frappe.get_site_path("private", "social_models")))
	try:
		from rembg import new_session, remove

		if _rembg_session is None:
			_rembg_session = new_session(REMBG_MODEL)
		cut = remove(image.convert("RGB"), session=_rembg_session, only_mask=True)
	except Exception as error:
		frappe.log_error(title="Social Media: background removal failed")
		raise PhotoError("Background removal failed on this server.") from error
	return cut.convert("L").resize(image.size)


def remove_background(image: Image.Image) -> Image.Image:
	cut = image.convert("RGBA")
	cut.putalpha(subject_mask(image))
	box = cut.getchannel("A").point(lambda x: 255 if x > 16 else 0).getbbox()
	if not box:
		raise PhotoError("No subject was found to cut out.")
	return cut.crop(box)


def blur_background(image: Image.Image, strength: float = 0.5, focus=None, size: float = 0.45) -> tuple[Image.Image, str]:
	strength = _clamp(strength, 0, 1, "strength")
	rgb, alpha = _rgb(image)
	blurred = rgb.filter(ImageFilter.GaussianBlur(max(2, rgb.width / 80 * (0.5 + strength))))
	try:
		mask = subject_mask(rgb).filter(ImageFilter.GaussianBlur(3))
		how = "subject"
	except PhotoError:
		fx, fy = focus_of(focus)
		size = _clamp(size, 0.1, 0.9, "size")
		mask = Image.new("L", rgb.size, 0)
		w, h = rgb.width * size, rgb.height * size * 1.2
		ImageDraw.Draw(mask).ellipse((fx * rgb.width - w / 2, fy * rgb.height - h / 2, fx * rgb.width + w / 2, fy * rgb.height + h / 2), fill=255)
		mask = mask.filter(ImageFilter.GaussianBlur(rgb.width / 15))
		how = "focus area"
	return _with_alpha(Image.composite(rgb, blurred, mask), alpha), how


def match_colors(image: Image.Image, reference: Image.Image, strength: float = 0.8) -> Image.Image:
	strength = _clamp(strength, 0, 1, "strength")
	rgb, alpha = _rgb(image)
	source = ImageStat.Stat(rgb.resize((128, 128)))
	target = ImageStat.Stat(reference.convert("RGB").resize((128, 128)))
	luts = []
	for channel in range(3):
		sm, ss = source.mean[channel], max(1.0, source.stddev[channel])
		tm, ts = target.mean[channel], max(1.0, target.stddev[channel])
		gain = 1 + (min(2.0, max(0.5, ts / ss)) - 1) * strength
		shift = (tm - sm) * strength
		luts.append([max(0, min(255, round((x - sm) * gain + sm + shift))) for x in range(256)])
	return _with_alpha(rgb.point(luts[0] + luts[1] + luts[2]), alpha)


def palette(image: Image.Image, count: int = 6) -> list[tuple[tuple[int, int, int], float]]:
	small = image.convert("RGB").resize((96, 96))
	quantized = small.quantize(colors=count, method=Image.Quantize.MEDIANCUT)
	colors = quantized.getpalette()[: count * 3]
	counts = sorted(quantized.getcolors() or [], reverse=True)
	total = sum(c for c, _i in counts) or 1
	return [(tuple(colors[i * 3 : i * 3 + 3]), c / total) for c, i in counts]


def photo_colors(image: Image.Image) -> dict[str, str]:
	colors = palette(image)
	if not colors:
		return {}

	def hls(rgb):
		return colorsys.rgb_to_hls(*(c / 255 for c in rgb))

	def hex_of(rgb):
		return "#{:02X}{:02X}{:02X}".format(*(max(0, min(255, round(c))) for c in rgb))

	usable = [c for c in colors if 0.12 < hls(c[0])[1] < 0.9] or colors
	dominant = usable[0][0]
	accent = max(colors, key=lambda c: hls(c[0])[2] * (1 - abs(hls(c[0])[1] - 0.5)) * (0.3 + c[1]))[0]
	h, lightness, s = hls(dominant)
	muted = colorsys.hls_to_rgb(h, min(0.42, max(0.25, lightness * 0.8)), min(0.35, s * 0.6))
	soft = colorsys.hls_to_rgb(h, 0.9, min(0.3, s * 0.5))
	return {
		"dominant": hex_of(dominant),
		"accent": hex_of(accent),
		"muted": hex_of(tuple(c * 255 for c in muted)),
		"soft": hex_of(tuple(c * 255 for c in soft)),
	}


def straighten(image: Image.Image, degrees: float) -> Image.Image:
	degrees = _clamp(degrees, -360, 360, "degrees")
	if degrees % 90 == 0:
		turns = int(degrees // 90) % 4
		return image.transpose([None, Image.Transpose.ROTATE_90, Image.Transpose.ROTATE_180, Image.Transpose.ROTATE_270][turns]) if turns else image
	width, height = image.size
	rotated = image.rotate(degrees, resample=Image.BICUBIC, expand=True)
	angle = math.radians(abs(degrees) % 180)
	if angle > math.pi / 2:
		angle = math.pi - angle
	sin, cos = math.sin(angle), math.cos(angle)
	long_side, short_side = max(width, height), min(width, height)
	if short_side <= 2 * sin * cos * long_side or abs(sin - cos) < 1e-10:
		x = 0.5 * short_side
		crop_w, crop_h = (x / sin, x / cos) if width >= height else (x / cos, x / sin)
	else:
		cos2 = cos * cos - sin * sin
		crop_w, crop_h = (width * cos - height * sin) / cos2, (height * cos - width * sin) / cos2
	left, top = (rotated.width - crop_w) / 2, (rotated.height - crop_h) / 2
	return rotated.crop((round(left), round(top), round(left + crop_w), round(top + crop_h)))


def expand(image: Image.Image, size, fill="blur", color=None) -> Image.Image:
	width, height = image.size
	if isinstance(size, str) and ":" in size:
		a, b = (float(part) for part in size.split(":", 1))
		ratio = a / b
	else:
		w, h = target_size(size)
		ratio = w / h
	if width / height > ratio:
		canvas = (width, round(width / ratio))
	else:
		canvas = (round(height * ratio), height)
	if canvas == image.size:
		return image
	if fill == "color" and color:
		background = Image.new("RGB", canvas, color)
	else:
		background = cover(image.convert("RGB"), canvas).filter(ImageFilter.GaussianBlur(max(canvas) / 30))
		background = ImageEnhance.Brightness(background).enhance(0.92)
	background = background.convert("RGBA")
	background.alpha_composite(image.convert("RGBA"), ((canvas[0] - width) // 2, (canvas[1] - height) // 2))
	return background.convert("RGB") if image.mode == "RGB" else background


def frame(image: Image.Image, color, width: float = 0.03) -> Image.Image:
	width = _clamp(width, 0.005, 0.2, "width")
	border = max(1, round(min(image.size) * width))
	return ImageOps.expand(image.convert("RGB") if image.mode == "RGB" else image, border=border, fill=color)


def round_corners(image: Image.Image, radius: float = 0.05) -> Image.Image:
	radius = _clamp(radius, 0, 0.5, "radius")
	result = image.convert("RGBA")
	mask = Image.new("L", (result.width * 2, result.height * 2), 0)
	ImageDraw.Draw(mask).rounded_rectangle((0, 0, mask.width - 1, mask.height - 1), radius=round(min(mask.size) * radius), fill=255)
	mask = mask.resize(result.size, Image.LANCZOS)
	result.putalpha(ImageChops.multiply(result.getchannel("A"), mask))
	return result


def place(canvas_size: tuple[int, int], item_size: tuple[int, int], corner: str, padding: int) -> tuple[int, int]:
	if corner not in CORNERS:
		raise PhotoError(f"corner must be one of {', '.join(CORNERS)}.")
	w, h = canvas_size
	iw, ih = item_size
	x = padding if "left" in corner else w - iw - padding if "right" in corner else (w - iw) // 2
	y = padding if "top" in corner else h - ih - padding if "bottom" in corner else (h - ih) // 2
	return (x, y)


def watermark(image: Image.Image, logo: Image.Image, corner="bottom-right", size=0.14, padding=0.04, opacity=0.9) -> Image.Image:
	size = _clamp(size, 0.04, 0.5, "size")
	padding = _clamp(padding, 0, 0.2, "padding")
	opacity = _clamp(opacity, 0.05, 1, "opacity")
	logo = logo.convert("RGBA")
	width = round(image.width * size)
	logo = logo.resize((width, max(1, round(logo.height * width / logo.width))), Image.LANCZOS)
	if opacity < 1:
		logo.putalpha(logo.getchannel("A").point(lambda x: round(x * opacity)))
	result = image.convert("RGBA")
	result.alpha_composite(logo, place(result.size, logo.size, corner, round(min(result.size) * padding)))
	return result if has_alpha(image) else result.convert("RGB")


def soft_shadow(cutout: Image.Image, blur: float, opacity: float, offset: tuple[int, int]) -> Image.Image:
	pad = round(blur * 3)
	shadow = Image.new("RGBA", (cutout.width + pad * 2, cutout.height + pad * 2), (0, 0, 0, 0))
	mask = cutout.getchannel("A").point(lambda x: round(x * opacity))
	shadow.paste((0, 0, 0, 255), (pad + offset[0], pad + offset[1]), mask)
	return shadow.filter(ImageFilter.GaussianBlur(blur))


def product_photo(image: Image.Image, background: Image.Image, padding: float = 0.12, shadow: bool = True, cutout: Image.Image | None = None) -> Image.Image:
	padding = _clamp(padding, 0, 0.4, "padding")
	cut = cutout or remove_background(image)
	canvas = background.convert("RGBA")
	room = (round(canvas.width * (1 - 2 * padding)), round(canvas.height * (1 - 2 * padding)))
	cut = contain(cut, room)
	x, y = (canvas.width - cut.width) // 2, (canvas.height - cut.height) // 2
	if shadow:
		blur = max(4, cut.height / 30)
		layer = soft_shadow(cut, blur, 0.35, (0, round(cut.height * 0.03)))
		pad = round(blur * 3)
		canvas.alpha_composite(layer, (x - pad, y - pad))
	canvas.alpha_composite(cut, (x, y))
	return canvas.convert("RGB")
