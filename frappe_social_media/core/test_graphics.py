# Copyright (c) 2026, Abraham Kalungi
# License: AGPL-3.0. See license.txt

import hashlib
import io
import json
import re
import time
from pathlib import Path
from unittest.mock import patch

import frappe
from PIL import Image, ImageChops, ImageDraw

from frappe_social_media.ai import agent, brand_kit
from frappe_social_media.ai.test_ai import FlowTestCase
from frappe_social_media.core import fonts, graphics, photo
from frappe_social_media.core.controllers import media as media_controller

SKILL_DIR = Path(frappe.get_app_source_path("frappe_social_media", "skills"), "social-graphics")


def _png(image: Image.Image, kind="PNG") -> bytes:
	buffer = io.BytesIO()
	image.save(buffer, kind)
	return buffer.getvalue()


def _scene(size=(800, 600)) -> Image.Image:
	image = Image.new("RGB", size, (70, 120, 170))
	draw = ImageDraw.Draw(image)
	draw.rectangle((0, size[1] * 0.6, size[0], size[1]), fill=(90, 140, 60))
	draw.ellipse((size[0] * 0.35, size[1] * 0.25, size[0] * 0.65, size[1] * 0.75), fill=(200, 80, 60))
	return image


class GraphicsCase(FlowTestCase):

	def setUp(self):
		super().setUp()
		self.started = frappe.utils.now_datetime()
		kit = frappe.get_doc(brand_kit.DOCTYPE)
		kit.set("colors", [
			{"color_name": "Bread brown", "hex": "#8B4513", "role": "primary"},
			{"color_name": "Butter", "hex": "#F4C430", "role": "accent, buttons"},
			{"color_name": "Ink", "hex": "#1A1A1A", "role": "text"},
			{"color_name": "Cream", "hex": "#FFF8E7", "role": "background"},
		])
		kit.heading_font = "Inter"
		kit.body_font = "Inter"
		kit.logo_primary = None
		kit.save()
		brand_kit.clear_cache()

	def tearDown(self):
		for name in frappe.get_all("Social Media Asset", filters={"creation": [">=", self.started]}, pluck="name"):
			frappe.db.set_value("Social Media Asset", name, "source_media", None)
		for name in frappe.get_all("Social Media Asset", filters={"creation": [">=", self.started]}, pluck="name"):
			from frappe_social_media.core.media import delete_media

			delete_media(name)
		super().tearDown()

	def _photo(self, image=None, name="scene.jpg") -> str:
		return str(media_controller.save_media(_png(image or _scene(), "JPEG"), name).name)

	def _logo(self) -> str:
		logo = Image.new("RGBA", (300, 120), (0, 0, 0, 0))
		ImageDraw.Draw(logo).rounded_rectangle((0, 0, 299, 119), radius=30, fill=(139, 69, 19, 255))
		media_id = str(media_controller.save_media(_png(logo), "logo.png").name)
		frappe.db.set_single_value(brand_kit.DOCTYPE, "logo_primary", media_id)
		frappe.clear_document_cache(brand_kit.DOCTYPE, brand_kit.DOCTYPE)
		return media_id

	def _post(self, session: str) -> str:
		return self.call(session, "create_draft", text="Hi", account_ids=self.accounts)["content"].split(" ")[1]

	def _bytes(self, media_id) -> bytes:
		return graphics.media_bytes(media_id)


