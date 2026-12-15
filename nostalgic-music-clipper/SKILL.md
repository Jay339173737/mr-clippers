---
name: nostalgic-music-clipper
description: >-
  Use this skill to discover, analyze, and clip nostalgic songs, modern Gen-Z
  anthems, or live concert performances into 45-58 second 1080p music edits
  with dead-center vertical stacked progressive-highlight captions (Arial Narrow
  lowercase, muted gray lighting up word-by-word to white), visible 35mm film
  grain and optical halation textures, and a mandatory Copyright Risk Report.
  Activate when the user asks for nostalgic music clips, concert clips, Gen-Z
  music edits, or references C:\Users\jayro\Downloads\musci.
---

# Nostalgic Music Clipper

Curate and render recognizable nostalgic, Gen-Z, or live concert music clips (~45–58s full emotional arcs) with signature center-stacked progressive-highlight captions, visible analog film textures, and responsible copyright reporting.

## Default Paths
- **Sources:** `C:\Users\jayro\Downloads\musci\sources\`
- **Rendered Clips:** `C:\Users\jayro\Downloads\musci\clips\`
- **Renderer Script:** [render_clip.py](./scripts/render_clip.py)

---

## Locked Visual & Caption Spec

### 1. Signature Caption Format (`prettycriuer` style)
- **Font:** `Arial Narrow` (regular, non-bold, `Fontsize: 86` on `1920x1080`, zero outline/stroke/box/shadow).
- **Case & Punctuation:** All **lowercase** except `"I"`, `"I'm"`, `"I'd"`, `"I'll"`, `"I've"`. Strip trailing periods/commas; keep apostrophes.
- **Layout:** Vertical **1-word-per-line stack**, dead-center (`Alignment=5`, max 6 words per stack).
- **Animation:** The full phrase appears together in muted translucent gray (`\1c&HFFFFFF&\1a&H90&`) and illuminates **word-by-word to 100% pure white (`\1a&H00&`)** right on each sung word's onset.
- **Layer Order:** Always render `ass=...` **after** all color grading, halation, grain, and vignette filters so text stays razor-sharp.

### 2. Visible Analog Film Textures (True RGB Pipeline)
Always convert to `format=gbrp` before highlight halation (`blend=all_mode=screen`) to avoid YUV purple casts, and encode with `-tune grain` so H.264 preserves chunky 35mm film grain:
- **`35mm` (Default emotional/ballad/night look):** True RGB warm highlight halation, lifted cool-teal charcoal shadows, warm highlights, subtle RGB chromatic aberration (`rgbashift=rh=-2:bh=2`), 2x-scaled chunky ISO 800 grain (`scale=960:540 -> noise=c0s=22:c1s=10:c2s=10 -> scale=1920:1080`), soft vignette (`PI/4`).
- **`retro` (80s/90s/2000s camcorder / faded Kodak look):** Warm golden halation, lifted plum-warm shadows, stronger RGB CA (`rh=-3:bh=3:rv=1:bv=-1`), chunky analog grain (`c0s=24`), vignette (`PI/3.8`).
- **`clean`:** No film texture overlay (only if explicitly requested).

### 3. Duration & Pacing
- **Target Duration:** **45–58 seconds** (full emotional arc: iconic intro/build-up + chorus + payoff/drop).
- **Hard Cap:** Keep every clip **≤ 58.0 seconds** so it fits YouTube Shorts and stays under TikTok/Instagram's 60-second window.
- **Audio Entry/Exit:** Start immediately on the recognizable hook/beat with zero dead air; apply a smooth `0.5s` audio fade-out at the end.

---

## Step-by-Step Workflow

### Step 1 — Song Discovery & Source Verification
1. Select recognizable songs across diverse eras/genres (2000s, 2010s, Childhood, Old YouTube, Gaming, Emotional, Classic Pop, Modern Gen-Z, or Live Concerts). Avoid repeating the same artist or genre back-to-back.
2. Verify official YouTube links via `search_web` before downloading or citing.
3. Download sources (up to 1080p MP4) into `C:\Users\jayro\Downloads\musci\sources\` using `yt-dlp` (or use local files provided by the user). For long concert sets, use `--download-sections` to fetch only the target song. Never bypass paywalls, DRM, or CAPTCHAs.

### Step 2 — Actual Audio Listening & Arc Selection
1. Extract a short MP3 preview (`96k`–`128k`) of candidate sections and **actually listen** via `read_file` before locking timestamps. Never invent timestamps without analyzing the audio.
2. Choose the most recognizable 45–58s arc (not automatically the chorus—iconic intros, bridges, or crowd sing-alongs often hit harder).

### Step 3 — True Per-Word Vocal Alignment
1. Slice the exact target audio window to 16kHz mono WAV and run Whisper with word timestamps:
   ```powershell
   whisper <clip.wav> --model small --language en --beam_size 1 --best_of 1 --condition_on_previous_text False --no_speech_threshold 0.95 --word_timestamps True --output_format json --output_dir <out_dir>
   ```
2. **Never distribute words evenly across long lines on live/concert vocals**—singers hold notes and pause between phrases. Anchor every word's highlight time to Whisper's actual onset timestamps (respecting pauses and stretched notes), and fix any Whisper crowd/reverb typos cleanly.
3. Always subtract the true clip origin when merging multiple JSON windows, and sort words chronologically so two stacked phrases never overlap on screen.

### Step 4 — Render with `scripts/render_clip.py`
Prepare a JSON spec file and run:
```powershell
python -u "C:\Users\jayro\.gemini\config\skills\nostalgic-music-clipper\scripts\render_clip.py" <spec.json>
```
See `scripts/render_clip.py` for the JSON schema (`source`, `output`, `ass_path`, `start`, `duration`, `look`, `phrases`).

### Step 5 — Mandatory Visual QA
Before delivering any clip:
1. Verify final duration with `ffprobe` (must be **≤ 58.0s**).
2. Extract at least 1–2 mid-phrase JPEG frames per clip and inspect them with `read_file` to confirm:
   - Zero overlapping double captions.
   - Crisp `Arial Narrow` dead-center stacked layout with clear gray-to-white progression.
   - Visible 35mm grain and halation with zero purple YUV cast.

### Step 6 — Output & Mandatory Copyright Risk Report
For every delivered clip or batch, provide:
- Clickable `file://` link, exact timestamps, duration, and why that section hits.
- Suggested opening/post caption (varied per song).
- **Copyright Risk Report:**
  - **Music Copyright:** Commercial / Royalty-free / Licensed / Unknown
  - **Video Footage:** Official MV / Broadcast Live Concert / Original / Licensed / AI-generated
  - **Platform Compatibility:** YouTube Shorts / TikTok / Instagram Reels
  - **Potential Risks:** Honest disclosure of Content ID claims, muting, blocking, or monetization limits.
  - **Recommended Alternative:** Original/royalty-free B-roll + in-app platform audio library when using commercial music.
- **Strict Rules:** Never guarantee copyright safety, never invent permissions, and never claim film grain/filters/pitch shifts make copyrighted media legal.
