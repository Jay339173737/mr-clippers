# Movie YouTube Shorts — Cinematic Style & Viral Scene Guide

Reference playbook for **Movie Scene Clips** on YouTube Shorts (`1080×1920`, original movie dialogue only), modeled after the viral **`HxCecxSQvIY`** (`1:1` black-bar letterbox + ALL-CAPS accent hook + clean white lower-frame captions + optional dimmed ending punchline) format.

---

## 1. Visual Framing Modes (`settings.txt: framing`)

### Mode A: `square_letterbox` (Default — `HxCecxSQvIY` Reference Format)
Full-width near-square movie window on pure black bars—keeps actors' faces large and intimate on mobile while leaving clean headroom for the top hook and bottom YouTube Shorts UI:
- **Canvas:** `1080×1920` (`9:16`), solid pure `#000000` black bars (sharp 90° edges, no rounded corners, no blur unless `bg_mode=blur` is explicitly set).
- **Movie Window:** `1080×1020` (`~53%` of canvas height), center-cropped horizontally with `focus_x` (`0.5` default), positioned at `y = 450` (`~23.4%` black bar above, `~23.4%` black bar below).
- **Top Hook Title (`--hook`):**
  - Static **2-line ALL CAPS** heavy geometric sans-serif (`Poppins ExtraBold`, `66px`), centered inside the top black bar directly above the movie window (`y ≈ 290–425`).
  - Wrap key impact word(s) in asterisks `*WORD*` to highlight them in bright **red-orange `#E8451E`** (e.g., `HE BET HE COULD QUIT\nHIS PHONE *ADDICTION*`).
  - Clean black background—no white box, no channel handle/avatar, no emojis.
- **Dialogue Captions:**
  - Overlaid directly inside the **lower-center of the movie frame** (`MarginV = 560`, ~110px above the bottom edge of the movie window—well clear of the bottom black bar and Shorts UI).
  - **1–3 words per chunk**, **mixed/sentence case**, **solid white (`#FFFFFF`)** with crisp thin dark outline (`4`) + drop shadow (`3`). No background box and **no word-by-word highlight** by default.
- **Optional Ending Punchline / Moral Overlay (`--ending-text`):**
  - During the final `2.0–3.0s` (`--ending-dur 2.5`), dims the movie window (`black@0.48`) and displays a dead-center **2–3 line Title Case** payoff/moral statement (`Poppins ExtraBold`, `62px`, white with `*accent*` in `#E8451E`, e.g., `Social Media Addiction\nBroke His Promise\nin *3 Days*`).

### Mode B: `widescreen` (Optional — Uncropped 16:9 / 2.39:1 Letterbox)
Preserves the full horizontal movie aspect ratio (`1080×608` for `16:9`) on black (or blurred) bars with the same ALL-CAPS accent hook above and captions cleanly below.

### Mode C: `fill` (Optional — Full-Bleed 9:16 Vertical Crop)
Zooms and crops the movie to fill `1080×1920` with `focus_x` (`0.0..1.0`), `zoom`, and optional subtle `motion` (`none`, `zoom_in`, `zoom_out`, `pan_left`, `pan_right`).

---

## 2. Cinematic Color Grades (`settings.txt: grade`)

- `cinematic_teal` (default): Slight contrast lift (`1.08`), cool desaturated shadows / balanced skin tones, subtle sharpening (`unsharp=5:5:0.45`), gentle vignette (`PI/5`).
- `dark_noir`: Deeper blacks (`brightness=-0.04`), stronger contrast (`1.15`), desaturated (`0.78`), moody vignette (`PI/4.2`). Best for thrillers, crime, tense drama.
- `moody_warm`: Warm tungsten/amber highlights, soft contrast (`1.07`), slight saturation boost (`1.08`), gentle vignette.
- `crisp`: Clean HD pop (`contrast=1.06, saturation=1.06, unsharp=5:5:0.5`), no vignette.
- `none`: Untouched original movie color grade (recommended when the source film already has strong lighting shifts).

