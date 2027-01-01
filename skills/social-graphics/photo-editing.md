# Photo editing

edit_photo(media_id, operations) runs operations in order and saves a new image. Another edit_photo
on the result adds to its history (re-rendered from the original, so quality does not degrade);
`from_original: true` starts again from the original. edit_photos applies the same operations to
several photos. Strengths are 0-1 unless noted; start gentle, the user can ask for more.

## Hard limits

- Never change who a person is: no face or body reshaping, only light, color, crop and subtle skin
  smoothing. Keep product shape, label, color and logo exactly as they are.
- Keep it natural. If an edit makes the photo look fake (halos, plastic skin, neon colors), go back
  with `from_original` and use less.
- Do not crop away part of the subject, text on a product, or a person's head.

## Operations

| op | Parameters | Use when |
| --- | --- | --- |
| `auto_enhance` | `strength` | First step for most phone photos: auto levels, white balance, gentle vibrance. |
| `look` | `name`, `strength` | A consistent mood: `auto`, `warm_golden`, `bright_airy`, `moody_cinematic`, `cool_fresh`, `vibrant_punchy`, `muted_film`, `bw`, `sepia`. |
| `adjust` | `brightness`, `contrast`, `saturation`, `vibrance`, `warmth`, `tint`, `shadows`, `highlights`, `clarity`, `sharpness`, `fade` (-1..1), `exposure` (EV -2..2) | Precise fixes: "too dark" exposure 0.3-0.6 or shadows 0.3; "washed out" contrast 0.2 + vibrance 0.2; "blown sky" highlights -0.4; "too yellow" warmth -0.3. |
| `white_balance` | `strength` | Color cast from indoor light. |
| `crop` | `size` (preset) or `ratio` ("4:5"), `focus` [x, y], `zoom` | Fit a network. Put `focus` on the subject (faces usually y 0.3-0.4). |
| `expand` | `size` or `ratio`, `fill` blur or color, `color` | Fit a ratio without cropping anything: adds blurred or brand-colored sides. Say it is a padded version, not a wider photo. |
| `resize` | `width` and/or `height` | Smaller files; keeps the ratio. |
| `upscale` | `factor` (up to 2) | Photos under about 1000 px wide. It cannot invent detail; tell the user if it stays soft. |
| `rotate` | `degrees` | 90/180/270 turns, or small values like -2.5 to straighten a horizon (crops the corners). |
| `flip` | `direction` horizontal or vertical | Mirror. Never on photos with text or logos. |
| `denoise` | `strength` | Grainy night or indoor shots. |
| `sharpen` | `amount`, `radius` | Slightly soft photos; after resizing. Keep amount at or under 0.6. |
| `clarity` (in adjust) | -1..1 | Texture in food, products, architecture. Not on faces. |
| `vignette` | `strength` | Pull the eye to the centre; 0.2-0.35. |
| `grain` | `amount` | Film feel, or to hide banding after heavy edits. |
| `blur_background` | `strength`, `focus`, `size` | Busy background behind a person or product. Uses the detected subject when available, else an area around `focus`. |
| `smooth_skin` | `strength` (max 0.6) | Portraits only, when asked or for close-ups. 0.2-0.35 keeps skin texture. |
| `restore` | `strength` | Old, scanned or damaged photos: removes dust and small scratches, reduces noise, fixes faded contrast and color cast. |
| `remove_background` | | A transparent cutout of the subject (PNG). For logos-free product shots and graphics. |
| `product_photo` | `background` (color or list of colors for a gradient), `size`, `padding`, `shadow` | Product on a clean brand color with a soft shadow, at a social size. |
| `match_colors` | `reference` (media id), `strength` | Make a photo match the color and light of a reference photo. |
| `logo` | `media` (default `logo:auto`: the reversed logo on dark corners), `corner`, `size` (0.04-0.5 of width), `padding`, `opacity` | Watermark or sign-off. Follow the brand kit logo setting and any Design rule about the corner. |
| `frame` | `color`, `width` | A clean border (white or brand.light) for a print or gallery feel. |
| `round_corners` | `radius` | Soft corners; makes a PNG. |

## Recipes

- Everyday phone photo: `[{op: auto_enhance}, {op: crop, size: portrait, focus: [0.5, 0.45]}]`.
- Food: `auto_enhance`, `adjust {warmth: 0.15, vibrance: 0.2, clarity: 0.2}`, crop square.
- Product for a shop post: `product_photo {background: brand.light, size: square}`; or
  `remove_background` then make_graphic with the product spotlight layout.
- Portrait: `auto_enhance 0.6`, `smooth_skin 0.25`, `vignette 0.2`, crop portrait with focus on the face.
- Old photo: `restore`, then `upscale` if small, then `look sepia` only if the user wants it.
- Dark venue shot: `adjust {exposure: 0.4, shadows: 0.3}`, `denoise 0.4`.

## Several photos, one look (batch)

1. Pick the look once (a `look` name plus at most a few `adjust` values) and apply exactly the same
   operations to every photo with edit_photos. Cohesion over perfection.
2. For a mixed set, first `auto_enhance` each, then the same `look`. To match one hero photo, use
   `match_colors` with that photo as `reference`.
3. Crop all to the same size. Report only failures and the final line, not each step.
4. Suggest the look first on one photo when the set is large (more than 5), then run the rest.

## Before and after

After an edit the user wants to compare, make a before/after graphic (layouts.md) with the original
and the edited media ids. The original id is in get_graphic.
