# Copyright (c) 2026, Abraham Kalungi
# License: AGPL-3.0. See license.txt

import re
from difflib import SequenceMatcher

import frappe
import numpy as np
from frappe.utils import cint
from PIL import Image, ImageDraw

from frappe_social_media.core import fonts, graphics, photo

CACHE_KEY = "social_ocr:{}"
CACHE_SECONDS = 86400
MIN_SCORE = 0.5
INK_DISTANCE = 60
MIN_SHRINK = 0.55
MATCH_RATIO = 0.6

_engine = None


class RewriteError(graphics.SpecError):
	pass


def engine():
	global _engine
	if _engine is None:
		try:
			from rapidocr import RapidOCR
		except ImportError:
			raise RewriteError("Reading text from images needs the rapidocr package on the server.") from None
		try:
			_engine = RapidOCR(params={"Global.log_level": "critical"})
		except Exception:
			_engine = RapidOCR()
	return _engine


def _hex(rgb) -> str:
	return "#{:02X}{:02X}{:02X}".format(*(int(v) for v in rgb[:3]))


def _box_of(points, size) -> list[int]:
	xs = [p[0] for p in points]
	ys = [p[1] for p in points]
	x0, y0 = max(0, int(min(xs))), max(0, int(min(ys)))
	x1, y1 = min(size[0], round(max(xs))), min(size[1], round(max(ys)))
	return [x0, y0, max(1, x1 - x0), max(1, y1 - y0)]


def _border(pixels: np.ndarray) -> np.ndarray:
	return np.concatenate([pixels[0], pixels[-1], pixels[:, 0], pixels[:, -1]])