---

## 3. Viral Movie Scene Scoring Rubric (25 Points)

When a dropped video is **> 90 seconds** (long scene or full movie), transcribe and score candidate **20–55 second** scenes (sweet spot: **24–42s**). Keep only **19+ / 25**:

| Criterion | Max | What Wins on YouTube Shorts |
| :--- | :---: | :--- |
| **0–2s Tension / Hook** | 5 | Opens mid-dialogue, on a challenge/bet, chilling question, or emotional conflict—zero slow establishing shots. |
| **Self-Contained Micro-Arc** | 5 | Clear setup → escalation → payoff/relapse/twist that hits even if the viewer never saw the movie. |
| **Dialogue Clarity & Pacing** | 5 | Tight, punchy 1–3 word beats that keep retention high without rambling exposition. |
| **Emotional Spike / Moral Punch** | 5 | Delivers goosebumps, irony, or a sharp final takeaway that pairs naturally with an ending punchline. |
| **Comment-Bait Factor** | 5 | Relatable human flaw, moral dilemma, or debate that triggers comments and shares. |

---

## 4. Hook & Ending Punchline Formula

- **Top Hook (`--hook`):** Always **2 short lines, ALL CAPS**, `6–10 words` total, with **1–2 emotional trigger words wrapped in `*...*`** for `#E8451E` red-orange highlight:
  - `HE BET HE COULD QUIT\nHIS PHONE *ADDICTION*`
  - `SHE THOUGHT HE WAS\n*BLUFFING* ABOUT LEAVING`
  - `ONE QUESTION EXPOSED\nHIS *BIGGEST LIE*`
- **Ending Punchline (`--ending-text`, optional):** **2–3 short lines, Title Case**, delivered over dimmed footage in the last `2.0–3.0s`, highlighting the key outcome/number in `*...*`:
  - `Social Media Addiction\nBroke His Promise\nin *3 Days*`
  - `Pride Cost Him\nEverything He Built\nin *One Night*`

---

## 5. Audio Standards

- **Original Movie Audio Only (Default):** Normalized to `-14 LUFS` (`48000 Hz` stereo AAC `192k`), preserving original dialogue and film score.
- **Optional Music Override:** Only mixed in if a music file is dropped in the job folder (and `music != none`), ducked heavily (`-26 LUFS`) under dialogue with sidechain compression.

---

## 6. `settings.txt` Reference

```ini
# Framing: square_letterbox (default, 1080x1020 HxCecxSQvIY format) | widescreen | fill
framing=square_letterbox
# Background for letterbox modes: black (default) | blur
bg_mode=black
# Color grade: cinematic_teal (default) | dark_noir | moody_warm | crisp | none
grade=cinematic_teal
# Top 2-line ALL-CAPS hook (wrap accent word in *asterisks*; leave blank for 3 AI options)
hook=
# Accent hex color for *highlighted* words in hook & ending text (default: #E8451E red-orange)
accent_color=#E8451E
# Optional dimmed ending moral/punchline (2-3 lines Title Case, use *asterisks* for accent)
ending_text=
ending_dur=2.5
# Optional subtle movie title label (leave blank for clean HxCecxSQvIY style)
movie_title=
# Number of Shorts to extract when source video is > 90s
clips=3
# Silence trimming (false by default to preserve cinematic pacing)
trim_silences=false
silence_dur=1.2
# Captions: false = mixed case solid white (default HxCecxSQvIY style), true = UPPERCASE
uppercase_captions=false
highlight_words=false
# Audio: original movie audio only by default; drop a music file to mix ducked underneath
music=auto
music_lufs=-26
# Whisper model: base (default) | small | turbo
whisper_model=base
# Horizontal crop focus (0.0 left .. 0.5 center .. 1.0 right) & fill-mode motion
focus_x=0.5
motion=none
```
