# Copyright (c) 2026, Abraham Kalungi
# License: AGPL-3.0. See license.txt

import io

import frappe
import numpy as np
from PIL import Image, ImageColor, ImageDraw

from frappe_social_media.core import fonts, rewrite
from frappe_social_media.core.controllers import media as media_controller
from frappe_social_media.core.test_graphics import GraphicsCase


def _template() -> Image.Image:
	image = Image.new("RGB", (1080, 1350), "#0E2A47")
	draw = ImageDraw.Draw(image)
	draw.rounded_rectangle((80, 80, 300, 300), radius=20, fill="#FFC93C")
	draw.text((120, 110), "MAR", font=fonts.font("Inter", 48, "bold"), fill="#0E2A47")
	draw.text((100, 170), "14", font=fonts.font("Inter", 110, "black"), fill="#0E2A47")
	draw.text((80, 420), "TECH MEETUP", font=fonts.font("Inter", 44, "bold"), fill="#FFC93C")
	draw.text((80, 490), "Building apps", font=fonts.font("Inter", 100, "black"), fill="#FFFFFF")
	draw.text((80, 860), "with Jane Doe, CTO at Cloudly", font=fonts.font("Inter", 44, "regular"), fill="#FFFFFF")
	draw.text((80, 1200), "6:00 PM", font=fonts.font("Inter", 40, "regular"), fill="#FFFFFF")
	draw.text((760, 1200), "Free entry", font=fonts.font("Inter", 40, "regular"), fill="#FFFFFF")
	return image


def _texts(image) -> str:
	return " ".join(line["text"] for line in rewrite.read(image)).lower()


class TestRewrite(GraphicsCase):
	def setUp(self):
		super().setUp()
		buffer = io.BytesIO()
		_template().save(buffer, "PNG")
		self.media = int(media_controller.save_media(buffer.getvalue(), "template.png").name)

	def test_reads_lines_in_reading_order_with_style(self):
		lines = rewrite.lines_of(self.media)
		texts = [line["text"] for line in lines]
		self.assertEqual(texts[0], "MAR")
		self.assertIn("Building apps", texts)
		self.assertLess(texts.index("TECH MEETUP"), texts.index("Building apps"))
		meetup = next(line for line in lines if line["text"] == "TECH MEETUP")
		self.assertLess(sum(abs(a - b) for a, b in zip(ImageColor.getrgb(meetup["color"]), (255, 201, 60), strict=True)), 60)
		self.assertEqual(meetup["background"], "#0E2A47")
		headline = next(line for line in lines if line["text"] == "Building apps")
		self.assertIn(headline["weight"], ("bold", "semibold"))
		entry = next(line for line in lines if line["text"] == "Free entry")
		self.assertEqual(entry["align"], "right")
		described = rewrite.describe(self.media)
		self.assertIn("main colors: #0E2A47", described)
		self.assertIn("'Building apps' at [", described)

	def test_replaces_text_in_place_recolors_and_keeps_layout(self):
		doc, size, report, warnings = rewrite.rewrite(
			self.media,
			[
				{"find": "MAR", "text": "FEB"},
				{"find": "14", "text": "20"},
				{"find": "TECH MEETUP", "text": "FREE WEBINAR"},
				{"find": "Building apps", "text": "Get online"},
				{"find": "Jane Doe", "text": "with Abraham Kalungi"},
				{"find": "6:00 PM", "text": "10:00 AM"},
				{"find": "Free entry", "text": "On Zoom"},
			],
			recolor=[{"from": "#FFC93C", "to": "#0F9D9A"}, {"from": "#0E2A47", "to": "#000000"}],
		)
		self.assertEqual(size, (1080, 1350))
		self.assertFalse(warnings)
		self.assertFalse([line for line in report if "shorten" in line], report)
		result = Image.open(frappe.get_site_path("public", doc.path.lstrip("/"))).convert("RGB")
		texts = _texts(result)
		for new in ("feb", "20", "free webinar", "get online", "abraham kalungi", "10:00 am", "on zoom"):
			self.assertIn(new, texts)
		for old in ("mar", "meetup", "building", "jane", "6:00", "free entry"):
			self.assertNotIn(old, texts)
		self.assertEqual(result.getpixel((10, 10)), (0, 0, 0))
		self.assertEqual(result.getpixel((290, 100)), (15, 157, 154))
		pixels = np.array(result)
		self.assertLess(int(((np.abs(pixels.astype(int) - (255, 201, 60)).sum(axis=2)) < 60).sum()), 20)
		stored = frappe.parse_json(frappe.db.get_value("Social Media Asset", doc.name, "design_spec"))
		self.assertEqual(stored["kind"], "rewrite")
		self.assertEqual(stored["source"], self.media)

	def test_edits_build_on_the_original_and_list_untouched_lines(self):
		first, _size, _report, warnings = rewrite.rewrite(self.media, [{"find": "Building apps", "text": "Get online"}])
		self.assertIn("lines left as in the original", warnings[0])
		self.assertIn("TECH MEETUP", warnings[0])
		second, _size, _report, _warnings = rewrite.rewrite(first.name, [{"find": "TECH MEETUP", "text": ""}])
		result = Image.open(frappe.get_site_path("public", second.path.lstrip("/"))).convert("RGB")
		texts = _texts(result)
		self.assertIn("get online", texts)
		self.assertNotIn("meetup", texts)
		self.assertEqual(frappe.parse_json(frappe.db.get_value("Social Media Asset", second.name, "design_spec"))["source"], self.media)

	def test_logo_replaces_the_old_name(self):
		frappe.db.set_single_value("Social Brand Kit", "logo_primary", self._logo())
		from frappe_social_media.ai import brand_kit

		brand_kit.clear_cache()
		doc, _size, report, _warnings = rewrite.rewrite(self.media, logo={"find": "TECH MEETUP"})
		self.assertTrue(any(line.startswith("logo ") for line in report))
		result = Image.open(frappe.get_site_path("public", doc.path.lstrip("/"))).convert("RGB")
		self.assertNotIn("meetup", _texts(result))

	def test_bad_requests_explain_the_fix(self):
		with self.assertRaises(rewrite.RewriteError) as caught:
			rewrite.rewrite(self.media, [{"line": 99, "text": "x"}])
		self.assertIn("no line 99", str(caught.exception))
		with self.assertRaises(rewrite.RewriteError) as caught:
			rewrite.rewrite(self.media, [{"find": "Totally different words", "text": "x"}])
		self.assertIn("read_image_text", str(caught.exception))
		with self.assertRaises(rewrite.RewriteError):
			rewrite.rewrite(self.media)

	def test_tools_are_on_the_post_writer(self):
		session = self._session()
		text = self.call(session, "read_image_text", media_id=self.media)["content"]
		self.assertIn("Building apps", text)
		result = self.call(session, "rewrite_image", media_id=self.media, lines=[{"find": "Building apps", "text": "Get online"}])["content"]
		self.assertIn("Media ", result)
		self.assertIn("Check: lines left as in the original", result)
