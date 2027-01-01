# Layout recipes

Each recipe is a starting spec. Replace `"PHOTO"` with a media id, the words with the post's words,
and keep the layer ids so later edits are easy. Drop the logo layer when the brand kit says Never.
Sizes can change; boxes are fractions, so recipes scale.

## Quote card

Quote, short attribution, lots of space. Serif or heading font, one accent mark.

```json
{"size": "square", "background": {"color": "brand.light", "texture": "paper"}, "layers": [
  {"id": "mark", "type": "text", "text": "“", "font": "heading", "weight": "black", "size": 200, "color": "brand.primary", "box": [0.07, 0.04, 0.3, 0.26]},
  {"id": "quote", "type": "text", "text": "Good bread takes time. So does good service.", "font": "heading", "weight": "semibold", "box": [0.1, 0.26, 0.8, 0.44], "valign": "middle"},
  {"id": "author", "type": "text", "text": "Amina, head baker", "font": "body", "box": [0.1, 0.74, 0.6, 0.06], "color": "brand.secondary"},
  {"id": "logo", "type": "image", "media": "logo", "box": [0.78, 0.86, 0.14, 0.08], "align": "bottom-right"}
]}
```

## Announcement (photo with headline)

```json
{"size": "portrait", "background": {"photo": "PHOTO", "overlay": {"color": "brand.dark", "opacity": 0.65, "fade": "bottom"}}, "layers": [
  {"id": "kicker", "type": "text", "text": "NEW", "font": "body", "weight": "bold", "size": 34, "letter_spacing": 0.15, "box": [0.07, 0.58, 0.3, 0.07], "highlight": {"color": "brand.accent", "padding": 0.015}},
  {"id": "headline", "type": "text", "text": "Sourdough is back on Saturdays", "box": [0.07, 0.67, 0.86, 0.2], "valign": "bottom"},
  {"id": "logo", "type": "image", "media": "logo:auto", "box": [0.8, 0.9, 0.13, 0.06], "align": "bottom-right"}
]}
```

## Offer or price

Big number, short condition, one call to action. Accent color only on the number or the button.

```json
{"size": "square", "background": {"gradient": ["brand.primary", "brand.dark"], "angle": 160}, "layers": [
  {"id": "label", "type": "text", "text": "THIS WEEK ONLY", "font": "body", "weight": "bold", "size": 34, "letter_spacing": 0.12, "box": [0.1, 0.12, 0.8, 0.06], "align": "center"},
  {"id": "price", "type": "text", "text": "20% off", "weight": "black", "box": [0.08, 0.22, 0.84, 0.3], "align": "center", "valign": "middle", "max_lines": 1},
  {"id": "detail", "type": "text", "text": "All cakes, until Sunday", "font": "body", "box": [0.1, 0.55, 0.8, 0.08], "align": "center"},
  {"id": "button", "type": "shape", "shape": "rounded", "radius": 0.5, "fill": "brand.accent", "box": [0.3, 0.7, 0.4, 0.1]},
  {"id": "cta", "type": "text", "text": "Order now", "font": "body", "weight": "bold", "box": [0.3, 0.7, 0.4, 0.1], "align": "center", "valign": "middle", "max_lines": 1},
  {"id": "logo", "type": "image", "media": "logo:auto", "box": [0.43, 0.86, 0.14, 0.08]}
]}
```

## Tip or how-to

Number + short tip. For a series, keep everything but the number and words fixed.

```json
{"size": "portrait", "background": {"color": "brand.light"}, "layers": [
  {"id": "band", "type": "shape", "shape": "rect", "fill": "brand.primary", "box": [0, 0, 1, 0.32]},
  {"id": "number", "type": "text", "text": "Tip 3", "font": "body", "weight": "bold", "size": 44, "box": [0.08, 0.08, 0.5, 0.06]},
  {"id": "headline", "type": "text", "text": "Store bread in paper, not plastic", "box": [0.08, 0.15, 0.84, 0.15], "valign": "bottom"},
  {"id": "body", "type": "text", "text": "Paper lets the crust breathe, so it stays crisp for two days.", "font": "body", "box": [0.08, 0.4, 0.84, 0.3]},
  {"id": "logo", "type": "image", "media": "logo", "box": [0.08, 0.88, 0.16, 0.07], "align": "bottom-left"}
]}
```

