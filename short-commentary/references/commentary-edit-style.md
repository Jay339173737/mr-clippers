# Faceless Commentary Edit Style & Safe-Zone Guide

> [!NOTE]
> **`@instavidsW` Default Override:** [instavidsw-style-guide.md](./instavidsw-style-guide.md) is the active default style for this skill (full-bleed `fill` framing, `MarginV=800` `Poppins ExtraBold` captions, `0–2s` red `pointer`, `sound_label`s, `flash`es). Only apply the `card`-mode and bottom-caption defaults below when explicitly requested for wide text screenshots.

Use this reference in **Mode 2 (Post-Production)** when mapping `timeline.json`, `overlays.json`, captions, and audio mixing for `render_commentary_short.py`.

---

## 1. Visual Rhythm & Retention Rules

Faceless commentary lives or dies on **visual pacing**—the viewer has no talking head to anchor attention, so the visual layer must continuously illustrate and punctuate the voiceover.

- **0.0–2.0s Hook Rule:** Open immediately on the highest-impact clip or receipt screenshot + an optional bold `headline_banner`. Never start with a black fade-in, intro logo, or slow panning shot.
- **1.5–3.0s Visual Beat Cadence:** Change the visual state every **1.5 to 3.0 seconds** by:
  - Cutting to the next source clip or B-roll (`clips/`),
  - Popping a news/social receipt (`screenshot_popup` or switching to a `card` segment),
  - Applying a `punch_in` or `zoom_in` motion cut on the same clip, or
  - Dropping a `highlight_box`, `stat_card`, or `callout` card when a key number or rule is spoken.
- **Zero Dead Frames:** Never hold an unmoving static image/clip for longer than `3.5s`.

---

## 2. YouTube Shorts `1080×1920` Safe Zones

Keep every critical element inside YouTube Shorts' unobstructed viewport:

| Zone | Coordinates (`1080×1920`) | Purpose |
| :--- | :--- | :--- |
| **Top Unsafe Zone** | `y = 0..160` | Reserved for Shorts tab / status bar — keep empty. |
| **Top Banner / Source Zone** | `y = 180..305` | `headline_banner` (`y = 195`) and `source_tag` (`x = 64, y = 185`). |
| **Center Visual Stage (`card`)** | `y = 310..1240` (`max_w = 960, max_h = 900`) | Centered rounded card over darkened blurred backdrop (`gblur=sigma=26`). |
| **Captions Safe Zone** | `y = 1320..1460` (`MarginV = 480`) | Word-synced ASS captions — clear of `card` bottom edge and YouTube bottom UI. |
| **Right UI Column** | `x = 920..1080, y = 950..1920` | Like / Comment / Share / Remix buttons — keep `stat_card` / `callout` left of `x = 900`. |
| **Bottom Unsafe Zone** | `y = 1540..1920` | Channel handle, video title, audio ticker, scrubber — keep clear of captions & text. |

---

## 3. Framing Modes: `card` vs `fill` vs Overlays

### When to Use `card` (`mode: "card"`)
Use for **16:9 landscape clips**, **tweets**, **news headlines**, **Reddit threads**, **charts**, and **documents** (anything with `aspect >= 1.25` or readable text):
- Renders a blurred, slightly darkened full-screen backdrop of the same media (`gblur=sigma=26, eq=brightness=-0.20`) so there are no harsh black letterbox bars.
- Places the sharp original media centered inside `960×900` with `28px` rounded corners and a subtle `3px` translucent white border, preserving 100% of text and edges.
- `mode: "auto"` automatically selects `card` for images or horizontal video (`width / height >= 1.20`).

### When to Use `fill` (`mode: "fill"`)
Use for **9:16 vertical clips**, **reaction footage**, **atmospheric B-roll**, or **dramatic `punch_in` close-ups** (`width / height < 1.20`):
- Scales to cover the full `1080×1920` frame and applies smooth motion (`zoom_in`, `zoom_out`, `punch_in`, `pan_left`, `pan_right`).

### Motion Options (`motion`)
- `zoom_in`: Smooth `1.00 -> 1.08` push-in (default for commentary clips and screenshots).
- `zoom_out`: `1.08 -> 1.00` pull-back (great for reveals).
- `punch_in`: Instant `1.12 -> 1.18` tight crop (emphasizes reactions or punchlines).
- `pan_left` / `pan_right`: Smooth horizontal drift (`1.12x` overscan).
- `none`: Locked frame (best when pairing with a precision `highlight_box` over static screenshot text).

### Precision Overlays (`overlays.json`)
1. **`headline_banner`:** Top hook bar (`y = 195`) for the first `2.0–3.5s` (e.g., `"THEY HID THIS FOR YEARS"`).
2. **`screenshot_popup`:** Floats a tweet/article/comment PNG over a running background video clip (`y = 330`, `max_w = 920`, `max_h = 620`) for `2.0–4.0s` so motion keeps playing behind it.
3. **`highlight_box`:** Translucent yellow (`0xFACC15@0.35`) or red (`0xEF4444@0.35`) marker box over a key line or stat on a static `card` screenshot. **Always inspect the source screenshot via `read_file` and compute canvas coordinates before setting `x, y, w, h`.**
4. **`stat_card` / `callout`:** Matte dark frosted glass card (`0x0E0E12@0.88`, `3px` left accent bar) anchored at `bottom_left` (`y = 1320`, avoid overlapping captions if captions are active—prefer `top_center` at `y = 195` when captions occupy `y = 1320..1460`, or keep `stat_card` brief during non-overlapping beats).
5. **`source_tag`:** Compact top-left attribution pill (`x = 64, y = 185`, e.g., `"CLIP: @MrBeast"` or `"SOURCE: Reuters"`) for fair-use clarity and credibility.

---

## 4. Audio & Caption Mixing Standards

- **Silence Trimming:** Trim voiceover pauses longer than `0.35s` down to `0.07s` micro-breaths (`transcribe_voiceover.py --silence-dur 0.35 --pad 0.07`) for tight, breathless Shorts pacing.
- **Voiceover Loudness:** Normalized to `-14 LUFS / -1 dBTP` (`48000 Hz` stereo).
- **Music Bed:** `assets/music/default_bed.mp3` normalized to `-25 LUFS` with `sidechaincompress` ducking (`threshold=0.05:ratio=2.8:attack=35:release=400`) under voiceover, plus `0.5s` fade-in and `1.0s` fade-out.
- **Source Clip Soundbites:** Source clip audio is muted by default so it never clashes with the narrator. Only set `"clip_audio_db": -8` on a specific segment when the narrator intentionally pauses for a reaction soundbite.
- **Word-Synced Captions:** `2–3` words per chunk (`--max-words 3`), uppercase (`--uppercase`), `TikTok Display Medium` (`72px`), active word scaled `108%` in `#FFD400` (`&H0000D4FF&`) with thick black outline (`Outline=5`), positioned at `MarginV = 480`.
