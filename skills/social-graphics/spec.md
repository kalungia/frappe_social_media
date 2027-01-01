# Design spec

```json
{
  "size": "portrait",
  "background": {"photo": 42, "focus": [0.5, 0.4], "overlay": {"color": "brand.dark", "opacity": 0.45, "fade": "bottom"}},
  "layers": [
    {"id": "headline", "type": "text", "text": "Fresh bread at 7", "box": [0.07, 0.58, 0.86, 0.22], "valign": "bottom"},
    {"id": "sub", "type": "text", "text": "Kampala Road, every day", "font": "body", "box": [0.07, 0.82, 0.7, 0.06]},
    {"id": "logo", "type": "image", "media": "logo", "box": [0.8, 0.88, 0.13, 0.07], "align": "bottom-right"}
  ]
}
```

Boxes are `[x, y, w, h]` as 0-1 fractions of the canvas, from the top left. Layers draw in order (first
is at the back). Unknown keys are refused with the list of allowed keys; fix and resend.

## size

`square` 1080x1080, `portrait` 1080x1350, `story` 1080x1920, `landscape` 1200x630, `linkedin` 1200x627,
`x` 1600x900, a ratio like `"3:5"` (1080 wide), or `{"w": 1200, "h": 1200}` (64-4096 px).

## background (one kind)

- Color: `{"color": "brand.light"}`.
- Gradient: `{"gradient": ["brand.primary", "brand.dark"], "angle": 135}`. 2-4 colors; angle like CSS
  (180 = top to bottom, 90 = left to right).
- Photo: `{"photo": <media id>, "fit": "cover", "focus": [x, y], "zoom": 1, "look": "warm_golden",
  "blur": 0-1, "overlay": {"color", "opacity", "fade": "top|bottom|left|right"}}`. `fit: "contain"`
  shows the whole photo over a blurred copy of itself.
- Any background may add `"texture": "paper" | "grain" | 0-1` (grain amount).

## Colors

`#RRGGBB`, `#RRGGBBAA`, CSS names, `transparent`, brand tokens `brand.primary`, `brand.secondary`,
`brand.accent`, `brand.dark`, `brand.light` (from the brand kit colors and their "used for" roles), and
photo tokens `photo.dominant`, `photo.accent`, `photo.muted` (quiet, darker), `photo.soft` (pale),
taken from the design's photo (background photo, else first image layer). get_graphic shows a photo's
colors.

## text layer

`text`, `box`, `font` (`heading` default, `body`, or a Google Fonts family name), `weight` (`regular`,
`medium`, `semibold`, `bold`, `black` or 100-900), `size` (px; omitted, a heading is the largest that fits and body text at most 5% of the width),
`color` (`"auto"` default: the most readable of the brand dark and light on what is behind),
`align` left|center|right, `valign` top|middle|bottom, `line_height` (heading 1.12, body 1.3),
`max_lines` (default 8), `case` upper|lower, `letter_spacing` (em, 0.05-0.2 for small caps labels),
`highlight` (`{"color", "padding": 0.025, "radius": 0.3, "per_line": false}` a pill behind the text),
`opacity`, `shadow` (`true` or `{blur, offset: [x, y], opacity, color}`).
Text wraps on measured widths and shrinks to fit its box; it never leaves the box or the canvas.
Use `\n` to force a line break.

## image layer

`media` (id, `logo`, `logo_reversed`, or `logo:auto` = reversed logo on dark areas), `box`,
`fit` contain|cover, `focus` (cover), `align` within the box for contain (`center`, `top-left`,
`bottom-right` ...), `radius` (0-0.5 corner rounding), `opacity`, `shadow`, `look` (photo look name).

## shape layer

`shape`: `rect`, `rounded` (`radius` 0-0.5 of the short side), `circle` (ellipse in the box), `line`
(box top-left to bottom-right; h 0 = horizontal), `dashed` (`dash` length), `barcode` (decorative bars,
`seed` text), `arrow` (`from` and `to` as [x, y] fractions, `curve` -1 to 1 bends it, `head` size;
no box needed). `fill`, `stroke` (`{color, width}`), `opacity`, `shadow`.

## chips layer

For any list of short items (services, prices, domain endings, hashtags, menu items, features), use
one `chips` layer instead of a text list. It lays the items out as pills in rows, picks the largest
size that fits its box, and keeps text readable.

`items` list of short texts (at most 40); `box`; `fill` chip colour (default `brand.light`);
`color` text colour (`auto` default); `highlight` list of item indexes or texts drawn with
`highlight_fill` (default `brand.dark`) and `highlight_color`; `stroke` {color, width}; `radius` 0-0.5
of the chip height (0.5 = pill); `gap` fraction of the width; `align` left/center/right; `stagger`
true offsets every other row like a brick wall; `font`, `weight` (default semibold), `size`
(px or auto), `opacity`, `shadow`. Give it a tall box (30-50% of the canvas) so the chips are big.

Exact rows (to reproduce a reference): instead of `items`, give `rows`, a list of rows each a list
of chips, and `offsets`, one fraction of the canvas width per row where the row starts (negative or
past the edge to run off the canvas). Rows fill the box from the top: each row's height is the box
height shared by the rows less `row_gap` (fraction of the canvas height); `size` sets the text. A
warning names any chip whose text the edge cuts: items the user listed must stay fully visible.
A chip can be an object `{"text": "...", "highlight": true, "fill": "#..."}`.

Text in any layer: a line break is a real newline; never write the two characters backslash n.
Bold spans: wrap words in `**` inside a text layer (`"a **great domain** name"`) to set them bolder
than the layer's weight.

## edit_graphic changes

`{"layers": [{"id": "headline", "text": "New words", "size": 110}], "background": {"overlay": {"opacity": 0.6}}}`
merges into the stored spec. Give `type` with a new id to add a layer, `{"id": "x", "remove": true}`
to drop one, `"order": ["photo", "headline"]` to restack, a new background kind to replace it, and
`null` to delete a key.