## Event

What, when, where, in that order of size.

```json
{"size": "portrait", "background": {"photo": "PHOTO", "overlay": {"color": "brand.dark", "opacity": 0.55}}, "layers": [
  {"id": "date", "type": "text", "text": "SAT 14 FEB · 10AM", "font": "body", "weight": "bold", "size": 40, "letter_spacing": 0.08, "box": [0.08, 0.1, 0.84, 0.06]},
  {"id": "headline", "type": "text", "text": "Baking class for kids", "weight": "black", "box": [0.08, 0.18, 0.84, 0.3]},
  {"id": "place", "type": "text", "text": "Kampala Road shop", "font": "body", "box": [0.08, 0.8, 0.6, 0.06]},
  {"id": "logo", "type": "image", "media": "logo:auto", "box": [0.78, 0.86, 0.14, 0.08], "align": "bottom-right"}
]}
```

## Product spotlight

Use a cutout from edit_photo `product_photo` or `remove_background`, on a brand color.

```json
{"size": "square", "background": {"gradient": ["brand.light", "photo.soft"], "angle": 180}, "layers": [
  {"id": "product", "type": "image", "media": "PHOTO", "box": [0.15, 0.12, 0.7, 0.58], "shadow": {"blur": 0.02, "offset": [0, 0.015], "opacity": 0.3}},
  {"id": "name", "type": "text", "text": "Honey oat loaf", "box": [0.1, 0.74, 0.8, 0.09], "align": "center", "max_lines": 1},
  {"id": "price", "type": "text", "text": "UGX 12,000", "font": "body", "weight": "bold", "color": "brand.primary", "box": [0.3, 0.85, 0.4, 0.06], "align": "center"}
]}
```

## Before and after

Two photos side by side, same crop. Label both. Use the original and the edit_photo result.

```json
{"size": "landscape", "background": {"color": "brand.light"}, "layers": [
  {"id": "before", "type": "image", "media": "PHOTO", "fit": "cover", "box": [0.03, 0.06, 0.455, 0.88], "radius": 0.03},
  {"id": "after", "type": "image", "media": "PHOTO", "fit": "cover", "box": [0.515, 0.06, 0.455, 0.88], "radius": 0.03},
  {"id": "before_label", "type": "text", "text": "Before", "font": "body", "weight": "bold", "size": 30, "box": [0.05, 0.09, 0.2, 0.12], "highlight": {"color": "#000000AA", "padding": 0.01}, "color": "#FFFFFF"},
  {"id": "after_label", "type": "text", "text": "After", "font": "body", "weight": "bold", "size": 30, "box": [0.535, 0.09, 0.2, 0.12], "highlight": {"color": "brand.accent", "padding": 0.01}}
]}
```

## Testimonial

```json
{"size": "square", "background": {"color": "brand.primary"}, "layers": [
  {"id": "stars", "type": "text", "text": "★★★★★", "font": "body", "size": 56, "color": "brand.light", "box": [0.1, 0.12, 0.8, 0.08], "align": "center"},
  {"id": "quote", "type": "text", "text": "The best croissant in town, and the friendliest team.", "weight": "semibold", "box": [0.1, 0.24, 0.8, 0.42], "align": "center", "valign": "middle"},
  {"id": "author", "type": "text", "text": "Sarah K., Google review", "font": "body", "box": [0.1, 0.72, 0.8, 0.06], "align": "center"},
  {"id": "logo", "type": "image", "media": "logo:auto", "box": [0.43, 0.84, 0.14, 0.09]}
]}
```

## Carousel slide

Make slide 1 with make_graphic, then each next slide with edit_graphic on slide 1 changing only the
words and the page number (`replace_on_draft: false` so all slides stay on the draft). Slide 1 is the
hook, the last slide the call to action.

