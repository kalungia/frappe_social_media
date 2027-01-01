# Sizes and safe zones (2026)

| Use | size | Pixels | Notes |
| --- | --- | --- | --- |
| Any feed, several networks at once | `square` | 1080x1080 | Safest cross-network choice. |
| Instagram and Facebook feed | `portrait` | 1080x1350 (4:5) | Most screen space in feeds. The grid crops to 3:4, so keep text in the middle 1012x1350. |
| Stories, Reels, TikTok, Shorts covers | `story` | 1080x1920 (9:16) | Keep text and logos inside the centre 1080x1610: nothing in the top and bottom 14%; keep 6% side margins. The renderer moves text and logos into the safe zone and says so. |
| Facebook and LinkedIn link image | `landscape` / `linkedin` | 1200x630 / 1200x627 | Small on phones: 3-6 words, big type. |
| X (Twitter) | `x` or `square` | 1600x900 or 1080x1080 | 16:9 shows uncropped in the timeline. |
| LinkedIn feed image | `square` or `portrait` | 1080x1080 / 1080x1350 | Portrait takes more room in the feed. |
| Pinterest | `"2:3"` | 1000x1500 | Tall pins; text at the top half. |
| Threads, Bluesky, Mastodon | `square` or `portrait` | | Same as Instagram feed. |
| YouTube thumbnail | `{"w": 1280, "h": 720}` | | Face plus 3-4 huge words. |
| Carousel slides | same size for every slide | `portrait` or `square` | Keep layout and margins identical across slides. |

Picking: the draft's accounts decide. One image for several networks: `square`. Instagram-only:
`portrait`. A story request or 9:16 video cover: `story`. A link share: `landscape`.

Legibility: at feed size, headline text below about 4.5% of the width (48 px on 1080) reads poorly;
body text should stay above 2.2% (24 px). The renderer warns below that.