class TestRenderer(GraphicsCase):

	def test_sizes(self):
		for name, size in photo.SIZES.items():
			self.assertEqual(graphics.render({"size": name})[0].size, size)
		self.assertEqual(graphics.render({"size": "3:5"})[0].size, (1080, 1800))
		self.assertEqual(graphics.render({"size": {"w": 500, "h": 300}})[0].size, (500, 300))
		with self.assertRaisesRegex(graphics.SpecError, "Unknown size"):
			graphics.render({"size": "huge"})

	def test_gradient_follows_the_angle(self):
		image = graphics.render({"size": {"w": 400, "h": 400}, "background": {"gradient": ["#000000", "#FFFFFF"], "angle": 90}})[0]
		self.assertLess(image.getpixel((10, 200))[0], 60)
		self.assertGreater(image.getpixel((390, 200))[0], 195)
		image = graphics.render({"size": {"w": 400, "h": 400}, "background": {"gradient": ["#000000", "#FFFFFF"], "angle": 180}})[0]
		self.assertLess(image.getpixel((200, 10))[0], 60)
		self.assertGreater(image.getpixel((200, 390))[0], 195)

	def test_photo_background_with_overlay(self):
		media_id = self._photo()
		plain = graphics.render({"size": "portrait", "background": {"photo": media_id}})[0]
		dark = graphics.render({"size": "portrait", "background": {"photo": media_id, "overlay": {"color": "#000000", "opacity": 0.6}}})[0]
		self.assertEqual(plain.size, (1080, 1350))
		mean = lambda image: image.convert("L").resize((1, 1)).getpixel((0, 0))  # noqa: E731
		self.assertLess(mean(dark), mean(plain) * 0.6)
		contained = graphics.render({"size": "story", "background": {"photo": media_id, "fit": "contain"}})[0]
		self.assertEqual(contained.size, (1080, 1920))

	def test_brand_tokens_resolve_from_color_roles(self):
		palette = graphics.brand_palette()
		self.assertEqual(palette, {"primary": "#8B4513", "secondary": "#8B4513", "accent": "#F4C430", "dark": "#1A1A1A", "light": "#FFF8E7"})
		image = graphics.render({"size": {"w": 200, "h": 200}, "background": {"color": "brand.light"}, "layers": [
			{"type": "shape", "fill": "brand.accent", "box": [0, 0, 0.5, 1]}]})[0]
		self.assertEqual(image.getpixel((50, 100)), (0xF4, 0xC4, 0x30))
		self.assertEqual(image.getpixel((150, 100)), (0xFF, 0xF8, 0xE7))
		kit = frappe.get_doc(brand_kit.DOCTYPE)
		kit.set("colors", [])
		kit.save()
		self.assertEqual(graphics.brand_palette(), graphics.FALLBACK)

	def test_missing_brand_colours_are_reported(self):
		spec = {"size": {"w": 200, "h": 200}, "background": {"color": "brand.dark"}, "layers": []}
		self.assertFalse([w for w in graphics.render(spec)[3] if "brand kit has no colours" in w])
		kit = frappe.get_doc(brand_kit.DOCTYPE)
		kit.set("colors", [])
		kit.save()
		self.assertTrue([w for w in graphics.render(spec)[3] if "set_brand_colors" in w])
		plain = {"size": {"w": 200, "h": 200}, "background": {"color": "#000000"}, "layers": []}
		self.assertFalse([w for w in graphics.render(plain)[3] if "brand kit" in w])

	def test_chips_fill_their_box_and_stay_readable(self):
		items = [".co.zm", ".com.zm", ".ac.zm", ".edu.zm", ".sch.zm", ".biz.zm", ".net.zm", ".info.zm"]
		spec = {"size": "portrait", "background": {"color": "brand.light"}, "layers": [
			{"id": "items", "type": "chips", "items": items, "highlight": [".co.zm"], "stagger": True,
				"box": [0.04, 0.3, 0.92, 0.45]}]}
		image, _spec, report, warnings = graphics.render(spec)
		line = next(r for r in report if r.startswith("items "))
		size, rows = int(line.split()[1][:-2]), int(line.split()[2][:-4])
		self.assertGreaterEqual(size, round(graphics.SMALL_TEXT * 1080))
		self.assertGreaterEqual(rows, 2)
		self.assertFalse([w for w in warnings if w.startswith("items")])
		self.assertEqual(image.getpixel((540, 100)), (0xFF, 0xF8, 0xE7))
		for edge in (0, 1079):
			self.assertEqual({image.getpixel((edge, y)) for y in range(400, 1000)}, {(0xFF, 0xF8, 0xE7)})
		many = {**spec, "layers": [{**spec["layers"][0], "items": [f"item {i}" for i in range(40)], "box": [0.1, 0.4, 0.8, 0.1]}]}
		self.assertTrue([w for w in graphics.render(many)[3] if "too small" in w])
		with self.assertRaises(graphics.SpecError):
			graphics.render({**spec, "layers": [{"type": "chips", "items": []}]})

	def test_bold_spans_rows_that_bleed_and_arrows(self):
		spec = {"size": "story", "background": {"color": "#FFFFFF"}, "layers": [
			{"id": "t", "type": "text", "text": "a **great domain** name", "weight": "regular", "box": [0.05, 0.1, 0.9, 0.1], "color": "#000000"},
			{"id": "r", "type": "chips", "rows": [["www. ____", {"text": "www.mine.co.zm", "highlight": True}, "www. ____"], [".ac.zm"]],
				"offsets": [-0.2, 0.3], "box": [0.0, 0.4, 1.0, 0.15], "fill": "#FFFFFF", "stroke": "#000000"},
			{"id": "a", "type": "shape", "shape": "arrow", "from": [0.9, 0.22], "to": [0.8, 0.38], "curve": -0.8}]}
		image, _spec, report, warnings = graphics.render(spec)
		self.assertTrue(next(r for r in report if r.startswith("t ")))
		cut = next(w for w in warnings if w.startswith("r text cut"))
		self.assertIn("www. ____", cut)
		self.assertNotIn(".ac.zm", cut)
		self.assertNotIn("mine", cut)
		with self.assertRaises(graphics.SpecError):
			graphics.render({**spec, "layers": [{"type": "shape", "shape": "arrow", "from": [0.1, 0.1]}]})
		with self.assertRaises(graphics.SpecError):
			graphics.render({**spec, "layers": [{"type": "chips", "rows": [[]]}]})
		plain = graphics.render({**spec, "layers": [{**spec["layers"][0], "text": "a great domain name"}]})[0]
		self.assertNotEqual(list(image.crop((0, 192, 1080, 384)).getdata()), list(plain.crop((0, 192, 1080, 384)).getdata()))

	def test_pixel_units_from_weak_models(self):
		spec = {"size": "story", "background": {"color": "#E4F5F4"}, "layers": [
			{"id": "a", "type": "shape", "shape": "arrow", "from": [950, 670], "to": [860, 870], "stroke": {"color": "#000000", "width": 6}},
			{"id": "p", "type": "shape", "shape": "rounded", "box": [-150, 900, 300, 120], "radius": 60, "fill": "#FFFFFF"},
			{"id": "c", "type": "chips", "rows": [["a.zm"]], "offsets": [40], "box": [0, 1100, 1080, 100], "gap": 20, "shadow": {"blur": 12, "offset": [0, 6]}}]}
		image, clean, _report, _warnings = graphics.render(spec)
		self.assertEqual(image.getpixel((5, 5)), (228, 245, 244))
		self.assertEqual(image.getpixel((540, 300)), (228, 245, 244))
		self.assertAlmostEqual(clean["layers"][1]["box"][0], -150 / 1080, places=4)
		self.assertLessEqual(clean["layers"][0]["stroke"]["width"], 0.01)
		self.assertEqual(image.getpixel((100, 960)), (255, 255, 255))
		self.assertEqual(image.getpixel((160, 960)), (228, 245, 244))

	def test_bold_punctuation_and_labels_stay_on_their_shapes(self):
		words = graphics._rich_words("with a **.zm domain**.")
		self.assertEqual(words[-1], [("domain", True), (".", False)])
		spec = {"size": "story", "background": {"color": "#FFFFFF"}, "layers": [
			{"id": "pill", "type": "shape", "shape": "rounded", "box": [0.1, 0.88, 0.5, 0.06], "fill": "#000000"},
			{"id": "label", "type": "text", "text": "www.x.zm", "box": [0.12, 0.89, 0.46, 0.04], "color": "#FFFFFF"},
			{"id": "alone", "type": "text", "text": "hello", "box": [0.1, 0.02, 0.8, 0.05], "color": "#000000"}]}
		_image, _spec, _report, warnings = graphics.render(spec)
		self.assertTrue(any(w.startswith("label and the shape behind it") for w in warnings))
		self.assertIn("alone moved into the story safe zone", warnings)

	def test_escaped_line_breaks_and_empty_canvas(self):
		spec = {"size": "portrait", "background": {"color": "brand.dark"}, "layers": [
			{"id": "t", "type": "text", "text": "one\\ntwo", "box": [0.08, 0.08, 0.84, 0.2]}]}
		_image, _spec, report, warnings = graphics.render(spec)
		self.assertIn(" 2l ", next(r for r in report if r.startswith("t ")) + " ")
		self.assertTrue([w for w in warnings if w.startswith("content covers only")])
		full = {**spec, "layers": [*spec["layers"], {"type": "chips", "items": [".co.zm", ".com.zm", ".ac.zm", ".edu.zm", ".sch.zm", ".biz.zm", ".net.zm", ".info.zm"], "box": [0.05, 0.3, 0.9, 0.6]}]}
		self.assertFalse([w for w in graphics.render(full)[3] if w.startswith("content covers")])

	def test_photo_colors_come_from_the_photo(self):
		media_id = self._photo(Image.new("RGB", (300, 300), (30, 90, 160)))
		colors = photo.photo_colors(graphics.load_image(media_id))
		self.assertEqual(set(colors), {"dominant", "accent", "muted", "soft"})
		image = graphics.render({"size": {"w": 300, "h": 300}, "background": {"color": "photo.muted"}, "layers": [
			{"type": "image", "media": media_id, "fit": "cover", "box": [0.5, 0.5, 0.5, 0.5]}]})[0]
		r, _g, b = image.getpixel((10, 10))
		self.assertGreater(b, r)

	def test_text_fits_its_box_and_never_overflows(self):
		box = [0.2, 0.3, 0.4, 0.2]
		spec = {"size": {"w": 1000, "h": 1000}, "background": {"color": "#FFFFFF"}, "layers": [
			{"id": "t", "type": "text", "text": "A rather long headline that cannot fit at the size asked for here", "size": 200, "color": "#000000", "box": box}]}
		image, _spec, report, warnings = graphics.render(spec)
		ink = ImageChops.difference(image, Image.new("RGB", image.size, "#FFFFFF")).getbbox()
		self.assertGreaterEqual(ink[0], 200 - 1)
		self.assertGreaterEqual(ink[1], 300 - 1)
		self.assertLessEqual(ink[2], 600 + 1)
		self.assertLessEqual(ink[3], 500 + 1)
		size = int(re.search(r"t (\d+)px", report[0]).group(1))
		self.assertLess(size, 200)
		self.assertTrue(any("shrunk" in w for w in warnings))
		huge = {"size": {"w": 400, "h": 400}, "background": {"color": "#FFFFFF"}, "layers": [
			{"type": "text", "text": "x" * 500, "color": "#000000", "box": [0.9, 0.9, 0.5, 0.5], "max_lines": 2}]}
		image = graphics.render(huge)[0]
		ink = ImageChops.difference(image, Image.new("RGB", image.size, "#FFFFFF")).getbbox()
		self.assertLessEqual(ink[2], 400)
		self.assertLessEqual(ink[3], 400)

	def test_auto_color_and_contrast_report(self):
		spec = {"size": "square", "background": {"color": "#111111"}, "layers": [{"id": "h", "type": "text", "text": "Hello there"}]}
		_image, _s, report, warnings = graphics.render(spec)
		self.assertFalse(warnings)
		self.assertGreater(float(re.search(r"c([\d.]+)", report[0]).group(1)), 10)
		low = {"size": "square", "background": {"color": "#777777"}, "layers": [{"id": "h", "type": "text", "text": "Hello", "color": "#888888"}]}
		self.assertTrue(any("contrast" in w for w in graphics.render(low)[3]))

	def test_story_keeps_text_in_the_safe_zone(self):
		spec = {"size": "story", "background": {"color": "#FFFFFF"}, "layers": [
			{"id": "top", "type": "text", "text": "Right at the top", "color": "#000000", "box": [0.1, 0.0, 0.8, 0.1]}]}
		image, _s, _r, warnings = graphics.render(spec)
		ink = ImageChops.difference(image, Image.new("RGB", image.size, "#FFFFFF")).getbbox()
		self.assertGreaterEqual(ink[1], round(1920 * graphics.STORY_SAFE) - 1)
		self.assertIn("top moved into the story safe zone", warnings)

	def test_layers_highlight_images_shapes_and_logo(self):
		self._logo()
		media_id = self._photo()
		spec = {"size": "portrait", "background": {"gradient": ["brand.primary", "brand.dark"], "angle": 135, "texture": "paper"}, "layers": [
			{"id": "photo", "type": "image", "media": media_id, "fit": "cover", "box": [0.1, 0.1, 0.8, 0.4], "radius": 0.05, "shadow": True},
			{"id": "pill", "type": "text", "text": "NEW", "highlight": {"color": "brand.accent"}, "box": [0.1, 0.55, 0.3, 0.06], "letter_spacing": 0.1},
			{"id": "lines", "type": "text", "text": "Line one\nLine two", "highlight": {"color": "#FFFFFF", "per_line": True}, "box": [0.1, 0.65, 0.8, 0.12]},
			{"id": "rule", "type": "shape", "shape": "dashed", "fill": "#FFFFFF", "box": [0.1, 0.8, 0.8, 0]},
			{"id": "bars", "type": "shape", "shape": "barcode", "box": [0.1, 0.83, 0.3, 0.05], "fill": "#FFFFFF"},
			{"id": "dot", "type": "shape", "shape": "circle", "fill": "brand.accent", "stroke": {"color": "#FFFFFF", "width": 0.004}, "box": [0.45, 0.83, 0.05, 0.04], "opacity": 0.5},
			{"id": "logo", "type": "image", "media": "logo:auto", "box": [0.8, 0.88, 0.12, 0.06], "align": "bottom-right"},
		]}
		start = time.monotonic()
		first = graphics.render(spec)
		self.assertLess(time.monotonic() - start, 3)
		second = graphics.render(spec)
		self.assertEqual(first[0].tobytes(), second[0].tobytes())

	def test_bad_specs_explain_the_fix(self):
		cases = {
			"Unknown spec keys": {"size": "square", "colour": "red"},
			"type must be text, image, shape or chips": {"layers": [{"type": "video"}]},
			"unknown keys fontsize": {"layers": [{"type": "text", "text": "hi", "fontsize": 30}]},
			"is not a color": {"background": {"color": "reddish"}},
			"unknown brand.tertiary": {"background": {"color": "brand.tertiary"}},
			"box must be": {"layers": [{"type": "text", "text": "hi", "box": [0, 0]}]},
			"no media 999999": {"layers": [{"type": "image", "media": 999999}]},
			"text is empty": {"layers": [{"type": "text", "text": " "}]},
			"used twice": {"layers": [{"id": "a", "type": "text", "text": "x"}, {"id": "a", "type": "text", "text": "y"}]},
			"has no logo": {"layers": [{"type": "image", "media": "logo"}]},
		}
		for message, spec in cases.items():
			with self.assertRaisesRegex(graphics.SpecError, message):
				graphics.render(spec)

	def test_changes_merge_by_layer_id(self):
		spec = graphics.validate({"size": "square", "background": {"color": "#FFFFFF"}, "layers": [
			{"id": "headline", "type": "text", "text": "Old", "size": 80},
			{"id": "sub", "type": "text", "text": "Keep"},
			{"id": "logo", "type": "shape", "fill": "#000000", "box": [0.8, 0.8, 0.1, 0.1]}]})
		changed = graphics.apply_changes(spec, {
			"layers": [{"id": "headline", "size": 120}, {"id": "logo", "remove": True}, {"id": "cta", "type": "text", "text": "Buy"}, {"index": 1, "color": "#FF0000"}],
			"background": {"gradient": ["#000000", "#FFFFFF"]},
		})
		self.assertEqual([l["id"] for l in changed["layers"]], ["headline", "sub", "cta"])
		self.assertEqual((changed["layers"][0]["size"], changed["layers"][0]["text"]), (120, "Old"))
		self.assertEqual(changed["layers"][1]["color"], "#FF0000")
		self.assertEqual(changed["background"], {"gradient": ["#000000", "#FFFFFF"]})
		self.assertEqual(graphics.apply_changes(changed, {"order": ["cta"]})["layers"][0]["id"], "cta")
		with self.assertRaisesRegex(graphics.SpecError, "No layer 'nope'. Layers: headline, sub, cta"):
			graphics.apply_changes(changed, {"layers": [{"id": "nope", "text": "x"}]})

	def test_fonts_fall_back_when_the_download_fails(self):
		fonts.clear_cache()
		frappe.cache.delete_keys(fonts.MISS_KEY)
		with patch.object(fonts, "_get", return_value=None), patch.object(fonts, "cached", return_value=None):
			path, exact = fonts.resolve("Zzz Playfair Serif", 700)
			self.assertFalse(exact)
			self.assertIn("Serif-Bold", path)
			path, exact = fonts.resolve("Unknown Grotesk", 400)
			self.assertIn("Sans", path)
			self.assertEqual(fonts.style_of("Roboto Mono"), "mono")
			image = graphics.render({"size": "square", "layers": [{"type": "text", "text": "Still renders", "font": "Unknown Grotesk"}]})[0]
			self.assertEqual(image.size, (1080, 1080))
		fonts.clear_cache()
		frappe.cache.delete_keys(fonts.MISS_KEY)

	def test_layout_recipes_all_render(self):
		self._logo()
		media_id = self._photo()
		text = (SKILL_DIR / "layouts.md").read_text()
		specs = re.findall(r"```json\n(.*?)\n```", text, re.DOTALL)
		self.assertGreaterEqual(len(specs), 12)
		for raw in specs:
			spec = json.loads(raw.replace('"PHOTO"', media_id))
			_image, _s, _r, warnings = graphics.render(spec)
			self.assertFalse([w for w in warnings if "contrast" in w], raw[:80])
			self.assertFalse([w for w in warnings if "too small" in w], raw[:80])