```json
{"size": "portrait", "background": {"color": "brand.light"}, "layers": [
  {"id": "page", "type": "text", "text": "1/5", "font": "body", "size": 32, "color": "brand.secondary", "box": [0.8, 0.05, 0.14, 0.05], "align": "right"},
  {"id": "headline", "type": "text", "text": "5 signs your bread is truly fresh", "weight": "black", "box": [0.08, 0.3, 0.84, 0.36], "valign": "middle"},
  {"id": "swipe", "type": "text", "text": "Swipe →", "font": "body", "weight": "bold", "size": 36, "color": "brand.primary", "box": [0.08, 0.88, 0.4, 0.05]}
]}
```

## Editorial panel

The photo stays untouched on one side; a brand-colored panel carries the words. Calm and premium;
good for a photo that must not be covered (people, food, rooms). Panel left or right; for a story, put
the panel at the bottom third instead.

```json
{"size": "landscape", "background": {"color": "brand.primary"}, "layers": [
  {"id": "photo", "type": "image", "media": "PHOTO", "fit": "cover", "box": [0.42, 0, 0.58, 1]},
  {"id": "kicker", "type": "text", "text": "OUR STORY", "font": "body", "weight": "bold", "size": 28, "letter_spacing": 0.14, "box": [0.05, 0.16, 0.33, 0.06]},
  {"id": "headline", "type": "text", "text": "Three generations of baking", "font": "heading", "box": [0.05, 0.26, 0.33, 0.4], "valign": "middle"},
  {"id": "rule", "type": "shape", "shape": "line", "fill": "brand.accent", "box": [0.05, 0.72, 0.08, 0]},
  {"id": "sub", "type": "text", "text": "Since 1987", "font": "body", "size": 30, "box": [0.05, 0.76, 0.33, 0.06]}
]}
```

## Ticket

A photo framed as a paper ticket on a quiet backdrop taken from the photo itself (`photo.muted`):
place label, serial number, barcode bars, perforated edge, soft paper shadow. Good for trips, events,
venues and launches. Keep the backdrop muted and the ticket ivory so it stands apart.

```json
{"size": "portrait", "background": {"color": "photo.muted", "texture": "grain"}, "layers": [
  {"id": "ticket", "type": "shape", "shape": "rounded", "radius": 0.04, "fill": "#F6F1E7", "box": [0.1, 0.08, 0.8, 0.84], "shadow": {"blur": 0.02, "offset": [0, 0.012], "opacity": 0.35}},
  {"id": "photo", "type": "image", "media": "PHOTO", "fit": "cover", "box": [0.15, 0.12, 0.7, 0.46], "radius": 0.02},
  {"id": "place", "type": "text", "text": "JINJA", "font": "heading", "weight": "black", "color": "#1C1C1C", "box": [0.15, 0.61, 0.7, 0.1], "max_lines": 1},
  {"id": "detail", "type": "text", "text": "Source of the Nile · Day trip", "font": "body", "color": "#4A4A4A", "size": 30, "box": [0.15, 0.71, 0.7, 0.05]},
  {"id": "perforation", "type": "shape", "shape": "dashed", "fill": "#B8B0A0", "box": [0.12, 0.78, 0.76, 0]},
  {"id": "serial", "type": "text", "text": "No. 004817", "font": "IBM Plex Mono", "size": 26, "color": "#4A4A4A", "box": [0.15, 0.81, 0.35, 0.05]},
  {"id": "barcode", "type": "shape", "shape": "barcode", "fill": "#1C1C1C", "seed": "JINJA", "box": [0.55, 0.81, 0.3, 0.07]}
]}
```

## Zine poster

Minimal editorial poster: warm paper, 70-90% empty space, one small visual event (a photo fragment or
a block of color), one saturated accent color, small serif or mono type set like a note, not a
headline. Avoid logos, buttons and big headlines here. Good for mood posts, quotes, launches with
attitude. Default ratio 3:5; use `portrait` for Instagram.