def _mode_color(pixels: np.ndarray) -> tuple[np.ndarray, float]:
	quantized = (pixels // 8).astype(np.int64)
	keys = quantized[:, 0] * 1024 + quantized[:, 1] * 32 + quantized[:, 2]
	values, counts = np.unique(keys, return_counts=True)
	top = values[np.argmax(counts)]
	near = pixels[keys == top]
	color = np.median(near, axis=0)
	share = float((np.sqrt(((pixels - color) ** 2).sum(axis=1)) < 28).mean())
	return color, share


def _inner_components(mask: np.ndarray) -> np.ndarray:
	import cv2

	count, labels, stats, _centroids = cv2.connectedComponentsWithStats(mask.astype(np.uint8), connectivity=8)
	H, W = mask.shape
	keep = np.zeros(count, bool)
	for label in range(1, count):
		x, y, w, h, _area = stats[label]
		keep[label] = x > 0 and y > 0 and x + w < W and y + h < H
	return keep[labels]


def _text_cluster(region: np.ndarray, box_in_region) -> np.ndarray:
	import cv2

	bx, by, bw, bh = box_in_region
	pixels = region.reshape(-1, 3).astype(np.float32)
	criteria = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 20, 1.0)
	_compact, labels, centers = cv2.kmeans(pixels, 3, None, criteria, 2, cv2.KMEANS_PP_CENTERS)
	labels = labels.reshape(region.shape[:2])
	band = np.zeros(labels.shape, bool)
	band[by + bh // 4 : by + bh - bh // 4, bx : bx + bw] = True
	border = np.zeros(labels.shape, bool)
	border[0, :] = border[-1, :] = border[:, 0] = border[:, -1] = True
	best, score = 0, -1.0
	for index in range(3):
		chosen = labels == index
		inside = chosen[band].mean() if band.any() else 0
		outside = chosen[border].mean()
		if inside - outside > score:
			best, score = index, inside - outside
	center = centers[best]
	return np.sqrt(((region.astype(np.float32) - center) ** 2).sum(axis=2)) < 55


def _stroke(mask: np.ndarray) -> float:
	import cv2

	if not mask.any():
		return 0.0
	distance = cv2.distanceTransform(mask.astype(np.uint8), cv2.DIST_L2, 3)
	return 2 * float(np.percentile(distance[mask], 90))


def _ink(rgb: np.ndarray, box) -> dict:
	x, y, w, h = box
	pad = max(2, h // 8)
	H, W = rgb.shape[:2]
	x0, y0, x1, y1 = max(0, x - pad), max(0, y - pad), min(W, x + w + pad), min(H, y + h + pad)
	region = rgb[y0:y1, x0:x1].astype(np.int32)
	background, share = _mode_color(_border(region))
	inset = max(1, h // 7)
	inner = rgb[y + inset : y + h - inset, x + inset : x + w - inset].astype(np.int32)
	if share < 0.6 and inner.shape[0] > 2 and inner.shape[1] > 2:
		inner_background, inner_share = _mode_color(_border(inner))
		outer = float((np.sqrt(((_border(region) - inner_background) ** 2).sum(axis=1)) < 28).mean())
		if inner_share >= 0.8 and outer >= 0.3:
			background, share = inner_background, inner_share
	flat = share >= 0.6
	distance = np.sqrt(((region - background) ** 2).sum(axis=2))
	if flat:
		mask = distance > INK_DISTANCE
		if mask.sum() < 4:
			mask = distance > INK_DISTANCE / 2
		mask = _inner_components(mask)
		if mask.any():
			text = np.median(region[mask], axis=0)
			inside = np.zeros(mask.shape, bool)
			inside[max(0, y - y0) : y - y0 + h, max(0, x - x0) : x - x0 + w] = True
			mask |= inside & _inner_components(np.sqrt(((region - text) ** 2).sum(axis=2)) < 70)
	else:
		mask = _text_cluster(region, (x - x0, y - y0, w, h))
		if mask.any():
			import cv2

			text = np.median(region[mask], axis=0)
			size = max(3, (h // 2) | 1)
			local = cv2.medianBlur(region.astype(np.uint8), min(size, 31)).astype(np.int32)
			stands_out = np.sqrt(((region - local) ** 2).sum(axis=2)) > 50
			like_text = np.sqrt(((region - text) ** 2).sum(axis=2)) < 90
			mask |= stands_out & like_text
	keep = np.zeros_like(mask)
	inner = max(1, pad // 2)
	keep[max(0, y - y0 - inner) : y - y0 + h + inner, max(0, x - x0 - inner) : x - x0 + w + inner] = True
	mask &= keep
	color = np.median(region[mask], axis=0) if mask.any() else (255 - background)
	rows = np.where(mask.any(axis=1))[0]
	cols = np.where(mask.any(axis=0))[0]
	ink_box = [x0 + int(cols[0]), y0 + int(rows[0]), int(cols[-1] - cols[0] + 1), int(rows[-1] - rows[0] + 1)] if len(rows) else box
	return {
		"region": (x0, y0, x1, y1),
		"mask": mask,
		"background": tuple(int(v) for v in background),
		"color": tuple(int(v) for v in color),
		"flat": flat,
		"ink": ink_box,
		"stroke": _stroke(mask),
	}


def _weight(text: str, ink: dict) -> str:
	probe = fonts.font(fonts.DEFAULT_FAMILY, 100, "regular")
	left, _top, right, _bottom = probe.getbbox(text)
	size = 100 * ink["ink"][2] / max(1, right - left)
	ratio = ink["stroke"] / max(1.0, size)
	return "bold" if ratio >= 0.14 else "semibold" if ratio >= 0.128 else "regular"


def _align(box, size, boxes) -> str:
	W = size[0]
	center = (box[0] + box[2] / 2) / W
	if abs(center - 0.5) < 0.04 and box[2] < W * 0.95:
		return "center"
	right = box[0] + box[2]
	for other in boxes:
		if other is box:
			continue
		if abs(other[0] + other[2] - right) < W * 0.012 and abs(other[0] - box[0]) > W * 0.02:
			return "right"
	if box[0] > W * 0.6:
		return "right"
	return "left"


def _order(lines: list[dict]) -> list[dict]:
	rows = []
	for line in sorted(lines, key=lambda item: item["box"][1] + item["box"][3] / 2):
		center = line["box"][1] + line["box"][3] / 2
		for row in rows:
			if abs(row["center"] - center) < min(row["height"], line["box"][3]) / 2:
				row["lines"].append(line)
				break
		else:
			rows.append({"center": center, "height": line["box"][3], "lines": [line]})
	return [line for row in rows for line in sorted(row["lines"], key=lambda item: item["box"][0])]


def read(image: Image.Image) -> list[dict]:
	rgb_image = image.convert("RGB")
	result = engine()(np.array(rgb_image)[:, :, ::-1])
	boxes = getattr(result, "boxes", None)
	if boxes is None or not len(boxes):
		return []
	rgb = np.array(rgb_image)
	lines = []
	for points, text, score in zip(result.boxes, result.txts, result.scores, strict=False):
		text = str(text or "").strip()
		if not text or float(score) < MIN_SCORE:
			continue
		box = _box_of(points, rgb_image.size)
		ink = _ink(rgb, box)
		lines.append(
			{
				"text": text,
				"box": box,
				"ink": ink["ink"],
				"color": _hex(ink["color"]),
				"background": _hex(ink["background"]),
				"weight": _weight(text, ink),
			}
		)
	boxes = [line["box"] for line in lines]
	for line in lines:
		line["align"] = _align(line["box"], rgb_image.size, boxes)
	lines = _order(lines)
	for number, line in enumerate(lines, 1):
		line["line"] = number
	return lines


def lines_of(media_id: int, image: Image.Image | None = None) -> list[dict]:
	key = CACHE_KEY.format(cint(media_id))
	cached = frappe.cache.get_value(key)
	if cached is not None:
		return cached
	lines = read(image if image is not None else graphics.load_image(media_id))
	frappe.cache.set_value(key, lines, expires_in_sec=CACHE_SECONDS)
	return lines


def describe(media_id: int) -> str:
	image = graphics.load_image(media_id)
	lines = lines_of(media_id, image)
	W, H = image.size
	colors = ", ".join(f"{_hex(rgb)} {round(share * 100)}%" for rgb, share in photo.palette(image, 6) if share >= 0.02)
	out = [f"Image {media_id} · {W}x{H} · main colors: {colors}"]
	if not lines:
		out.append("No text found.")
	for line in lines:
		x, y, w, h = line["box"]
		out.append(
			f"{line['line']}. {line['text']!r} at [{x / W:.3f}, {y / H:.3f}, {w / W:.3f}, {h / H:.3f}] · "
			f"{line['color']} on {line['background']} · {line['weight']} · {line['align']} · {line['ink'][3] / W:.3f} tall"
		)
	return "\n".join(out)


def _norm(text: str) -> str:
	return re.sub(r"[\W_]+", "", str(text or "").lower())


def find_line(lines: list[dict], change: dict, where: str) -> dict | None:
	if change.get("line") not in (None, ""):
		number = cint(change["line"])
		line = next((line for line in lines if line["line"] == number), None)
		if not line:
			raise RewriteError(f"{where}: there is no line {number}. Lines go from 1 to {len(lines)}.")
		return line
	find = change.get("find")
	if find in (None, ""):
		return None
	wanted = _norm(find)
	best, score = None, 0.0
	for line in lines:
		have = _norm(line["text"])
		ratio = 1.0 if wanted and wanted in have else SequenceMatcher(None, wanted, have).ratio()
		if ratio > score:
			best, score = line, ratio
	if score < MATCH_RATIO:
		raise RewriteError(f"{where}: no line reads like {find!r}. Use read_image_text and pass line numbers.")
	return best


def _erase(rgb: np.ndarray, line: dict) -> None:
	import cv2

	ink = _ink(rgb, line["box"])
	x0, y0, x1, y1 = ink["region"]
	mask = (ink["mask"] * 255).astype(np.uint8)
	grow = max(2, (y1 - y0) // 10)
	mask = cv2.dilate(mask, np.ones((grow * 2 + 1, grow * 2 + 1), np.uint8))
	region = rgb[y0:y1, x0:x1].astype(np.float32)
	bg = np.array(ink["background"], np.float32)
	fg = np.array(ink["color"], np.float32)
	segment = fg - bg
	t = np.clip(((region - bg) * segment).sum(axis=2) / max(1.0, float((segment**2).sum())), 0, 2)
	if ink["flat"]:
		off = np.linalg.norm(region - (bg + t[..., None] * segment), axis=2)
		x, y, w, h = line["box"]
		edge = max(2, round(ink["stroke"]))
		core = np.zeros(mask.shape, bool)
		core[max(0, y - y0 - edge) : y - y0 + h + edge, max(0, x - x0 - edge) : x - x0 + w + edge] = True
		mask[(off > 40) & ~core] = 0
		other = np.linalg.norm(region - bg, axis=2) > INK_DISTANCE
		mask[other & core & _inner_components(other)] = 255
		region = rgb[y0:y1, x0:x1]
		region[mask > 0] = ink["background"]
		return
	mask = cv2.dilate(mask, np.ones((3, 3), np.uint8), iterations=max(1, round(ink["stroke"] / 4)))
	full = np.zeros(rgb.shape[:2], np.uint8)
	full[y0:y1, x0:x1] = mask
	rgb[:] = cv2.inpaint(rgb, full, max(3, grow * 2), cv2.INPAINT_TELEA)


def _family(role: str | None, size_px: int, width: int) -> str:
	if role and role not in ("heading", "body"):
		return role
	return graphics.font_family(role or ("heading" if size_px >= width * 0.05 else "body"))


def original_size(line: dict, family: str, weight) -> int:
	probe = 100
	font = fonts.font(family, probe, weight)
	left, _top, right, _bottom = font.getbbox(line["text"])
	by_width = probe * line["ink"][2] / max(1, right - left)
	cap = font.getbbox("H")
	by_height = probe * line["box"][3] / max(1, (font.getbbox("Hg")[3] - cap[1]) * 1.15)
	return max(graphics.MIN_TEXT, round(min(by_width, by_height * 1.25)))


def _fit(text: str, family: str, weight, size: int, max_width: int, max_height: int) -> tuple:
	for _attempt in range(80):
		font = fonts.font(family, size, weight)
		left, top, right, bottom = font.getbbox(text)
		tall = font.getbbox("Hg")[3] - font.getbbox("H")[1]
		if (right - left > max_width or tall > max_height) and size > graphics.MIN_TEXT:
			size = max(graphics.MIN_TEXT, int(size * 0.96))
			continue
		return font, size, (left, top, right, bottom)
	return font, size, font.getbbox(text)


def _room(rgb: np.ndarray, line: dict, align: str) -> tuple[int, int]:
	H, W = rgb.shape[:2]
	x, y, w, h = line["box"]
	background = np.array(Image.new("RGB", (1, 1), line["background"]).getpixel((0, 0)), np.int32)
	band = rgb[max(0, y) : min(H, y + h)].astype(np.int32)
	free = (np.sqrt(((band - background) ** 2).sum(axis=2)) < 28).mean(axis=0) > 0.97
	margin = max(4, round(W * 0.03))
	gap = max(2, h // 3)

	def reach(start, step):
		position, run = start, 0
		while 0 <= position < W and free[position]:
			position += step
			run += 1
		if run <= gap or not (0 <= position < W):
			return start + step * max(0, run - 1) if not (0 <= position < W) else start
		return start + step * (run - gap)

	left = x if align == "left" else reach(x - 1, -1)
	right = x + w if align == "right" else reach(x + w, 1)
	left = max(left, margin) if align != "left" else left
	right = min(right, W - margin) if align != "right" else right
	return int(min(left, x)), int(max(right, x + w))


def _draw(canvas: Image.Image, text: str, line: dict, change: dict, ctx, rgb=None) -> str:
	W, H = canvas.size
	box = change.get("box")
	if box:
		bx = graphics._box_fractions(box, canvas.size)
		x, y, w, h = round(bx[0] * W), round(bx[1] * H), round(bx[2] * W), round(bx[3] * H)
	else:
		x, y, w, h = line["box"]
	align = change.get("align") or line.get("align", "left")
	weight = change.get("weight") or line.get("weight", "regular")
	family = _family(change.get("font"), h, W)
	if change.get("size"):
		wanted = round(float(graphics._fraction(change["size"], W, 1.0)) * W) if float(change["size"]) <= 1 else cint(change["size"])
	elif box or not line.get("text"):
		wanted = round(h * 0.75)
	else:
		wanted = original_size(line, family, weight)
	room = w
	if change.get("width"):
		room = max(room, round(float(graphics._fraction(change["width"], W)) * W))
	elif rgb is not None and not box:
		left, right = _room(rgb, line, align)
		if align == "center":
			middle = x + w / 2
			room = max(w, 2 * min(middle - left, right - middle))
		elif align == "right":
			room = max(w, x + w - left)
		else:
			room = max(w, right - x)
	font, size, (left, _top, right, _bottom) = _fit(text, family, weight, wanted, room, round(h * line.get("height_limit", 1.05)))
	color = ctx.color(change["color"], "color") if change.get("color") else line.get("draw_color") or Image.new("RGB", (1, 1), line["color"]).getpixel((0, 0))
	width = right - left
	cx = x + (w - width) / 2 - left if align == "center" else x + w - width - left if align == "right" else x - left
	ref_top, ref_bottom = font.getbbox("H")[1], font.getbbox("Hg")[3]
	cy = y + (h - (ref_bottom - ref_top)) / 2 - ref_top
	ImageDraw.Draw(canvas).text((cx, cy), text, font=font, fill=color, anchor="la")
	note = f"{size}px"
	if width > room or size <= graphics.MIN_TEXT:
		note += " · too long for its space: shorten it or give a wider box"
	elif size < wanted * MIN_SHRINK:
		note += f" · shrunk from {wanted}px to fit: shorten it"
	return note


def _pairs(mapping: list[dict], ctx) -> tuple[np.ndarray, np.ndarray]:
	sources, targets = [], []
	for index, item in enumerate(mapping or []):
		if not isinstance(item, dict) or not item.get("from") or not item.get("to"):
			raise RewriteError(f"recolor[{index}] needs from and to, like {{from: '#FFC93C', to: 'brand.primary'}}.")
		sources.append(ctx.color(item["from"], f"recolor[{index}].from")[:3])
		targets.append(ctx.color(item["to"], f"recolor[{index}].to")[:3])
	return np.array(sources, np.float32).reshape(-1, 3), np.array(targets, np.float32).reshape(-1, 3)


def map_color(color, sources: np.ndarray, targets: np.ndarray, tolerance: float = 70) -> tuple:
	rgb = np.array(Image.new("RGB", (1, 1), color).getpixel((0, 0)) if isinstance(color, str) else color[:3], np.float32)
	if not len(sources):
		return tuple(int(v) for v in rgb)
	distance = np.linalg.norm(sources - rgb, axis=1)
	nearest = int(np.argmin(distance))
	if distance[nearest] > tolerance:
		return tuple(int(v) for v in rgb)
	return tuple(int(v) for v in np.clip(targets[nearest] + (rgb - sources[nearest]), 0, 255))


def flatness(rgb: np.ndarray, text_boxes=()) -> np.ndarray:
	import cv2

	gray = cv2.cvtColor(rgb.astype(np.uint8), cv2.COLOR_RGB2GRAY).astype(np.float32)
	mean = cv2.blur(gray, (9, 9))
	spread = np.sqrt(np.maximum(cv2.blur(gray * gray, (9, 9)) - mean * mean, 0))
	flat = np.clip(1 - (spread - 2) / 4, 0, 1)
	near = cv2.blur(flat, (25, 25))
	solid = (near > 0.6).astype(np.float32)
	flat = np.maximum(flat, cv2.dilate(solid, np.ones((17, 17), np.uint8)) * (near > 0.3))
	for x, y, w, h in text_boxes:
		flat[max(0, y) : y + h, max(0, x) : x + w] = 1
	return cv2.GaussianBlur(flat, (5, 5), 0)


def _recolor(image: Image.Image, mapping: list[dict], ctx, text_boxes=()) -> Image.Image:
	if not mapping:
		return image
	src, tgt = _pairs(mapping, ctx)
	sources, targets = list(src), list(tgt)
	for color, share in photo.palette(image, 8):
		if share >= 0.01 and all(np.linalg.norm(np.subtract(color, s_)) > 40 for s_ in src):
			sources.append(np.array(color, np.float32))
			targets.append(np.array(color, np.float32))
	src, tgt = np.array(sources, np.float32), np.array(targets, np.float32)
	rgb = np.array(image.convert("RGB")).astype(np.float32)
	gate = flatness(rgb, text_boxes).reshape(-1, 1)
	flat = rgb.reshape(-1, 3)
	out = flat.copy()
	step = 250000
	for start in range(0, len(flat), step):
		chunk = flat[start : start + step]
		distance = np.linalg.norm(chunk[:, None, :] - src[None, :, :], axis=2)
		nearest = np.argsort(distance, axis=1)[:, :2]
		a, b = src[nearest[:, 0]], src[nearest[:, 1]]
		ta, tb = tgt[nearest[:, 0]], tgt[nearest[:, 1]]
		segment = b - a
		length = np.maximum((segment**2).sum(axis=1), 1.0)
		t = np.clip(((chunk - a) * segment).sum(axis=1) / length, 0, 1)[:, None]
		residual = chunk - (a + t * segment)
		moved = ta + t * (tb - ta) + residual
		far = np.linalg.norm(residual, axis=1)
		weight = np.clip(1 - (far - 45) / 80, 0, 1)[:, None] * gate[start : start + step]
		out[start : start + step] = chunk + weight * (moved - chunk)
	return Image.fromarray(np.clip(out.reshape(rgb.shape), 0, 255).astype(np.uint8))


def _logo(canvas: Image.Image, spec: dict, lines, ctx) -> str:
	W, H = canvas.size
	line = find_line(lines, spec, "logo") if (spec.get("line") or spec.get("find")) else None
	if spec.get("box"):
		bx = graphics._box_fractions(spec["box"], canvas.size)
		x, y, w, h = round(bx[0] * W), round(bx[1] * H), round(bx[2] * W), round(bx[3] * H)
	elif line:
		x, y, w, h = line["box"]
	else:
		raise RewriteError("logo needs the line number of the old logo or name, or a box.")
	align = spec.get("align") or (line.get("align") if line else "center")
	behind = np.array(canvas.convert("RGB").crop((max(0, x), max(0, y), min(W, x + w), min(H, y + h))), np.float32)
	dark_spot = behind.size and _luminance(behind.reshape(-1, 3).mean(axis=0)) < 0.35
	choice = spec.get("media") or ("logo_reversed" if dark_spot else "logo")
	mark = ctx.media(choice, "logo.media")
	has_reversed = bool(frappe.db.get_single_value("Social Brand Kit", "logo_reversed"))
	mark = photo.contain(mark.convert("RGBA"), (max(1, w), max(1, h)))
	px = x + (w - mark.width) // 2 if align == "center" else x + w - mark.width if align == "right" else x
	py = y + (h - mark.height) // 2
	layer = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
	layer.paste(mark, (int(px), int(py)), mark)
	canvas.alpha_composite(layer)
	note = f"logo {mark.width}x{mark.height}px"
	pixels = np.array(mark, np.float32).reshape(-1, 4)
	solid = pixels[pixels[:, 3] > 128][:, :3]
	if len(solid) and behind.size and _contrast(solid.mean(axis=0), behind.reshape(-1, 3).mean(axis=0)) < 2:
		note += (
			" · hard to see on this spot: upload a reversed logo in the brand kit, or give logo a box on a lighter or darker area"
			if dark_spot and not has_reversed
			else " · hard to see on this spot: give logo a box on a lighter or darker area"
		)
	return note


def _luminance(rgb) -> float:
	channels = [c / 255 for c in rgb[:3]]
	linear = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
	return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def _contrast(a, b) -> float:
	la, lb = sorted((_luminance(a), _luminance(b)), reverse=True)
	return (la + 0.05) / (lb + 0.05)


def _is_flat_behind(rgb: np.ndarray, line: dict) -> bool:
	x, y, w, h = line["box"]
	pad = max(2, h // 8)
	H, W = rgb.shape[:2]
	region = rgb[max(0, y - pad) : min(H, y + h + pad), max(0, x - pad) : min(W, x + w + pad)].astype(np.int32)
	return _mode_color(_border(region))[1] >= 0.6


def _crowded(line: dict, lines: list[dict]) -> bool:
	x, y, w, h = line["box"]
	for other in lines:
		if other is line:
			continue
		ox, oy, ow, oh = other["box"]
		if ox < x + w and x < ox + ow and oy < y + h and y < oy + oh:
			return True
	return False


def _overlap(a, b) -> float:
	try:
		ax, ay, aw, ah = (float(v) for v in a)
		bx, by, bw, bh = (float(v) for v in b)
	except (TypeError, ValueError):
		return 0.0
	w = min(ax + aw, bx + bw) - max(ax, bx)
	h = min(ay + ah, by + bh) - max(ay, by)
	if w <= 0 or h <= 0:
		return 0.0
	return w * h / max(1e-9, min(aw * ah, bw * bh))


def _merge(previous: list, changes: list) -> list:
	keyed = {}
	for change in [*previous, *changes]:
		if change.get("line") not in (None, ""):
			key = f"line:{change['line']}"
		elif change.get("find"):
			key = f"find:{change['find']}"
		else:
			key = next(
				(k for k, old in keyed.items() if k.startswith("new:") and _overlap(old.get("box"), change.get("box")) > 0.4),
				f"new:{len(keyed)}",
			)
			keyed.pop(key, None)
		keyed[key] = change
	return list(keyed.values())


def rewrite(media_id, lines=None, recolor=None, logo=None, name: str | None = None) -> tuple:
	media_id = graphics.resolve_media(media_id, "media_id")
	design = graphics.stored(media_id)
	source = media_id
	if design.get("kind") == "rewrite" and frappe.db.exists(graphics.DOCTYPE, design.get("source")):
		source = cint(design["source"])
		lines = _merge(design.get("lines") or [], lines or [])
		recolor = design.get("recolor") if recolor is None else recolor
		logo = design.get("logo") if logo is None else logo
	lines = [dict(change) for change in (lines or []) if isinstance(change, dict)]
	if not lines and not recolor and not logo:
		raise RewriteError("Say what to change: lines, recolor or logo.")
	ctx = graphics.Context({"background": {}, "layers": []}, (1080, 1080))
	image = ctx.media(source, "media_id").convert("RGB")
	found = lines_of(source, image)
	rgb = np.array(image)
	plan = []
	for index, change in enumerate(lines):
		where = f"lines[{index}]"
		line = find_line(found, change, where)
		if line is None and not change.get("box"):
			raise RewriteError(f"{where}: give line (a number from read_image_text), find (its old text) or box for new text.")
		if line is None:
			like = find_line(found, {"line": change.get("like")}, where) if change.get("like") else None
			line = {**(like or {"color": "#000000", "weight": "regular", "align": "left", "box": [0, 0, 1, 1], "ink": [0, 0, 1, 1]}), "line": None}
		elif not change.get("keep"):
			_erase(rgb, line)
		plan.append((change, line))
	for _change, line in plan:
		if line.get("line"):
			line["height_limit"] = 0.88 if _crowded(line, found) else 1.05
	logo_line = find_line(found, logo, "logo") if isinstance(logo, dict) and (logo.get("line") or logo.get("find")) else None
	if logo_line:
		_erase(rgb, logo_line)
	erased = rgb.copy()
	sources, targets = _pairs(recolor or [], ctx)
	flat_text = [line["box"] for line in found if _is_flat_behind(rgb, line)]
	canvas = _recolor(Image.fromarray(rgb), recolor or [], ctx, flat_text).convert("RGBA")
	for _change, line in plan:
		line["draw_color"] = map_color(line.get("color", "#000000"), sources, targets)
	report = []
	for change, line in plan:
		text = str(change.get("text") if change.get("text") is not None else "").replace("\\n", " ").strip()
		label = f"line {line['line']}" if line.get("line") else "new text"
		if change.get("keep"):
			continue
		if not text:
			report.append(f"{label} removed")
			continue
		report.append(f"{label} {text!r} {_draw(canvas, text, line, change, ctx, erased)}")
	if logo:
		report.append(_logo(canvas, logo if isinstance(logo, dict) else {}, found, ctx))
	result = canvas.convert("RGB")
	touched = {line["line"] for _change, line in plan if line.get("line")}
	if isinstance(logo, dict) and logo.get("line"):
		touched.add(cint(logo["line"]))
	kept = [f"{line['line']} {line['text']!r}" for line in found if line["line"] not in touched]
	warnings = []
	if kept:
		warnings.append(
			"lines left as in the original: " + "; ".join(kept)
			+ ". Replace or remove any that belong to the other brand or do not fit the user's post"
		)
	stem = re.sub(r"\s*\(rewritten\)$", "", (frappe.db.get_value(graphics.DOCTYPE, source, "media_name") or "Image").rsplit(".", 1)[0])
	design = {"kind": "rewrite", "source": source, "lines": lines, "recolor": recolor or [], "logo": logo or None}
	doc, _size = graphics.save(result, name or f"{stem} (rewritten)", design, source=source)
	return doc, result.size, report, warnings