class TestPhotoOperations(GraphicsCase):

	def _run(self, operations, image=None):
		ctx = graphics.Context({"background": {}, "layers": []}, (1080, 1080))
		return graphics.apply_operations(image or _scene(), operations, ctx)[0]

	def test_every_operation_runs(self):
		self._logo()
		reference = self._photo(Image.new("RGB", (100, 100), (200, 150, 80)))
		cases = [
			({"op": "crop", "size": "portrait"}, (1080, 1350)),
			({"op": "crop", "ratio": "1:1", "focus": [0.2, 0.5]}, (600, 600)),
			({"op": "resize", "width": 400}, (400, 300)),
			({"op": "expand", "ratio": "9:16"}, (800, 1422)),
			({"op": "expand", "size": "square", "fill": "color", "color": "brand.light"}, (800, 800)),
			({"op": "rotate", "degrees": 90}, (600, 800)),
			({"op": "flip"}, (800, 600)),
			({"op": "adjust", "brightness": 0.2, "contrast": 0.2, "saturation": -0.2, "vibrance": 0.3, "warmth": 0.3, "tint": -0.2,
				"exposure": 0.5, "shadows": 0.3, "highlights": -0.3, "sharpness": 0.3, "clarity": 0.4, "fade": 0.2}, (800, 600)),
			({"op": "look", "name": "moody_cinematic"}, (800, 600)),
			({"op": "auto_enhance"}, (800, 600)),
			({"op": "white_balance"}, (800, 600)),
			({"op": "bw"}, (800, 600)),
			({"op": "denoise"}, (800, 600)),
			({"op": "sharpen"}, (800, 600)),
			({"op": "vignette"}, (800, 600)),
			({"op": "grain"}, (800, 600)),
			({"op": "upscale", "factor": 2}, (1600, 1200)),
			({"op": "restore"}, (800, 600)),
			({"op": "smooth_skin"}, (800, 600)),
			({"op": "match_colors", "reference": reference}, (800, 600)),
			({"op": "logo", "corner": "bottom-left"}, (800, 600)),
			({"op": "frame", "width": 0.05}, (860, 660)),
			({"op": "round_corners"}, (800, 600)),
		]
		for operation, size in cases:
			result = self._run([operation])
			self.assertEqual(result.size, size, operation)
		rotated = self._run([{"op": "rotate", "degrees": -3}])
		self.assertLess(rotated.size[0], 800)
		self.assertEqual(self._run([{"op": "bw"}]).convert("RGB").getpixel((400, 300))[0], self._run([{"op": "bw"}]).convert("RGB").getpixel((400, 300))[2])
		self.assertEqual(self._run([{"op": "round_corners"}]).getpixel((0, 0))[3], 0)

	def test_operations_work_without_opencv(self):
		with patch.object(photo, "has_cv2", return_value=False):
			for name in ("denoise", "restore", "smooth_skin"):
				self.assertEqual(self._run([{"op": name}]).size, (800, 600))

	def test_restore_removes_specks(self):
		image = Image.new("RGB", (400, 300), (120, 110, 100))
		draw = ImageDraw.Draw(image)
		for x in range(20, 380, 40):
			draw.point((x, 150), fill=(255, 255, 255))
		cleaned = self._run([{"op": "restore"}], image)
		self.assertLess(max(cleaned.getpixel((x, 150))[0] for x in range(20, 380, 40)), 220)

	def test_white_balance_and_match_colors_move_toward_neutral_and_reference(self):
		warm = Image.new("RGB", (200, 200), (200, 140, 90))
		balanced = self._run([{"op": "white_balance"}], warm).getpixel((100, 100))
		self.assertLess(max(balanced) - min(balanced), 200 - 90)
		reference = self._photo(Image.new("RGB", (100, 100), (40, 60, 200)))
		matched = self._run([{"op": "match_colors", "reference": reference, "strength": 1}], warm).getpixel((100, 100))
		self.assertGreater(matched[2], matched[0])

	def test_upscale_refuses_big_photos(self):
		with self.assertRaisesRegex(graphics.SpecError, "cannot be upscaled"):
			self._run([{"op": "upscale"}], Image.new("RGB", (4000, 3000)))

	def test_cutouts_need_rembg_and_use_its_mask(self):
		with patch.object(photo, "has_rembg", return_value=False):
			with self.assertRaisesRegex(graphics.SpecError, "not installed"):
				self._run([{"op": "remove_background"}])
			blurred = self._run([{"op": "blur_background"}])
			self.assertEqual(blurred.size, (800, 600))
		mask = Image.new("L", (800, 600), 0)
		ImageDraw.Draw(mask).ellipse((280, 150, 520, 450), fill=255)
		with patch.object(photo, "subject_mask", return_value=mask):
			cut = self._run([{"op": "remove_background"}])
			self.assertEqual((cut.mode, cut.size), ("RGBA", (241, 301)))
			product = self._run([{"op": "product_photo", "background": ["brand.light", "brand.accent"], "size": "portrait"}])
			self.assertEqual(product.size, (1080, 1350))
			self.assertLess(sum(abs(a - b) for a, b in zip(product.getpixel((540, 2)), (0xFF, 0xF8, 0xE7), strict=False)), 12)
			self.assertLess(sum(abs(a - b) for a, b in zip(product.getpixel((540, 1347)), (0xF4, 0xC4, 0x30), strict=False)), 12)
			self.assertEqual(self._run([{"op": "blur_background"}]).size, (800, 600))

	def test_bad_operations_explain_the_fix(self):
		for message, operations in {
			"op must be one of": [{"op": "magic"}],
			"Unknown adjustment glow": [{"op": "adjust", "glow": 1}],
			"Unknown look": [{"op": "look", "name": "neon"}],
			"corner must be": [{"op": "logo", "corner": "middle"}],
			"operations must be a list": [],
		}.items():
			with self.assertRaisesRegex(graphics.SpecError, message):
				self._run(operations)