```json
{"size": "3:5", "background": {"color": "#F2EDE3", "texture": "paper"}, "layers": [
  {"id": "photo", "type": "image", "media": "PHOTO", "fit": "cover", "look": "bw", "box": [0.36, 0.3, 0.28, 0.2], "opacity": 0.9},
  {"id": "accent", "type": "shape", "shape": "rect", "fill": "brand.accent", "box": [0.6, 0.46, 0.07, 0.07]},
  {"id": "note", "type": "text", "text": "slow mornings, warm bread", "font": "IBM Plex Mono", "size": 26, "color": "#2B2B2B", "box": [0.36, 0.56, 0.4, 0.05]},
  {"id": "date", "type": "text", "text": "no. 07 — kampala", "font": "IBM Plex Mono", "size": 24, "color": "#4F4F4F", "box": [0.08, 0.9, 0.5, 0.04]}
]}
```

Variation for a series: move the event (center-high, lower-left third, right-middle), change the
paper tone (ivory, light grey, kraft), swap the event form (photo fragment, color block, two fragments
nearly touching); keep one accent color for the whole series.

## List of options (chips)

Headline top, the items as a big chips block in the middle, the one item that matters most
highlighted, call to action or address under it, logo small in a corner. Works for services,
packages, domain endings, menu items, sizes, opening days.

```json
{"size": "portrait", "background": {"color": "brand.light"}, "layers": [
  {"id": "headline", "type": "text", "text": "Every name your business needs", "font": "heading", "box": [0.08, 0.08, 0.84, 0.2], "align": "center", "valign": "middle"},
  {"id": "items", "type": "chips", "items": ["ITEM ONE", "ITEM TWO", "ITEM THREE", "ITEM FOUR", "ITEM FIVE", "ITEM SIX"], "highlight": [0], "stagger": true, "box": [0.04, 0.32, 0.92, 0.42]},
  {"id": "cta", "type": "text", "text": "SHORT CALL TO ACTION", "font": "body", "weight": "semibold", "box": [0.1, 0.78, 0.8, 0.06], "align": "center"},
  {"id": "logo", "type": "image", "media": "logo:auto", "box": [0.42, 0.88, 0.16, 0.07]}
]}
```

## From an inspiration image (reproduce 1:1)

When the user gives an image as inspiration or reference, reproduce its layout element by element.
Users judge the result side by side with their image, so "in the spirit of" is a failure.

1. Inventory: list every element top to bottom with its box as fractions of the image (x, y, w, h),
   its colour role (background, dark, light, accent), its weight and its size relative to the
   width. Include small things: arrows, underlines, blanks like "____", icons, shadows, edges that
   run off the canvas, the logo position.
2. Map each element to a layer with the same box:
   - headline with one bold phrase → one text layer using `**bold**` spans and a regular weight
   - rows of pills, tags or buttons → one chips layer with `rows` (one list per row, in order) and
     `offsets` per row; negative or large offsets let rows run off the edges like the reference
   - one big emphasised pill → a chips row with that item highlighted, or a rounded shape + text
   - hand-drawn or curved arrow → shape `arrow` with from, to, curve
   - cards or panels → rounded shapes with text on top; soft shadows → `shadow`
3. Keep the same size ratio as the reference (story, portrait, square).
4. Swap only the brand and the words: brand colours by role (the reference's dark becomes
   brand.dark, its accent brand.primary or brand.accent), the brand fonts and logo, and the user's
   text, links and items. Every item the user listed must appear. Never copy the other brand's
   name, logo, colours or wording, and never attach the reference.
5. Check against the inventory: same element count, same order, boxes within about 3% of the
   reference, same emphasis. If an element cannot be drawn, say which one in one line.

## Story

Big type in the centre band; nothing important in the top and bottom 14%.

```json
{"size": "story", "background": {"photo": "PHOTO", "overlay": {"color": "brand.dark", "opacity": 0.4}}, "layers": [
  {"id": "headline", "type": "text", "text": "Open late this Friday", "weight": "black", "box": [0.08, 0.36, 0.84, 0.24], "align": "center", "valign": "middle"},
  {"id": "sub", "type": "text", "text": "Until 10pm", "font": "body", "box": [0.15, 0.62, 0.7, 0.06], "align": "center", "highlight": {"color": "brand.accent", "padding": 0.015}},
  {"id": "logo", "type": "image", "media": "logo:auto", "box": [0.42, 0.75, 0.16, 0.07]}
]}
```
