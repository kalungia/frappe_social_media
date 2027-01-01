# Editing a reference image (rewrite_image)

When the user gives an image to follow (inspiration, reference, template, example, "like this"),
edit that image instead of drawing a new one. Its layout, fonts, photos, shapes and spacing stay
exactly as they are; only the words, colors and logo change.

## Steps

1. `read_image_text(media_id)`: every line of text with its number, box, color, weight and alignment,
   plus the image's main colors.
2. Plan every line. Each one is either replaced with the user's words, removed (`text: ""`) or kept
   (only for neutral words like "Register now" that suit the post). Nothing of the other brand may
   stay: brand name, logo, prices, dates, addresses, links, phone numbers, slogans.
3. Match roles, not positions: the old headline gets the user's headline, the old price gets the
   user's price, the old date the user's date, the old link the user's link. Keep the same number of
   words roughly; a line gives about the same room as its old text plus free space around it.
4. Colors: map the main brand-like colors to the user's brand, keeping light and dark roles:
   `recolor: [{from: "#FFC93C", to: "brand.primary"}, {from: "#0E2A47", to: "brand.dark"}]`.
   Leave photo colors and plain white or black alone unless they are the other brand's colors.
5. Logo: where the old logo or brand name was, `logo: {line: 1}` (erases that line and places the
   brand kit logo) or `logo: {box: [x, y, w, h]}` for a drawn logo with no text.
6. Call `rewrite_image(media_id, lines=[{line: 3, text: "..."}, ...], recolor=[...], logo={...})`.
   Lines can also be found by their old text: `{find: "Innovation Hub", text: "On Zoom"}`.
7. Read the result line. `shrunk ... shorten it` or `too long for its space` means the words are too
   long for that spot: shorten them, or give `width` (fraction of the canvas) when there is free
   space. `lines left as in the original` lists lines you did not handle: replace or remove them.
8. Fix with another rewrite_image call on the result's media id, passing only what changes. It always
   works from the original image, so quality does not drop.

## Options per line

- `text`: the new words ("" removes the line).
- `weight`: regular, medium, semibold, bold, black (detected from the old text if left out).
- `color`: a hex or brand token (default: the old text's color, then recolor applies).
- `align`: left, center or right (detected).
- `font`: heading, body or a font family (default: the brand fonts).
- `size`: px, or fraction of the width (default: the old text's size).
- `width`: room in canvas width fractions when the words need more space.
- `box`: [x, y, w, h] to place new text somewhere else; with `like: 3` it copies line 3's style.

Redraw with make_graphic only when the user asks for a new design, the user's words cannot fit the
image's spaces even when shortened, or the image is a photo with no designed text.
