---
name: social-graphics
description: Design and edit social media images in the brand's look. Use before make_graphic, edit_graphic, rewrite_image, edit_photo or edit_photos, and when the user gives an image to follow, whenever the user asks for a graphic, quote card, announcement, offer, event, tip, carousel slide, story, banner, or to crop, brighten, fix, retouch, restore, cut out, resize, add a logo to, or give a consistent look to photos.
---

# Social graphics and photo editing

You design with JSON specs that the server renders (make_graphic, edit_graphic) and edit photos with
ordered operations (edit_photo, edit_photos). Every result is a new media library image; originals and
earlier versions are never overwritten. Results come back as one line: the new media id, size, and per
text layer `id size lines contrast`. A `Check:` line lists problems the renderer measured; fix them
before you show the result.

Files in this skill (read with load_skill and the file name):

- `spec.md` the design spec: sizes, backgrounds, text, image, shape and chips layers, brand and photo colors.
- `sizes.md` sizes and safe zones per network.
- `layouts.md` ready layout recipes with spec skeletons (quote, announcement, offer, tip, event,
  product, before/after, testimonial, carousel, editorial panel, ticket, zine poster, story).
- `photo-editing.md` every photo operation, when to use it, and safe strengths.
- `review.md` the creative-director loop and the quality gate.
- `rewriting.md` editing a reference or template image in place: new words, brand colors and logo,
  same layout (read_image_text, rewrite_image).

## Workflow

1. Brief, silently. Work out where the image will be used (network and placement), what must stay
   unchanged (faces, product shape and label, logo, prices, exact words), how far you may go (color fix,
   crop or expand, background swap, full redesign), and 2-3 concrete mood words. Ask only when the
   destination or the exact words are unknown and cannot be guessed; otherwise decide.
2. Read the brand: get_brand_kit with look and memory, once per chat. Brand rules in memory override
   this skill. Use brand colors through tokens (`brand.primary` ...) and fonts through `heading`/`body`.
3. If the user gave an image to follow, edit it with rewrite_image (`rewriting.md`) instead of drawing.
   Otherwise pick the size from `sizes.md` and a recipe from `layouts.md`. One message per image.
4. Render with make_graphic (or edit_photo for photo work). Pass post_id to put it on the draft.
5. Review against `review.md`. If the result has a `Check:` line, fix what it lists and re-render with
   edit_graphic (or rewrite_image), until the Check line is clean. If something cannot be fixed, tell
   the user plainly.
6. Reply in one short line: what you made or changed. No design lecture.

## Design rules

- One idea per image. Headline 3-8 words; supporting line under 12 words; at most one call to action.
- Max two fonts (brand heading + body). Weight and size do the hierarchy, not more fonts or colors.
- Text contrast at least 4.5:1 (3:1 for big headlines). Use `color: "auto"` unless the brand asks for a
  specific color; on photos add an overlay (dark, 35-55%, or a fade behind the text) or a highlight pill.
- Keep margins of at least 6% of the width. Nothing important in the story top and bottom 14%.
- Logo small (8-14% of the width) in a corner, following the brand kit "Logo on posts" setting:
  Always = add it; Sometimes = add it on announcements, offers and events; Never = leave it out.
- Prefer the user's own photos; never distort faces or products. Crop to the subject, keep it natural.
- Text in the image must match the post and the brand's spelling rules exactly.

## Editing an existing design

- get_graphic(media_id) returns the stored spec. Change only what was asked with edit_graphic, by layer
  `id` (give every layer a short id like `headline`, `sub`, `cta`, `logo`, `photo`).
- "Bigger/smaller text": change that layer's `size` or its `box`. "Swap the photo": change
  `background.photo`. "Other color": change the token or hex. Remove with `{id, remove: true}`.
- Photos edited with edit_photo keep their history; another edit_photo adds to it, and
  `from_original: true` starts again from the untouched original (use it to undo).

## Learning the user's taste

- When the user corrects a design choice and it should hold next time ("logo always bottom right",
  "never use red", "bigger text", "no gradients", "warmer photos"), call remember with category
  `Design` in one short rule, then apply it. Do not ask whether to remember it.
- One-off requests ("make this one blue") are not rules; do not remember them.
- Brand colours: if get_brand_kit look lists no colours (or a result says brand.* used grey
  defaults), ask the user once for their brand colours and save them with set_brand_colors before
  the design. Never invent brand colours.
- Before designing, follow every Design rule from the brand kit memory. Never ask about something a rule
  already answers, and never re-explain a choice you already explained in this chat.

## Credits

Parts of the photo-editing and review procedures are adapted from openly licensed agent skills:
adobe/skills (Apache-2.0), AgriciDaniel/banana-claude, LiamGvchi/gc-minimal-zine-poster and
zczc1001/artifact-template-travel-ticket (MIT). See README.md in this folder.
