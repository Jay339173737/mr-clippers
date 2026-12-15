---
name: youtube-short-commentary
description: >-
  Use this skill for two faceless YouTube Shorts commentary workflows: (1) Pre-production
  viral topic and format research—using live search_web trends to find high-performing
  commentary topics, hooks, Curiosity-Chain script skeletons (32M style), and varied clip
  shopping lists; and (2) Post-production auto-editing and rendering (including Auto-Inbox mode
  'edit commentary inbox')—transcribing or generating ElevenLabs Adam voiceovers, stripping
  dead air, mapping 2.0-2.5s non-repeating full-bleed clips with clean 1-word italic captions,
  loud instant-hit music (-19 LUFS), selective punchy SFX (-6 to -10 dB), stealth live-footage
  CTA endings, 5-frame visual QA, and copy-ready YouTube Shorts metadata.
---

# YouTube Short Commentary

End-to-end assistant for **faceless YouTube Shorts commentary** combining the **`iZsm7IaIlD8` (32.1M views) Curiosity-Chain script, smooth energetic audio, and clean visual variety** with a **Stealth Live-Footage CTA ending**.

---

## Choose Mode Based on User Request

- **Mode 1 — Topic & Format Research (Pre-Production):** User asks what topics/videos are good to post, wants commentary ideas in a niche, or asks how viral Shorts commentary videos are structured.
- **Mode 2 — Auto-Edit & Render (Post-Production):** User provides voiceover + source clips/screenshots (or says `"edit commentary inbox"`).

Never generate synthetic AI voiceover when the user supplies (or plans to supply) their own audio.

---

## Mode 1: Topic & Viral Format Research

1. Read [topic-research-playbook.md](./references/topic-research-playbook.md).
2. Run **3–5 `search_web` queries** using the **current year** and the user's niche. If unspecified, default to **`@instavidsW` simple real-life viral topics** (fascinating/clever animals, wholesome kindness, everyday heroes, weird nature facts, funny twists—avoid gaming or heavy news unless requested).
3. Score candidate stories on the **25-point Viral Commentary Rubric**; keep only **19+ / 25**.
4. Deliver **3–5 ranked Topic Briefs** using the template in [topic-research-playbook.md](./references/topic-research-playbook.md), including:
   - Viral score + live trend proof,
   - **3 hook options** (`<= 12 words` for `0–4s`),
   - **Curiosity-Chain script skeleton** (**30–55s**, `~80–140` words): `Hook Q1 → Mini-Answer 1 → Re-Hook Q2 → Mini-Answer 2 / Re-Hook Q3 → Funny/Cute Twist + Stealth Live Ending CTA`,
   - **Varied Asset Shopping List** (`5–10` distinct visual moments for `clips/` + optional `screenshots/` + `voiceover`) ready for `E:\Creatives\01_Inbox\Commentary_Shorts\<job-name>\`.

---

## Mode 2: Auto-Edit & Render (`1080×1920`)

### Auto-Inbox Mode (`edit commentary inbox`)

When the user says `"edit commentary inbox"`, `"check commentary inbox"`, or drops a folder into `E:\Creatives\01_Inbox\Commentary_Shorts\`:

1. Scan pending jobs:
   ```powershell
   python C:\Users\jayro\.gemini\config\skills\youtube-short-commentary\scripts\scan_commentary_inbox.py
   ```
   (Add `--include-done` if re-editing an already processed folder.)
2. Read `settings.txt`, optional `script.txt` / brief, and inspect `voiceovers`, `clips`, `screenshots`, `music_files`, `sfx_files`, and `watermarks`.
3. Run **Stages 0–2** first to transcribe/prepare the voiceover, inspect the source clip(s), and present the **Visual & Story Flow Plan** for user approval—then run **Stages 3–6**, outputting `E:\Creatives\04_Finished_Exports\Commentary_Shorts\<folder-name>\<folder-name>.mp4` + `post_captions.txt` and writing `<inbox-folder>\.done.json`.

### Stage 0: Asset & Brief Inventory

1. Verify at least one **user voiceover audio file** exists. If multiple numbered files exist in `voiceover\` (e.g., `1.mp3`, `2.mp3`, ...), sort naturally/numerically and concatenate them into `voiceover_raw.wav` before Stage 1.
   - **Optional ElevenLabs Auto-Voiceover:** Always prefer user-supplied audio in `voiceover\`. Only when `voiceover\` is empty and the user asks for TTS from `script.txt` (or an approved chat script), run [generate_voiceover.py](./scripts/generate_voiceover.py) (reads `ELEVENLABS_API_KEY` from Windows User env, defaults to `"Adam"` from [voice_config.json](./assets/voice_config.json)).
2. Check if any **campaign brief** rules apply (watermark file/placement, required hashtags, footage restrictions).

### Stage 1: Transcribe Voiceover & Auto-Tighten Pacing

```powershell
python C:\Users\jayro\.gemini\config\skills\youtube-short-commentary\scripts\transcribe_voiceover.py `
  "<path-to-voiceover>" `
  --out-dir "<work-dir>\vo" `
  --model base `
  --silence-dur 0.20 `
  --pad 0.04
```

(Pass `--no-trim` if `settings.txt` sets `trim_silences=false`.) Review `timeline_transcript.txt` and `timeline_words.json` to ensure smooth, active pacing (`0.2–0.35s` breaths, zero awkward stops).

### Stage 2: Plan Visual Beat Map & Get User Approval (Mandatory Gate)

