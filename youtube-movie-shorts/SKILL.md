---
name: youtube-movie-shorts
description: >-
  Use this skill to edit and package cinematic Movie Scene Clips for YouTube Shorts
  (1080x1920) using original movie dialogue only (no voiceover), styled after the viral
  HxCecxSQvIY format: 1080x1020 center-cropped movie window on pure black bars, bold 2-line
  ALL-CAPS top hook with red-orange (#E8451E) accent keyword, clean 1-3 word mixed-case
  solid white dialogue captions inside the lower movie frame, and an optional dimmed ending
  moral/punchline overlay. Supports Auto-Inbox mode ('edit movie inbox' / 'check movie inbox')
  for E:\Creatives\01_Inbox\Movie_Shorts\, auto-detecting pre-cut
  scenes (<=90s) vs longer clips/full movies (>90s), hybrid framing (square_letterbox,
  widescreen, or fill), -14 LUFS original audio (with optional ducked music), 5-frame QA,
  and copy-ready YouTube Shorts post metadata.
---

# YouTube Movie Shorts

Auto-Inbox and post-production pipeline for **cinematic Movie Scene Clips** on YouTube Shorts (`1080×1920`, **original movie dialogue only**—never generate AI voiceover), following the **`HxCecxSQvIY`** format by default:

- **Default Framing (`square_letterbox`):** Pure `#000000` black bars with a full-width `1080×1020` center-cropped movie window (sharp 90° edges), bold 2-line **ALL-CAPS** top hook with `*accent*` highlight (`#E8451E` red-orange), clean **1–3 word mixed-case solid white** dialogue captions inside the lower movie frame, and an optional dimmed **ending moral/punchline** over the last `2.5s`. Also supports `widescreen` and `fill` (9:16 full-bleed) via `settings.txt`.
- **Auto-Detect Source Length:** Pre-cut scenes (`<= 90s`) are polished directly; longer scenes or full movies (`> 90s`) are transcribed and scored to extract the top viral `20–55s` moments.
- **Audio Default:** Original movie audio normalized to `-14 LUFS`. Background music is **off by default** and only mixed in (heavily ducked at `-26 LUFS`) if a music file is dropped in the job folder.

---

## Auto-Inbox Mode (`edit movie inbox`)

When the user says `"edit movie inbox"`, `"check movie inbox"`, or drops a folder into `E:\Creatives\01_Inbox\Movie_Shorts\`:

1. Scan pending jobs:
   ```powershell
   python C:\Users\jayro\.gemini\config\skills\youtube-movie-shorts\scripts\scan_movie_inbox.py
   ```
   (Add `--include-done` if the user asks to re-edit or extract more clips from an already processed folder.)
2. For each pending job folder returned, inspect `auto_mode` (`"scene"` or `"extract"`), `videos`, `music_files`, `watermarks`, `notes`, and `settings`.
3. Run **Stages 1–2** first to transcribe original dialogue and present the **Scene & Hook Approval Plan** to the user. Once approved, run **Stages 3–6**, outputting to:
   - `E:\Creatives\04_Finished_Exports\Movie_Shorts\<folder-name>\<clip-name>.mp4`
   - `E:\Creatives\04_Finished_Exports\Movie_Shorts\<folder-name>\post_captions.txt`
   - `<inbox-folder>\.done.json` (recording output paths, clip timestamps so future runs never repeat scenes, and render timestamp).

---

## Stage 1: Transcribe Original Movie Dialogue

Run [transcribe_movie_clip.py](./scripts/transcribe_movie_clip.py) into a temporary working folder (`<work-dir>\transcript\`):

```powershell
python C:\Users\jayro\.gemini\config\skills\youtube-movie-shorts\scripts\transcribe_movie_clip.py `
  "<path-to-movie-video>" `
  --out-dir "<work-dir>\transcript" `
  --model base
```

- Pass `--trim` **only** if `settings.txt` sets `trim_silences=true` (off by default to preserve cinematic acting pauses).
- Use `--model small` or `turbo` if dialogue is whispered, accented, or under loud sound design.

---

## Stage 2: Plan Scene Cuts, Hook & Ending Punchline (Mandatory Approval Gate)

Read [movie-shorts-style-guide.md](./references/movie-shorts-style-guide.md) before finalizing the plan:

- **If `auto_mode == "scene"` (`<= 90s`):** Trim only dead lead-in / trailing tails if needed (sweet spot **24–42s**).
- **If `auto_mode == "extract"` (`> 90s`):** Score candidate **20–55s** scenes on the **25-point Viral Movie Scene Rubric**; keep only **19+ / 25** (extract `settings.clips`, default `3`), never repeating timestamps in `.done.json`.
- **Top Hook Title (`--hook`):** If `settings.hook` is blank, write **3 two-line ALL-CAPS hook options** with `*accent*` word(s) in `#E8451E` (e.g., `HE BET HE COULD QUIT\nHIS PHONE *ADDICTION*`).
- **Optional Ending Punchline (`--ending-text`):** Propose a punchy 2–3 line Title Case closing statement for the final `2.5s` over dimmed footage (e.g., `Social Media Addiction\nBroke His Promise\nin *3 Days*`)—or omit if the scene ends on a killer spoken line.

**STOP before Stage 4 rendering** and present a concise **Scene & Hook Plan** showing:
1. Clip timestamp(s) + runtime + viral score (for `extract` mode).
2. Framing (`square_letterbox` default / `widescreen` / `fill`), color `grade`, caption style, and audio/music plan.
3. **3 Top Hook Title options** (with `*accent*` keywords) + proposed **Ending Punchline** (or none).

Wait for the user to say **"approve"** / **"go"** / request tweaks before rendering.

---

## Stage 3: Generate Dialogue Captions

Run [generate_movie_captions.py](./scripts/generate_movie_captions.py):

```powershell
python C:\Users\jayro\.gemini\config\skills\youtube-movie-shorts\scripts\generate_movie_captions.py `
  --whisper-json "<work-dir>\transcript\<video_stem>_16k.json" `
  --start <clip-start-sec> `
  --end <clip-end-sec> `
  --framing square_letterbox `
  --output "<work-dir>\clip_01.ass"
```

- Defaults to the `HxCecxSQvIY` caption style: **1–3 words per chunk**, **mixed case**, **solid white** with crisp outline/shadow positioned inside the lower-center of the movie frame (`MarginV=560`).
- Pass `--cuts-json` instead of `--start`/`--end` for multi-cut timelines. Pass `--uppercase` or `--highlight-words` only if requested in `settings.txt`.
- If using `--ending-text`, pass `--mute-last <ending_dur>` so dialogue captions cleanly clear before the centered ending punchline appears.

---

## Stage 4: Render `1080×1920` Movie Short

Run [render_movie_short.py](./scripts/render_movie_short.py):

```powershell
python C:\Users\jayro\.gemini\config\skills\youtube-movie-shorts\scripts\render_movie_short.py `
  --input "<path-to-movie-video>" `
  --start <clip-start-sec> `
  --end <clip-end-sec> `
  --framing square_letterbox `
  --grade cinematic_teal `
  --hook "HE BET HE COULD QUIT\nHIS PHONE *ADDICTION*" `
  --accent-color "#E8451E" `
  --ending-text "Social Media Addiction\nBroke His Promise\nin *3 Days*" `
  --ending-dur 2.5 `
  --subtitles "<work-dir>\clip_01.ass" `
  --verify-frames "<work-dir>\qa_frames\clip_01" `
  --output "<output-dir>\clip_01.mp4"
```

- Pass `--music "<music-file>" --music-lufs -26` **only** when a music file was dropped in the job folder (and `settings.music != none`).
- Omit `--ending-text` if no closing moral/punchline card is planned.

---

## Stage 5: Visual & Audio QA Gate (Mandatory)

1. Inspect **all 5 QA PNGs** in `<work-dir>\qa_frames\<clip>` via `read_file` to verify:
   - `1080×1020` movie window is cleanly centered on pure black bars with actors' faces well-framed.
   - 2-line ALL-CAPS top hook sits cleanly above the movie window with crisp `#E8451E` accent word(s) and zero clipping.
   - Mixed-case white dialogue captions sit cleanly in the lower movie frame, clear of Shorts UI.
   - If `--ending-text` is used, `05_end.png` shows the dimmed frame and dead-center punchline cleanly.
2. Confirm `width == 1080`, `height == 1920`, and `av_sync_diff < 0.05` in the JSON QA summary. Fix and re-render before delivery if any check fails.

---

## Stage 6: Deliver Copy-Ready Post Metadata

Save `<output-dir>\post_captions.txt` **AND** print directly in chat for every rendered Short:
- **YouTube Shorts Title** (short, punchy, story-driven hook + 2–3 key hashtags)
- **3 Hook Caption Options** (scroll-stopping 1-liners)
- **Short Description** (2-line story summary + `Clip: <Movie Name>.` + optional music credit)
- **Pinned Comment Debate Trigger** (1 question to drive comments/rewatches)
- **Hashtags** (5–7 targeted tags including `#shorts`, topic tags, and movie title tag)