class TestGraphicTools(GraphicsCase):

	def _media_id(self, content: str) -> str:
		return re.search(r"^Media (\d+)", content, re.M).group(1)

	def _draft_media(self, post) -> list[str]:
		return [str(m) for m in frappe.parse_json(frappe.get_doc("Social Post", post).versions[0].content)[0]["media"]]

	def test_make_and_edit_graphic_on_a_draft(self):
		session = self._session()
		post = self._post(session)
		spec = {"size": "square", "background": {"color": "brand.primary"}, "layers": [
			{"id": "headline", "type": "text", "text": "Fresh bread daily", "size": 90}]}
		made = self.call(session, "make_graphic", spec=spec, post_id=post)
		self.assertFalse(made["is_error"], made["content"])
		first = self._media_id(made["content"])
		self.assertRegex(made["content"], r"^Media \d+ · 1080x1080 · headline 90px 1l c\d")
		self.assertIn(f"Draft {post} media", made["content"])
		self.assertEqual(self._draft_media(post), [first])
		asset = frappe.get_doc("Social Media Asset", first)
		self.assertEqual(asset.media_name, "Graphic - Fresh bread daily.png")
		self.assertEqual(frappe.parse_json(asset.design_spec)["kind"], "graphic")
		from frappe_social_media.core.resources import MEDIA_FIELDS, media_resource

		resource = media_resource(frappe.db.get_value("Social Media Asset", first, MEDIA_FIELDS, as_dict=True))
		self.assertNotEqual(resource["thumb_url"], resource["url"])
		self.assertTrue(resource["thumb_url"].startswith("/files/"))

		edited = self.call(session, "edit_graphic", media_id=int(first), changes={"layers": [{"id": "headline", "size": 120}]}, post_id=post)
		second = self._media_id(edited["content"])
		self.assertNotEqual(first, second)
		self.assertIn("headline 120px", edited["content"])
		self.assertEqual(self._draft_media(post), [second])
		self.assertTrue(frappe.db.exists("Social Media Asset", first))
		self.assertIn('"size":120', self.call(session, "get_graphic", media_id=int(second))["content"])
		kept = self.call(session, "edit_graphic", media_id=int(second), changes={"layers": [{"id": "headline", "text": "Slide 2"}]}, post_id=post, replace_on_draft=False)
		self.assertEqual(self._draft_media(post), [second, self._media_id(kept["content"])])

		listed = self.call(session, "list_media", query="Graphic")["content"]
		self.assertIn(f"{first} image · Graphic - Fresh bread daily.png · graphic", listed)

	def test_bad_spec_is_a_fixable_error(self):
		session = self._session()
		refused = self.call(session, "make_graphic", spec={"layers": [{"type": "text", "text": "x", "colour": "red"}]})
		self.assertTrue(refused["is_error"])
		self.assertIn("unknown keys colour", refused["content"])

	def test_edit_graphic_refuses_plain_photos(self):
		session = self._session()
		photo_id = self._photo()
		refused = self.call(session, "edit_graphic", media_id=int(photo_id), changes={})
		self.assertIn("not a graphic", refused["content"])

	def test_edit_photo_keeps_the_original_and_chains_edits(self):
		session = self._session()
		post = self._post(session)
		original = self._photo()
		self.call(session, "attach_media_to_draft", post_id=post, media_ids=[int(original)])
		before = hashlib.sha1(self._bytes(original)).hexdigest()
		result = self.call(session, "edit_photo", media_id=int(original), operations=[{"op": "auto_enhance"}, {"op": "crop", "size": "square"}], post_id=post)
		self.assertFalse(result["is_error"], result["content"])
		edited = self._media_id(result["content"])
		self.assertIn("1080x1080 (was 800x600)", result["content"])
		self.assertEqual(hashlib.sha1(self._bytes(original)).hexdigest(), before)
		self.assertEqual(self._draft_media(post), [edited])
		asset = frappe.get_doc("Social Media Asset", edited)
		self.assertEqual((str(asset.source_media), asset.media_name), (original, "scene (edited).jpg"))

		again = self._media_id(self.call(session, "edit_photo", media_id=int(edited), operations=[{"op": "bw"}])["content"])
		design = graphics.stored(again)
		self.assertEqual((str(design["source"]), [o["op"] for o in design["operations"]]), (original, ["auto_enhance", "crop", "bw"]))
		reset = self._media_id(self.call(session, "edit_photo", media_id=int(again), operations=[{"op": "vignette"}], from_original=True)["content"])
		self.assertEqual([o["op"] for o in graphics.stored(reset)["operations"]], ["vignette"])
		info = self.call(session, "get_graphic", media_id=int(again))["content"]
		self.assertIn(f"Edited from {original}", info)
		self.assertIn("colors: dominant #", info)

	def test_edit_photos_gives_one_look(self):
		session = self._session()
		post = self._post(session)
		photos = [self._photo(), self._photo(_scene((600, 600)))]
		self.call(session, "attach_media_to_draft", post_id=post, media_ids=[int(p) for p in photos])
		result = self.call(session, "edit_photos", media_ids=[*map(int, photos), 999999], operations=[{"op": "look", "name": "warm_golden"}], post_id=post)["content"]
		edited = re.findall(r"^Media (\d+)", result, re.M)
		self.assertEqual(len(edited), 2)
		self.assertIn("Not edited: 999999", result)
		self.assertEqual(self._draft_media(post), edited)

	def test_set_brand_colors_saves_roles_for_graphics(self):
		session = self._session()
		result = self.call(session, "set_brand_colors", colors=[
			{"hex": "0f9d9a", "role": "primary", "name": "Teal"}, {"hex": "#000000", "role": "dark"}])
		self.assertIn("primary #0F9D9A", result["content"])
		palette = graphics.brand_palette()
		self.assertEqual((palette["primary"], palette["dark"]), ("#0F9D9A", "#000000"))
		self.assertTrue(self.call(session, "set_brand_colors", colors=[{"hex": "teal", "role": "primary"}])["is_error"])

	def test_remember_takes_design_rules(self):
		session = self._session()
		self.assertEqual(self.call(session, "remember", rule="Logo always bottom right.", category="Design")["content"], "Saved.")
		self.assertIn("Design:\n- Logo always bottom right.", brand_kit.digest(["memory"]))


class TestSkill(GraphicsCase):

	def test_skill_files_pass_flow_validation(self):
		from flow_harness.session.skills import load_skill

		skill = load_skill(str(SKILL_DIR / "SKILL.md"))
		self.assertEqual(skill.name, "social-graphics")
		self.assertLessEqual(len(skill.description), 1024)
		body = (SKILL_DIR / "SKILL.md").read_text()
		for name in re.findall(r"`([\w-]+\.md)`", body):
			self.assertTrue((SKILL_DIR / name).is_file(), name)

	def test_skill_is_bound_to_the_post_writer(self):
		from frappe.flow.doctype.flow_skill.flow_skill import skill_file, sync_skills
		from frappe.flow.lib.agent import sync_agents

		self.assertIn("frappe_social_media/social-graphics", sync_skills())
		sync_agents()
		doc = frappe.get_doc("Flow Agent", agent.AGENT)
		self.assertEqual([row.skill for row in doc.skills], ["frappe_social_media/social-graphics"])
		self.assertIn("make_graphic", skill_file("frappe_social_media/social-graphics", "spec.md") + frappe.db.get_value("Flow Skill", "frappe_social_media/social-graphics", "instructions"))
		self.assertIn("load_skill frappe_social_media/social-graphics", doc.instructions)