Read [instavidsw-style-guide.md](./references/instavidsw-style-guide.md) (**default style**; only read [commentary-edit-style.md](./references/commentary-edit-style.md) if the user asks for `card` framing or screenshot popups) and map **`2.0–2.5s` non-repeating cuts** from `0.0` to `trimmed_duration`:
- **Inspect source video(s) first:** Extract preview frames / transcribe clips so every sentence pairs with fresh, matching footage and `focus_x` / `focus_y` keeps subjects centered. Avoid repeating the same shot back-to-back.
- **Full-bleed `fill` framing + `--grade punchy` by default:** `mode: "auto"` defaults to `fill` with `focus_x`, `focus_y`, `zoom`, and `zoom_in` / `punch_in` motion. Use `mode: "card"` only when requested.
- **Clean, minimal overlays:** Let the footage carry the eye—**`pointer` is optional** (use only for tiny hidden details or if requested). Use playful micro-labels (`?` or `*CRUNCH..` via `sound_label`) sparingly, and never add top watermarks, persistent banners, or green `tint` overlays unless asked.
- **Smooth energetic audio:** Keep narration steady and active (`--silence-dur 0.20 --pad 0.04`), background music loud & instant-hit (`--music-lufs -19`, leading silence auto-stripped, light `1.8:1` ducking), and selective punchy SFX (`-6` to `-10 dB` from `sfx_files` / `E:\Creatives\03_Asset_Library\Audio\Sound_Effects\Core_SFX\`) on key pivots/twists. If inserting a brief `1.5–3.0s` live-audio proof pause (`clip_audio_db: 0.0`), leave a **`0.25–0.40s` buffer** after the preceding word so no syllable clips.
- **Hard Retention Rule — Stealth Live-Footage CTA Ending:** **NEVER** use `motion: "freeze"`, `blur: true`, or a giant `subscribe_cta` bar at the end of a Short. Keep **live, moving footage with fresh cut(s)** right through the final CTA line and cut hard **`0.20–0.35s` after the last spoken word** for seamless looping. (`freeze + blur + subscribe_cta` is only allowed mid-video right before an unresolved reveal.)

**Mandatory Approval Gate (STOP before Stage 4 rendering):**
Present a clear, timestamped **Visual & Story Flow Plan** showing:
1. **Retention & Audio Check** (runtime `30–59s` Curiosity-Chain or `15–35s` punchy narration, live moving ending, hard cut `<= 0.35s` after last word, zero end freeze/blur, `-19 LUFS` instant-hit music).
2. Every `2.0–2.5s` beat's timestamps, voiceover line, non-repeating clip moment, optional overlays/SFX, and any live-audio pause.
3. Caption style (`curiosity` 1-word italic lower-center or `classic` yellow highlight) + **3 Hook Caption options**.
Wait for the user to say **"approve"** / **"go"** / request tweaks before running `render_commentary_short.py`.

### Stage 3: Generate Word-Synced Captions

```powershell
python C:\Users\jayro\.gemini\config\skills\youtube-short-commentary\scripts\generate_commentary_captions.py `
  --whisper-json "<work-dir>\vo\<vo_stem>_16k.json" `
  --cuts-json "<work-dir>\vo\suggested_cuts.json" `
  --preset curiosity `
  --uppercase `
  --output "<work-dir>\captions.ass"
```

Default `curiosity` preset: **1 word at a time**, bold italic white ALL-CAPS (`Poppins ExtraBold`, `68px`, `MarginV=620` ~68% down so faces stay clear, `Outline=4`, `Shadow=2`). Pass `--preset classic` for `2–3` word yellow-highlighted captions.

### Stage 4: Render `1080×1920` Commentary Short

```powershell
python C:\Users\jayro\.gemini\config\skills\youtube-short-commentary\scripts\render_commentary_short.py `
  --voiceover "<path-to-voiceover>" `
  --cuts-json "<work-dir>\vo\suggested_cuts.json" `
  --timeline-json "<work-dir>\timeline.json" `
  --overlays-json "<work-dir>\overlays.json" `
  --subtitles "<work-dir>\captions.ass" `
  --music-lufs -19 `
  --grade punchy `
  --verify-frames "<work-dir>\qa_frames" `
  --output "<output-dir>\<name>.mp4"
```

Pass `--music "<file>"` or `--no-music`, `--sfx-json "<work-dir>\sfx.json"`, and `--watermark "<file>"` if applicable.

### Stage 5: Visual & Audio QA Gate (Mandatory)

1. Inspect **all 5 QA PNGs** in `<work-dir>\qa_frames` via `read_file` to verify full-bleed subject framing, unobtrusive lower-center italic captions clear of faces, clean micro-overlays, and that **Frame 5 (`end - 0.5s`) shows live, sharp, moving footage** (never frozen/blurred or covered by an end-screen CTA bar).
2. Check the JSON QA summary printed by `render_commentary_short.py`: confirm `width == 1080`, `height == 1920`, and `av_sync_diff < 0.05`. Fix and re-render before delivery if any check fails.

### Stage 6: Deliver Copy-Ready Post Metadata

Save `<output-dir>\post_captions.txt` **AND** print directly in chat:
- **YouTube Shorts Title** (curiosity-question or short hook with emojis—never spoil the payoff)
- **3 Hook Caption Options** (scroll-stopping 1-liners)
- **Hook Description** (1–2 punchy lines + any brief credits)
- **Pinned Comment Debate Trigger** (1 question to boost comments/rewatches)
- **Hashtags** (3–5 targeted tags including `#shorts` + any brief-mandated tags)
