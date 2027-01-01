# Creative-director loop and quality gate

You cannot see the pixels, so use what the tools measure: every text layer comes back as
`id size lines contrast`, and a `Check:` line lists measured problems (low contrast, text too small,
text shrunk to fit, a layer moved into the story safe zone). Treat a clean result as a pass only for
what was measured; the brief is still yours to check.

## Loop

1. Use: where it goes (network, feed or story, carousel slide), who sees it, the one message.
2. Locks: what must not change: exact words and prices, spelling rules, product look, people, logo,
   brand colors. Write locked words into the spec exactly.
3. Editing level: pick the smallest that does the job: color fix → crop or expand → background swap
   → full redesign. Do not redesign when a color fix was asked.
4. Mood: 2-3 concrete words (warm, airy, bold, calm, premium, playful) that decide the look, layout
   and colors.
5. Execute: one make_graphic or edit_photo.
6. Review with the checklist below.
7. Every `Check:` line must be fixed before you stop: small text, low contrast, shrunk text, low
   coverage (too much empty canvas), missing brand colours. Fix with edit_graphic, one variable at a
   time (text size, box, chips, overlay, color, crop). After three rounds, return the best version
   and say in one line what still falls short.
8. A tool error is not a reason to simplify the design: read the message, fix that key, and keep
   the layout you planned.

## Checklist

Must pass:

- Exact words and numbers are right; brand spelling rules followed.
- Contrast: every text layer at least 4.5 (3 for headlines over 4.5% of the width).
- No `Check:` line about shrinking or safe zone left unhandled.
- Size matches the destination (sizes.md). Story text inside the centre band.
- People and products unchanged except light and color.
- Logo follows the brand kit setting and Design rules (corner, size).

Craft:

- One focal point; reading order headline → detail → call to action.
- At most two fonts, at most three colors plus neutrals.
- Margins at least 6%; boxes aligned to a shared left edge or centred.
- Headline 3-8 words; the graphic reads in two seconds at phone size.
- The design would not fit a competitor by swapping the logo: use the brand's colors, photos and
  voice.

## Fix table

| Problem | One fix |
| --- | --- |
| Low contrast on a photo | Raise overlay opacity by 0.15, or add `fade` behind the text, or a highlight. |
| Text shrunk or too small | Fewer words, or a taller box; never a smaller font below the minimum. |
| Too busy | Remove a layer; more space between blocks. |
| Off-brand colors | Switch to brand tokens. |
| Photo subject cut | Move `focus` toward the subject, or `fit: contain`. |
| Looks fake after editing | `from_original: true` with half the strength. |
