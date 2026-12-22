---
name: podcast-clipper
description: >-
  Use this skill when clipping or auto-editing long-form podcasts (such as 1-hour episodes)
  for YouTube Shorts or YouTube video clips. Supports Auto-Inbox mode ('clip inbox') for
  processing newly dropped podcast folders, Reference Clip Matching & Automatic Extraction
  (locating and extracting clean unedited raw segments from long-form source videos to match a
  short-form reference clip), ALWAYS asks which podcast brand profile to render for
  first (from gitignored local_brand.json) and checks for a campaign brief before editing,
  enforcing brand templates (Dark-Cinema Editorial vs. Red & Black Editorial Layout) and campaign
  compliance rules (watermarks, hashtags, no-AI-footage restrictions), then applies intelligent
  story-driven meaning-based cutting and non-linear narrative reconstruction (Hook -> Context ->
  Development -> Payoff) across ALL configured brands alongside live YouTube trend research,
  transcription, kinetic typography, and rendering to vertical Shorts or editable CapCut drafts.
---

# YouTube Podcast Clipper

End-to-end workflow for turning a raw long-form podcast into high-retention YouTube Shorts (and standalone YouTube clips) styled with **B-roll**, **minimal modern graphics**, and the **Dark-Cinema Editorial CapCut `1204`/`1202` format**, while strictly honoring any **campaign brief** rules.

---

## Workflow Overview

0. **Brand Selection & Campaign Brief Check (Mandatory First Step)** — Always ask which **podcast brand** from `local_brand.json` you are posting for first (unless explicitly specified), then ask if there is a campaign brief (or organic post) and lock in compliance rules before doing anything else.
1. **Live Trend & Niche Audit** — Check current YouTube Shorts & creator packaging trends for the episode's topic.
2. **Transcribe & Detect Silences** — Run [transcribe_podcast.py](./scripts/transcribe_podcast.py) to get word-timed Whisper transcripts and dead-air timestamps.
3. **Score Clips, Reconstruct Story & Write Editorial Hooks** — Apply [story-driven-editing.md](./references/story-driven-editing.md) (mandatory for **every brand**: meaning-based cutting, non-linear Connect-the-Dots narrative flow, `HOOK → CONTEXT → DEVELOPMENT → PAYOFF`) and the 25-point rubric in [trends-and-creator-playbooks.md](./references/trends-and-creator-playbooks.md), saving `<work-dir>\clip_0X_story_plan.md` before rendering.
4. **Plan Clean Framing, `text_stack` Typography & Subtle Audio** — Design crisp mixed-font stacked phrases (`render_text_stack.py`, `broll=off` by default unless explicitly requested), rock-solid speaker framing, and clean `-14 LUFS` voice + `-24 LUFS` music per [broll-and-minimal-graphics.md](./references/broll-and-minimal-graphics.md), honoring all campaign rules.
5. **Render Clips (or Clone CapCut Drafts)** — Render locked `1080×1920` base MP4s with [render_podcast_clip.py](./scripts/render_podcast_clip.py) then apply clean stacked typography via [render_text_stack.py](./scripts/render_text_stack.py) (or clone into `E:\CAPCUT_DRAFTS\CapCut Drafts\` per [capcut-preset-1204.md](./references/capcut-preset-1204.md)).
6. **Visual, Framing, Audio & Compliance QA Gate** — Inspect contact sheets via `read_file` to verify clean speaker centering, sharp legible mixed-font text stacks, zero logo leaks, A/V sync, and audio loudness before delivering.
7. **Generate Viral Portrait Thumbnails (`Topic + Face`, `1080×1920`)** — Generate a dark monochrome + emerald/red rim studio base via `image-generator` referencing [thumbnail_style_ref.jpg](./assets/thumbnail_style_ref.jpg) (zero text/logos) and composite inverted lowercase `Poppins ExtraBold` topic text per clip via [generate_thumbnail.py](./scripts/generate_thumbnail.py).
8. **Deliver Campaign-Compliant Hook, Post Captions & Pinned Comments** — After all clips pass Stage 6 QA and Stage 7 thumbnail QA, save `<output-dir>\post_captions.txt` AND print copy-ready Title + Hook Caption + CTA + Required Hashtags + Pinned Comment + thumbnail link directly in the final chat response.

---

## Two-Stage Workflow (Strict Override for ALL Brands)

Unless the user explicitly asks for full auto-editing, follow these two stages strictly across **all configured brands** (`@zaptousrey`, `@TheRedGrid`, etc.). **Always state which stage we are currently in** before acting, and **never mix Stage 1 and Stage 2**.

### Stage 1 — Raw Clip Extraction
When the user sends source videos:
- Find and extract the best standalone clips (original footage and audio preserved).
- **Preserve the original creator's onscreen hook text** — do not remove, rewrite, or replace it.
- Do **NOT** add brand overlays/branding yet.
- Do **NOT** add new captions or subtitles.
- Do **NOT** apply SEO yet.
- Deliver clean, raw, unedited clips for the user to edit.

### Stage 2 — User's Edited Clips
When the user returns finished, edited clips (cuts, B-roll, music/SFX, structure, editing, and transitions are already done):
- Do **NOT** re-edit footage or change cuts, B-roll, audio, transitions, or timing.
- **ONLY** perform:
  1. Add the selected brand's branding (e.g., Zaptousrey or The Red Grid).
  2. Apply the approved caption design (using **Poppins Bold** for Zaptousrey).
  3. Add or adjust onscreen text **only when approved by the user**.
  4. Prepare SEO: search-friendly title, description, relevant keywords, hashtags, and social media caption.

### Guardrails
- Always identify the current stage (`Stage 1` or `Stage 2`).
- Never mix Stage 1 and Stage 2.
- Never automatically replace the user's hooks with AI-generated hooks.
- If anything is unclear, ask before changing it.
- After editing any files, list all modified files.
- **Do not commit changes automatically.**

---

## Auto-Inbox Mode (`clip inbox`)

When the user says `"clip inbox"`, `"check for new podcasts"`, or drops a folder into `E:\Creatives\01_Inbox\Podcast_Shorts\`:

1. Run the Inbox scanner (add `--include-done` if the user asks for more clips from an already-processed podcast):
   ```powershell
   python C:\Users\jayro\.gemini\config\skills\podcast-clipper\scripts\scan_inbox.py
   ```
2. For each pending job folder returned:
    - Auto-detect the video file, `settings.txt` (`brand`, `clips`, `platform`, `style`, `camera`, `crop_x`/`y`, `safe_left`/`right`, `broll`, `transitions`, `sfx`, `music`, `music_lufs`, `captions`, `profile`), campaign brief (`briefs`), and `watermark` image.
   - **Stage 0A Brand Selection (Always Ask First):** Unless `brand=<slug>` was explicitly set in `settings.txt` (default `brand=ask`) or specified in the user's prompt, list the `available_brands` from `scan_inbox.py` / `local_brand.json` (showing each brand's name and handle) and **ask the user which brand to render for** before starting edits.
   - **Stage 0B Compliance Auto-Check:** If a brief file is present, read it and lock in all campaign rules automatically (pause only if the brief mandates a watermark that is missing from the folder). If **no** brief file is present in the folder, ask once (together with Stage 0A): *"No campaign brief found in `<folder>` — is this an organic post, or do you have a brief to attach?"* before rendering.
   - Run **Stages 1–8** automatically using `--brand <selected-brand-id>`, outputting finished Shorts + `thumbnails\clip_0X_thumb.png` + `post_captions.txt` into `E:\Creatives\04_Finished_Exports\Podcast_Shorts\AI_Editor_Ready_to_Post\<output_subdir>\<folder-name>\` (when `output_subdir` is configured on the selected brand, keeping brands cleanly separated) and writing `<inbox-folder>\.done.json` with the rendered clip timestamps (so future *"5 more clips"* requests never repeat timestamps).
   - Print all Stage 8 copy-ready Titles, Hook Captions, Credits/CTAs, Required Hashtags, Pinned Comments, and the Ready-to-Post summary block (including the thumbnails) directly in chat.

---

## Reference Clip Matching & Automatic Extraction

When the user provides a **short-form reference clip** alongside its **long-form source video(s)** and asks to locate and extract the matching original segment (do **not** recreate the reference edit—deliver clean, unedited raw footage):

**Core Rule:** `REFERENCE CLIP → ANALYZE → FIND IN ORIGINAL VIDEO → VERIFY → EXTRACT EXACT FOOTAGE → DELIVER RAW CLIP`

1. **Analyze the Reference Clip:**
   - Transcribe the entire reference clip (`word_timestamps=True`) and inspect its frames/audio.
   - **Preserve the exact original onscreen hook text:** Inspect the opening frame(s) of the reference clip (before any temporary download is deleted) and record its **exact verbatim onscreen hook text** (do not rewrite, paraphrase, replace, or invent an AI hook). If no onscreen hook text is visible, note `None visible`.
   - Identify exact spoken words, speaker/conversation context, beginning and ending dialogue, sentence sequence, and any jump cuts that combine separate parts of the original video.
2. **Find the Match in the Source Video (Reuse Saved Transcripts):**
   - **Never re-transcribe** a source video if a saved transcript (`transcript.txt`, `transcript.srt`, `*_whisper.json`, or `transcript\transcript_segments.txt`) already exists—load and search it directly.
   - Account for mid-sentence starts/ends, removed pauses, jump cuts, deleted words, and minor audio/playback speed differences.
   - If multiple source videos could match, **ask the user** before extracting.
3. **Identify Exact Timestamps:**
   - Determine exact `HH:MM:SS.mmm` source start & end timestamps, first spoken word, last spoken word, and total extracted duration—verified against the original footage (never estimated from the reference clip's duration).
4. **Extract Clean, Unedited Source Footage:**
   - Run [match_reference_clip.py](./scripts/match_reference_clip.py) (or equivalent `ffmpeg` extraction) into `<source-dir>\clips\`:
     ```powershell
     python C:\Users\jayro\.gemini\config\skills\podcast-clipper\scripts\match_reference_clip.py `
       --reference "<path-to-reference-clip.mp4>" `
       --source "<path-to-source-or-folder>" `
       --transcribe-missing
     ```
     *(If the user provides a video link instead of a local file, pass `--reference-url "<url>"`—see Temporary Reference Video Download & Cleanup below.)*
   - Preserve original resolution, frame rate, and original speaker audio. **Do NOT** add music, B-roll, subtitles, transitions, color grading, or visual effects.
   - If the reference combines multiple separate sections from different parts of the source video, identify and extract **each matching section separately** (never pretend they are one continuous segment).
   - Never edit the original source file and never overwrite existing clips (auto-version `_v02`, etc.).
5. **Verify Before Delivering:**
   - Compare the extracted clip against the reference: confirm matching dialogue, clean beginning/ending with no cut-off words or unintended footage, and correct source video. If an exact match cannot be confirmed, report the closest match and explain the uncertainty—**never fabricate a match**.
6. **Required Output Format (per matched clip):**
   - **Reference Clip:** `<reference filename or URL>`
   - **Original Onscreen Hook Text:** `<exact verbatim hook text from the reference clip's opening frame(s), unaltered — or "None visible">`
   - **Source Video:** `<original filename>`
   - **Match Information:**
     - Original start: `HH:MM:SS.mmm`
     - Original end: `HH:MM:SS.mmm`
     - Duration: `XX seconds`
     - Matching confidence: `XX%`
   - **Extracted File:** `<clean original footage path>`
   - **Verification:** Brief explanation of why this is the correct match (dialogue, context, any jump cuts/split segments).

### Temporary Reference Video Download & Cleanup (Link Provided)
**Core Rule:** `DOWNLOAD REFERENCE → ANALYZE → MATCH ORIGINAL FOOTAGE → EXTRACT → VERIFY → DELIVER → DELETE TEMPORARY REFERENCE`

When the user provides a **video link** specifically for Reference Clip Matching:
1. **Download to Temp Folder:** Download the reference video via `--reference-url "<url>"` (using `yt-dlp` into an isolated temporary working folder) without modifying or editing it.
2. **Match, Record Hook & Extract:** Analyze the downloaded reference, **record its exact verbatim onscreen hook text from the opening frame(s)** before cleanup, match against the original source video, extract the clean unedited footage, and deliver it with the preserved hook text in the report.
3. **Delete Temporary Reference After Delivery:** Once the extracted clip is verified and delivered, **delete** the downloaded reference video and any temporary audio/processing files created specifically for reference analysis. **Never** delete original source videos, extracted clips, reusable transcripts, permanent project files, or any files that existed before the task.
4. **Cleanup Verification:** Confirm that the extracted clip exists, confirm that the temporary reference download has been deleted, and report the cleanup status (`extracted_clips_verified`, `temp_reference_deleted`).

### Scope Restriction — Reference Clip Matching Only
- The temporary download and deletion workflow applies **ONLY** when the user explicitly provides a reference video link for Reference Clip Matching.
- **Never** apply reference-video download or deletion rules to normal clipping, podcast analysis, B-roll selection, or other editing tasks—preserve all source videos, transcripts, and completed clips.

---

## Creative Controls (`settings.txt` & Prompt Overrides)

Specify any of these controls in `<inbox-folder>\settings.txt` or in chat to steer style, camera framing, B-roll density, transitions, and sound without guesswork:

| Control | Options *(Default in Bold)* | CLI / Effect |
| --- | --- | --- |
| `brand` | **`ask`**, `<brand-id>` from `local_brand.json` | `--brand` on `render_podcast_clip.py` & `generate_thumbnail.py` (sets handle, avatar, template, thumbnail grade, and output folder) |
| `style` | **`text_stack`**, `dark_cinema`, `kinetic_editorial`, `campaign_strict` | Speaker-first Pinterest mixed-font text stacking (`render_text_stack.py`) vs. opt-in Garamond wall overlays / Premiere dark-grid plates |
| `camera` | `locked`, `slow_push`, **`punch_cuts`**, **`multi_cam`**, `track_face` | `render_podcast_clip.py --camera-mode`. Use **`multi_cam`** on any multi-angle podcast so every shot snaps cleanly onto the visible speaker with **zero empty-wall frames**; use `punch_cuts`/`slow_push` on single-cam tripod podcasts; `track_face` *only* if speaker walks |
| `crop_x` / `crop_y` | **`auto`** (`0.50`..`0.65`) / **`0.48`** | `--crop-x` / `--crop-y` focal anchor measured from 1 raw source frame |
| `safe_left` / `safe_right` | **`0.0`** / **`1.0`** | `--safe-left` / `--safe-right` margin clamp (e.g., `safe_left=0.22` trims out corner studio logos) |
| `broll` | **`off`**, `minimal`, `auto` | Stay cleanly on speaker by default (`off`); add external/custom B-roll ONLY when explicitly requested |
| `transitions` | **`hard_cut`**, `subtle`, `mixed` | Clean cuts & motivated lens punch-ins on speaker; zero repetitive elevator wipes |
| `sfx` | **`subtle`**, `cinematic`, `off` | `subtle`: clean `-14 LUFS` voice + `-24 LUFS` ducked music + optional whisper `52 Hz` sub-breaths on hero words (`cinematic` = full opt-in B-roll SFX) |
| `music_lufs` | `-20`..`-30` (**`-24`**) | Music bed target loudness (`--no-music` or `music=off` disables) |
| `captions` | **`text_stack`**, `invert`, `off` | Mixed-font stacked lockups replace bottom captions (`invert` = standalone ASS captions) |
| `profile` | **`on`**, `off` | Top avatar + local handle + verified badge (`off` adds `--no-profile`) |

---

## Stage 0: Brand Selection & Campaign Brief Check (Mandatory First Step)

### Stage 0A — Always Ask Which Brand First
Every time this skill is triggered—even if you are only clipping one episode—read gitignored `local_brand.json` (or `scan_inbox.py`'s `available_brands`) and **ask the user first which brand they are posting for** (unless they already named the brand in their request or locked `brand=<slug>` in `settings.txt`):
> *"Which podcast brand are we creating this for?"* *(List every configured brand name & handle from `local_brand.json`.)*

Lock in the selected brand's `--brand <brand-id>` (which automatically sets its handle, avatar, visual template such as `dark_cinema` vs. `red_editorial`, thumbnail grade, and `Ready_to_Post\<output_subdir>` folder so brands never get mixed up).

### Stage 0B — Campaign Brief Check
Before researching, transcribing, or planning edits, **also ask the user**:
> *"Do you have a campaign brief (PDF, text, or payout rules) for this podcast, or is it an organic post?"*

When a campaign brief is provided, extract and lock in a **Campaign Compliance Checklist**:
- **Target platform(s)** (`YouTube`, `Instagram`, `TikTok`) and exact platform-specific watermark file(s).
- **Watermark placement & duration rule** (e.g., visible **100% of clip duration** and placed **away from corners**).
- **Footage restrictions** (e.g., *"Use real campaign footage"* / *"No AI-generated footage"* → strictly disable `image-generator` B-roll).
- **Required post caption elements** (exact hashtags, host/channel credit, and platform CTAs such as telling YouTube Shorts viewers to watch the full episode on the host's channel).
- **Payout / KPI thresholds** (e.g., engagement rate `(likes + comments) ÷ views ≥ 0.8%`, country filters, minimum views).

**Hard Stop:** Never start rendering campaign clips until required platform watermark assets (when mandated by the brief) are downloaded and verified on disk.

### Stage 0C — B-Roll Selection (Ask Me First) & Creative Control (Mandatory)
**Core Rule: `ASK FIRST → WAIT FOR USER'S B-ROLL SELECTION → THEN EDIT.`**

1. **Before Editing or Selecting B-Roll, Inspect & Ask First:** Whenever the user provides raw clips for editing (unless `broll=off` or blocked by a campaign brief's "real campaign footage only" rule), **DO NOT immediately select or insert B-roll** and **never assume which B-roll category the user wants**—even if another category seems more suitable. First inspect the available folders/categories inside `E:\Creatives\03_Asset_Library\B_Roll\`, show them to the user, and ask:
   > *"Which B-roll style or category would you like me to use for this edit?"* *(or if they prefer clean speaker-only)*
2. **After the User Chooses:**
   - **Use the selected category as the primary source:** Browse that chosen folder to find footage matching the speaker's actual message and emotion (never pull from other categories unless the user explicitly approves it).
   - **Multiple Relevant B-Roll Shots & Zero Repeats:** Plan multiple distinct, varied B-roll cutaways when appropriate across the dialogue while strictly honoring campaign brief limits (e.g., max 1 B-roll per 7 seconds, speaker ≥ 50% on screen, calm/respectful tone), avoiding unnecessary repeats, and **keeping original podcast footage** whenever the speaker's facial expressions, gestures, or delivery are stronger than a cutaway.
   - **B-Roll Timeline Preview — STOP & Wait for Approval:** Before downloading or inserting B-roll (unless the user explicitly tells you to auto-pick), present a complete **B-Roll Timeline** specifying `Exact timestamp`, `Duration`, `Exact spoken sentence`, `Suggested B-roll footage & category`, `Why the visual fits`, and `Transition back to original footage` (plus which moments stay 100% on the speaker), then **STOP and wait for user approval**.
3. **Creative Control Gate:** Before applying camera auto-angle (`multi_cam`), AI reframing, dynamic zooms (`punch_cuts`/`slow_push`), or other visual enhancements, **ask for the user's permission separately**. Never add or replace music without explicit permission.

### Stage 0D — Flexible Two-Stage Editing Workflow (Mandatory Ask Before Starting)
**ALWAYS ask the user which workflow they want BEFORE processing or editing anything** (never assume a previous choice applies permanently, and never combine both options unless explicitly requested):

- **OPTION A — RAW CLIPS ONLY (User handles the editing):**
  - Find and rank the best potential clips (`Rank`, `Clip title`, `Source video`, `Exact timestamp`, `Actual verbatim transcript`, `Why it works`, `Estimated duration`, `Quality score /10` — zero fabricated dialogue/timestamps) and **STOP** for user selection.
  - Extract and deliver **ONLY** the selected raw clips preserving **100% original video quality and original speaker audio**.
  - Do **NOT** add captions, subtitles, B-roll, transitions, effects, music, sound effects, automatic zooming, or face tracking. (The user may send edited videos back later for visual enhancement.)
- **OPTION B — COMPLETE EDITING (AI handles everything):**
  - Full end-to-end pipeline following all established quality standards: strict `25–35s` pacing (unless longer approved), strong word selection & natural storytelling, B-roll selection preview & approval gate (when B-roll is enabled), synchronized safe-frame red-only kinetic captions (`SAFE_PAD_X = 72px`, `#D9382E` only, zero yellow), universal active-speaker face tracking & reframing, `-14 LUFS` dialogue + mood-matched music, full-video start-to-end QC, unique portrait thumbnails, and campaign-compliant post captions.
  - *(If the user explicitly requests an editable CapCut project alongside or instead of MP4s, follow [capcut-preset-1204.md](./references/capcut-preset-1204.md).)*

Do **NOT** start cutting, extracting, or rendering until the user answers which option they want.

### Stage 0E — Strict Editing Scope: Captions & Branding Only (User-Edited Clips)
When the user provides **already-edited clips** (cuts, B-roll, music/audio, transitions, and creative direction are already done by the user):
- **Core Rule:** `THE USER HANDLES THE VIDEO EDITING. YOU ONLY HANDLE CAPTIONS, SUBTITLES, AND BRANDING.`
- **Mandatory Question Before Editing:**
  > *"Do you want me to create the on-screen hook captions, or will you provide your own?"*
  - If the user says create them, generate hooks matching the dialogue and brand; if the user provides hooks, use their **exact wording**. Spoken subtitles can be handled automatically.
- **Allowed Scope ONLY:**
  1. Synchronized subtitles (`apply_editorial_overlay.py` for the **Mysterious B&W Profile + `dominating_hook` / `dominating_center` + `Coolvetica Rg`** format: pure `#000000` canvas, `148×148` circular B&W marble avatar `zaptousrey_bw_avatar.png`, `Roboto Bold 52px` display name, vector 8-lobe `bw_verified` `#FFFFFF` seal with **black** checkmark, `Roboto Regular 38px` `@handle`, `•••` dots, bold `Poppins-Bold.ttf` onscreen hook caption with `#FFFFFF` text + `#FFE81F` yellow accent trigger words (`dominating_hook` 2-line left-aligned or `dominating_center` 1-line centered Title Case via `--highlight-words`), `1080×863` `5:4` video window at `y=613..1476`, and centered `Coolvetica` `75px` clean white spoken captions with `0px` hard stroke + soft black shadow; or `build_kinetic_stacks.py` + `render_text_stack.py` when kinetic stacks are requested).
  2. Approved on-screen hook copy (exact wording supplied by user; key trigger words highlighted in `#FFE81F` via `--highlight-words`, `#Hashtags` auto-tinted).
  3. Existing brand identity (`--brand <selected-brand-id>` display name/handle/avatar/canvas).
  4. Consistent typography, caption positioning, and 1-frame hard-cut caption timing.
  5. **Portrait Thumbnail (Mandatory Every Time):** Always run **Stage 7** (`generate_thumbnail.py --brand <selected-brand-id>`) and deliver `<output-dir>\thumbnails\<clip-name>_thumb.png` alongside every rendered clip (including Stage 2 / Stage 0E user-edited clips) unless the user explicitly asks to skip thumbnails.
- **Strict Restrictions (Zero Extra Edits):**
  - Do **NOT** add or search B-roll.
  - Do **NOT** add music or sound effects (`--no-music`, `--no-sub-breaths`, and remux the original audio stream untouched via `-map 0:v:0 -map 1:a:0 -c:v copy -c:a copy`).
  - Do **NOT** change video cuts or timing.
  - Do **NOT** add camera angles, tracking, or AI reframing — use **`--camera-mode locked --crop-x 0.50`** (never `multi_cam`, `punch_cuts`, `slow_push`, or `track_face` unless the user explicitly asks).
  - Do **NOT** add transitions, film grade, grain/dust, or extra visual effects (`--no-grade --no-texture` on `render_text_stack.py`).
  - If any change outside captions, subtitles, and branding seems necessary, **ask the user first**.

---

## Stage 1: Live Trend & Niche Audit

Before selecting timestamps, read [trends-and-creator-playbooks.md](./references/trends-and-creator-playbooks.md) and run `search_web` for the episode's specific niche and current year. Identify:
- Which **hook angle** is outperforming right now (contrarian truth, confession, data paradox, tactical framework).
- Which **creator archetype** fits best (*Dan Koe* minimalist, *DOAC* high-tension, *Modern Wisdom* curiosity gap, *Alex Hormozi* value-dense, *Ali Abdaal* clean educational, or *Vox/Johnny Harris* documentary B-roll).

---

## Stage 2: Transcribe Once, Save Once & Reuse Every Time (Transcription Memory System)

**Core Rule: TRANSCRIBE ONCE. SAVE ONCE. REUSE EVERY TIME.**

1. **Always Check for an Existing Full Transcript First:** Before running Whisper, check the source video's folder (e.g., `<source-dir>\transcript.txt`, `<source-dir>\transcript.srt`, or `<source-dir>\transcript\transcript_segments.txt`) to see if a complete transcript already exists for that source video.
   - **If a complete transcript exists:** **DO NOT transcribe again.** Read and search the saved `transcript.txt` / `transcript.srt` directly to find new moments and timestamps. Only inspect the video when needed to verify visuals, framing, audio, or exact cut points.
   - **Only transcribe again if:** the source video is different, the existing transcript is missing/corrupted/incomplete, or the user explicitly requests a fresh transcription.
2. **First-Time Full Transcription & File Organization:** When a source video has no full transcript yet, transcribe the entire video **once** and save the complete timestamped transcript right alongside the source video:
   - `<source-dir>\source.mp4`
   - `<source-dir>\transcript.txt` (human-readable timestamped segments)
   - `<source-dir>\transcript.srt` (SRT subtitle format with exact timestamps)
   - `<source-dir>\clips\` (extracted clips)

Run a **one-time full transcription** (preferring `faster-whisper` with `base.en`, `compute_type="int8"`, `vad_filter=True` on CPU — ~10× faster than FP32 `openai-whisper` — or `transcribe_podcast.py` when silence JSON is also needed), then save `transcript.txt` and `transcript.srt` directly into `<source-dir>\`:

```powershell
python C:\Users\jayro\.gemini\config\skills\podcast-clipper\scripts\transcribe_podcast.py `
  "<source-dir>\source.mp4" `
  --out-dir "<source-dir>\transcript" `
  --model base > "<source-dir>\transcript\whisper.log" 2>&1
```

Use `--model small` or `turbo` if speech is fast or accented. Review only the compact `transcript.txt` / `transcript_segments.txt` and `silences.json` to locate strong moments and exact cut points (never dump the full word-timestamp JSON into chat; pass its file path directly to `generate_ass_captions.py`).

---

## Stage 3: Audience-Friendly Clip Selection, Story Reconstruction & Editorial Hooks

Read [story-driven-editing.md](./references/story-driven-editing.md) and apply both **Audience-Friendly Clip Selection** and **Intelligent Story-Driven Video Editing** universally to **every speaker, podcast, and configured brand**.

### Audience-Friendly Clip Selection (Prioritize Understandable & Engaging Moments)
Select moments an **ordinary viewer scrolling TikTok, Instagram Reels, or YouTube Shorts** can immediately understand and enjoy without knowing the full podcast conversation—never pick a clip just because the speaker sounds intelligent or uses impressive vocabulary.

- **Prioritize:** Relatable everyday statements, interesting opinions, natural humor/funny moments, simple meaningful life lessons, controversial takes (kept in context), motivational moments, engaging lifestyle/wealth stories, surprising revelations, honest emotional moments, and bold memorable statements.
- **Easy-to-Understand Test (Mandatory):** Can someone understand it without watching the full podcast? Is the main point immediately clear? Would an average viewer stop scrolling, watch to the end, and comment/share? **Avoid** complicated/technical jargon without context, incomplete thoughts, inside jokes, long windups, or impressive-sounding fluff.
- **Don't Force Virality:** Never invent hooks, exaggerate claims, or misrepresent the speaker—select based on actual spoken value.
- **7-Factor Audience Ranking:** Rank candidates by: (1) Audience relatability, (2) Immediate understanding, (3) Hook strength, (4) Entertainment value, (5) Emotional impact, (6) Shareability/discussion potential, and (7) Story completeness.
- **Required Candidate Output Fields:** For every shortlisted clip, provide: `Clip title`, `Exact start & end timestamps`, `Original verbatim dialogue`, `Suggested opening hook`, `Why ordinary viewers would enjoy it`, `Target audience`, `Audience appeal rating (1–10)`, and `Suggested "me and bro" on-screen caption` (when appropriate).

### Story Reconstruction & Pacing Rules
From `transcript.txt` / `transcript_segments.txt` and `silences.json`, enforce **Quality Over Quantity**:
- **Strict 30-Second Duration (`25–35s`):** Target **25–35 seconds** (~30s) for every Short. **Never exceed 35 seconds without explicit user approval**, and never pad weak dialogue just to reach 30s. Reject any candidate that takes too long to reach the point, relies on filler/effects, or lacks a complete payoff.
- **4-Beat 30s Pacing (`0–3s / 3–15s / 15–27s / 27–30s`):** Whenever natural, build **HOOK (`0–3s`) → DEVELOPMENT (`3–15s`) → PAYOFF (`15–27s`) → ENDING (`27–30s`)**. Cut filler, repetition, stutters, slow intros, and dead air—rearranging non-linear segments via `--cuts-json` only when it strengthens the natural story without distorting original meaning or creating jarring audio jumps.
- **Keep Natural Human Cadence:** Preserve crisp `0.1s` micro-breaths and genuine emotional pauses; never rewrite or invent spoken words.
- **10-Point Quality Score & Story Edit Plan (`<work-dir>\clip_0X_story_plan.md`):** Before rendering, score every candidate **`/10`** and document **A. Final Story**, **B. Editing Timeline**, **C. Editing Reason**, **D. Emotional Direction**, and **E. Final Quality Check**. Only recommend/render high-scoring clips.
- Write a crisp **2-line hook** (`~45–65 chars` total) that opens a curiosity loop without spoiling the payoff.
- **Campaign KPI weighting:** When a brief sets an engagement-rate minimum (e.g., `≥ 0.8%` likes + comments), prioritize polarizing/contrarian claims, relatable confessions, and save-worthy frameworks that spark discussion.

---

## Stage 4: Plan Fast Word-Synced Text Stacking, Analog Textures & Camera

Read [broll-and-minimal-graphics.md](./references/broll-and-minimal-graphics.md) and apply the clean **Fast Kinetic `text_stack` + Analog Texture format** by default while keeping the **brand header locked** (circular avatar, local channel handle from gitignored `local_brand.json` / `PODCAST_CLIPPER_HANDLE` / `--handle`, blue verified badge, `TikTok-Display-Medium.ttf` 2-line hook, pure black `#000000` canvas, and rounded video window):
- **Design Restraint (Zero "AI Slop"):** Do **NOT** generate AI illustrations, vector icons, slot machines, floating coin particles, or sci-fi HUD boxes. Rely on **rapid word-by-word kinetic typography** (`~2.8–3.2` pops/sec), `12 fps` 35mm emulsion grain + `10 fps` subtle perimeter film dust across A-roll, **`1–2` matte off-white `#ECECE6` cotton rag paper typography plates** (`1.5–2.2s` each), and optional **`1–2` ultra-short (`1.8–2.2s`) logo-free real stock B-roll cuts** wrapped in `10 fps` paper grit/relief.
- **Fast Word-Synced Kinetic Captions (`clip_0X_stacks.json` via [build_kinetic_stacks.py](./scripts/build_kinetic_stacks.py)):**
  - Generate zero-drop word-level timings directly from `.ass` or Whisper JSON so every word enters cleanly on its spoken millisecond via a `0.12s` optical blur-deblur (`8px → 0px` + `0% → 100%` opacity, subtle `3px` vertical settle—zero scale-bounce overshoot and zero `>0.75s` frozen gaps).
  - **2.1× Hierarchy, Safe-Frame Auto-Fit & Red-Only Accents:** Center balanced multi-line stacks (`align: center`) with `Poppins-Medium` (`40px`) connectors around bold `Poppins-ExtraBold` (`96–112px`) hero words (zero boxes, zero strokes, soft dark shadow on footage, crisp `#141518` ink on `#ECECE6` cotton rag plates). **NO yellow/gold color in subtitles — use crimson red (`#D9382E`) as the ONLY color accent** (reserved for `≤ 5%` of emphasis words). `render_text_stack.py` enforces `SAFE_PAD_X = 72px` (`SAFE_MAX_W = 836px` inside the `980×1000` window), automatically wrapping overflowing rows into balanced centered lines and auto-scaling long words so zero text ever touches or clips the frame edges.
  - Anchor lockups at chest/mic height (`--anchor-y 675`) on footage and optical center (`y ≈ 495`) on paper plates.
- **Universal Face Tracking, Auto-Reframing & Camera Framing (Applies to ALL Videos & Speakers):**
  - **Inspect raw `16:9` source frames across multiple timestamps first** to check single-cam vs. multi-cam angles and measure `--crop-x` / `--safe-left` / `--safe-right`.
  - **Accurate Active-Speaker Framing:** Track the active speaker's face consistently with natural headroom (never cutting off heads/chins, never locking onto background people, zero sudden jumps/shaking, zero excessive zoom). On ANY multi-angle podcast, use `--camera-mode multi_cam` so every shot snaps cleanly onto the active speaker with **zero empty-wall frames**.
  - **Fix Tracking Glitches Manually:** Never blindly trust automatic tracking. If any frame loses the speaker, drifts, or mis-crops, inspect the affected frames and correct the crop/shot position manually before final delivery.
- **Audio & Music Policy — NEVER Add or Modify Music Without Permission ("MY AUDIO, MY DECISION"):**
  - **Check Before Adding Music:** Always inspect the source video first to check whether background music already exists. If music is already present, **KEEP IT** — never add another soundtrack, and never replace, remove, remix, or modify existing music.
  - **ASK FIRST:** Never add music, sound effects, sub-breaths, or alter audio volume/timing/speed without explicit user permission. If you think a clip needs music, ask first (e.g., *"I noticed this video already has music / has no music — do you want me to keep the original audio untouched, replace it, or add something else?"*) and wait for the answer.
  - **Preserve Existing Audio:** When an audio change is not explicitly requested, pass `--no-music` and `--no-sub-breaths` (or copy the original audio stream untouched).
  - *(Only when the user explicitly requests adding music: normalize speech to `-14 LUFS`, ensure music starts cleanly at `0:00` ducked to `-24 LUFS`, and vary mood-matched tracks from `E:\Creatives\03_Asset_Library\Audio\Music\Podcast\`.)*

### Curse Word Censoring & Beep Sound Effects (When Censoring Is Requested or Required)
When censoring explicit or inappropriate curse words across a clip or episode, run [censor_profanity.py](./scripts/censor_profanity.py) and enforce all five standards:
1. **Detect Curse Words Accurately:** Review the full audio / word-timed Whisper JSON (`--detect-only` first), including partially spoken or clearly recognizable curse words (`f**k`, `sh*t`, etc.). **Never** censor normal words just because they sound similar to curse words.
2. **Precise Beep Timing:** Place the beep strictly over the spoken curse word (`--pad-ms 25`, `--fade-ms 8`) — start when the curse word begins and end when it finishes so the original word is masked without bleeding into adjacent words or sentences.
3. **Clean Sound Design:** Use a clean, consistent `1000 Hz` sine censor beep (`--beep-freq 1000 --beep-db -16`) loud enough to mask the word cleanly without overpowering the mix or adding unnecessary effects.
4. **Subtitle Synchronization:** Export censored word timestamps (`--out-json` / `--out-srt`) and replace censored words in all on-screen captions/subtitles with `****` (`--sub-style stars`) or `[BEEP]` (`--sub-style beep`). **Never** display the full curse word in subtitles if its audio has been censored.
5. **Final Audio Review:** Listen/inspect through the entire rendered video to confirm every intended curse word is covered and no beep clips the speaker's next words, music, or important SFX.

```powershell
# 1. Inspect detected curse words before rendering
python C:\Users\jayro\.gemini\config\skills\podcast-clipper\scripts\censor_profanity.py `
  --whisper-json "<work-dir>\clip_01_whisper.json" --detect-only

# 2. Censor audio + export synced censored JSON/SRT (then feed --out-json into captions)
python C:\Users\jayro\.gemini\config\skills\podcast-clipper\scripts\censor_profanity.py `
  --input "<work-dir>\clip_01_raw.mp4" `
  --whisper-json "<work-dir>\clip_01_whisper.json" `
  --sub-style stars `
  --output "<work-dir>\clip_01_censored.mp4" `
  --out-json "<work-dir>\clip_01_whisper_censored.json" `
  --out-srt "<work-dir>\clip_01_censored.srt"
```

---

## Stage 5: Render Clips (`text_stack` Default Format)

First render the clean captionless base MP4 via [render_podcast_clip.py](./scripts/render_podcast_clip.py) passing `--brand <selected-brand-id>` (which auto-loads handle, avatar, badge/anchor style, hook style, and frame template from gitignored `local_brand.json`; add `--no-profile` only when asked, and omit `--watermark` when a campaign brief bans logos; pass `--broll-json` only if explicitly including 1–2 short logo-free real stock B-roll cuts):

```powershell
python C:\Users\jayro\.gemini\config\skills\podcast-clipper\scripts\render_podcast_clip.py `
  --brand <selected-brand-id> `
  --input "<path-to-podcast.mp4>" `
  --cuts-json "<work-dir>\clip_01_cuts.json" `
  --hook "line one hook here\nline two hook here" `
  --beats-json "<work-dir>\clip_01_beats.json" `
  --camera-mode punch_cuts `
  --crop-x 0.50 `
  --safe-left 0.0 `
  --music "<selected-music-track>" `
  --music-lufs -24.0 `
  --watermark "<path-to-platform-watermark.png>" `
  --watermark-pos top_center `
  --watermark-width 235 `
  --watermark-opacity 0.96 `
  --output "<work-dir>\clip_01_clean_base.mp4"
```

Next generate a word-synced kinetic plan via [build_kinetic_stacks.py](./scripts/build_kinetic_stacks.py) (verifying `0 dropped words`, passing `--heroes "word1,word2,..."` and tagging key emphasis words with `"style": "red"` in `clip_0X_stacks.json` so crimson red `#D9382E` highlights render cleanly) and composite the fast kinetic typography + `10–12 fps` analog paper/film textures via [render_text_stack.py](./scripts/render_text_stack.py) (pass `--accent-color "#D9382E"`, add `--no-sub-breaths` when preserving untouched original audio, and pass `--watermark` + `--watermark-dark` whenever light `offwhite_paper` plates are used on a watermarked campaign):

```powershell
python C:\Users\jayro\.gemini\config\skills\podcast-clipper\scripts\build_kinetic_stacks.py `
  --whisper-json "<work-dir>\clip_01_whisper.json" `
  --heroes "word1,word2,word3" `
  --plates "8.40-10.35:offwhite_paper" `
  --output "<work-dir>\clip_01_stacks.json"

python C:\Users\jayro\.gemini\config\skills\podcast-clipper\scripts\render_text_stack.py `
  --input "<work-dir>\clip_01_clean_base.mp4" `
  --stacks-json "<work-dir>\clip_01_stacks.json" `
  --accent-color "#D9382E" `
  --no-sub-breaths `
  --output "<output-dir>\clip_01.mp4"
```

*(When preserving untouched original audio/music from a user-edited clip, remux the final video with `-map 0:v:0 -map 1:a:0 -c:v copy -c:a copy` directly from the source clip so original volume, timing, and music remain 100% bit-for-bit untouched.)*

*(Opt-in fallback: if the user explicitly requests standalone ASS invert captions or Garamond wall overlays instead of `text_stack`, run `generate_ass_captions.py --style invert` + `--subtitles` on `render_podcast_clip.py`, then optionally pass through `render_cinematic_editorial.py`.)*

- Always write a matching `<work-dir>\post_captions.txt` containing ready-to-paste captions and pinned comments per clip/platform with all **required hashtags, channel credits, and episode watch-full CTAs** from Stage 0.
- If the user wants **editable CapCut drafts** instead of (or alongside) rendered MP4s, follow [capcut-preset-1204.md](./references/capcut-preset-1204.md). Never overwrite `1204` or `1202`.

---

## Stage 6: Full-Video Quality Control & Verification Gate (Required)

**Core Rule: Automation assists the editor—it never replaces quality control.** Before presenting any finished clip to the user, inspect the **entire rendered video from beginning to end**:
1. Extract a dense start-to-end **tiled contact sheet PNG per clip** (e.g., `fps=1/2.5,scale=270:480,tile=4x3` covering the full duration from `0:00` to the final second) and inspect it via `read_file` to verify:
   - **Face Tracking & Framing:** Active speaker's face stays centered with natural headroom throughout; zero lost-face frames, zero sudden frame jumps, zero cropped heads/chins, zero black/frozen/duplicated frames, zero empty-wall frames, and zero corner source logo leaks.
   - **Header & Brand Polish:** Circular avatar, channel handle, and verified badge/anchor align cleanly with zero artifacts; 2-line hook uses `TikTokSans-Medium.ttf` (`x=88`, `#FFFFFF`) and fits comfortably inside horizontal margins.
   - **Subtitles & Safe Area:** All kinetic text stacks stay cleanly centered inside the `SAFE_PAD_X = 72px` safe zone (`[72..908]` of `980px` window) with zero cropped, overlapping, or edge-touching words, synced tightly to speech, and strictly **white + crimson red (`#D9382E`) only (zero yellow/gold)**.
   - **Story, Pacing & Duration:** Duration is within **`25–35s`** (unless user explicitly approved longer), zero boring/filler moments, natural audio cadence across every cut, original meaning 100% preserved, and a strong ending payoff.
   - **Campaign Compliance Audit:** If a brief applies, verify watermark/no-logo rules, zero banned AI footage, and `post_captions.txt` contains every required tag, name, hashtag, credit, and CTA.
   - **Opt-In B-Roll Check (only if `broll` was enabled):** Confirm every B-roll shot matches the spoken message, has motivated motion/audio, avoids repetition, and never overpowers stronger speaker moments.
   - **Thumbnails Check:** Inspect a contact sheet of `<output-dir>\thumbnails\clip_0X_thumb.png` via `read_file` to verify `1080×1920`, unique real studio frame per clip, clean `#000000` top fade, zero forehead blackout, and crisp lowercase `Poppins ExtraBold` topic text with generous margins.
2. Verify output duration, `1080×1920`, `48000 Hz` stereo audio, zero audio interruptions, A/V sync (`diff < 0.05s`) with `ffprobe`, and (when censoring was applied) confirm every curse word is cleanly masked by a consistent beep with matching `****` / `[BEEP]` subtitles.

---

## Stage 7: Viral Portrait Thumbnails (`Topic + Real Clip Frame`, Mandatory Every Time)

**ALWAYS** run this stage on **every** rendered clip—including single-clip renders, Auto-Inbox batches, and Stage 2 / Stage 0E user-edited clips—unless the user explicitly asks to skip thumbnails. Never deliver a finished clip without its matching `<output-dir>\thumbnails\<clip-name>_thumb.png`.

1. **Extract One Distinct Real Frame Per Clip:** From each rendered clip's actual `cuts.json` source footage, extract an expressive `16:9` close-up/medium frame of the speaker (`thumb_raw_clip_01.png`, `thumb_raw_clip_02.png`, ...) with a **different pose, expression, or hand gesture per clip**—preserving **the video's real studio setting** (real chair, backdrop, mic). **NEVER** reuse one identical picture across all clips and **never** replace the real studio room with an AI-invented background unless explicitly requested.
2. **Apply Signature Brand Colors & Topic Headline Per Clip:** Pass `--brand <selected-brand-id>` and each clip's unique raw frame into [generate_thumbnail.py](./scripts/generate_thumbnail.py) (automatically choosing the brand's `thumbnail_grade` from `local_brand.json`—e.g. `bw_emerald_red` for legacy vs. `bw_crimson_editorial` for red editorial—with `--grade-bw` available as an explicit override):
   ```powershell
   python C:\Users\jayro\.gemini\config\skills\podcast-clipper\scripts\generate_thumbnail.py `
     --brand <selected-brand-id> `
     --portrait "<work-dir>\thumb_raw_clip_03.png" `
     --topic "the cost\nof fame" `
     --crop-x 0.50 `
     --output "<output-dir>\thumbnails\clip_03_thumb.png"
   ```
   *(Landscape `16:9` frames automatically scale into the lower `1080×1340` area with seamless black top fade so the 2-line topic sits cleanly above the speaker's face; adjust `--frame-height` or `--text-y` if a head sits too high/low.)*
3. **Visual Thumbnail Check:** Inspect a single tiled contact sheet of `<output-dir>\thumbnails\clip_0X_thumb.png` via `read_file` to verify `1080×1920`, **every clip shows a unique frame in its real studio setting**, signature emerald/red monochrome aesthetic, zero forehead blackout, and crisp `Poppins ExtraBold` topic text kissing the top of the speaker's hair.

---

## Stage 8: Post-Render Hook, Post Captions & Pinned Comments (Mandatory Final Output)

Only run this stage **after** every rendered MP4 passes Stage 6 QA and Stage 7 thumbnail QA.

Cross-check the **Stage 0 Campaign Compliance Checklist** before writing any post caption or pinned comment:
- **Required hashtags:** Exact spelling and casing from the campaign brief (missing even one required hashtag causes instant payout rejection).
- **Required credits / mentions:** Host name, podcast/channel name, and guest name as mandated by the brief.
- **Platform-specific CTAs:** E.g., for YouTube Shorts, explicitly tell viewers where to watch the full episode (channel name); for Instagram/TikTok, match the brief's exact credit & CTA wording.
- **Engagement-rate booster:** Lead each caption with a punchy **hook caption** (1–2 lines that amplify curiosity without spoiling the punchline) followed by a **1-line comment-trigger question** designed to push likes + comments above campaign minimums (e.g., `≥ 0.8%`).
- **Pinned Comment (Mandatory for Every Video):** Write a tailored, copy-ready **Pinned Comment** for every single clip—short, natural, and engineered to spark replies/debate around the clip's core takeaway (plus an episode watch-full pointer or CTA when appropriate under the brief).

**Required Output Format (Do BOTH):**
1. Save all captions and pinned comments to `<output-dir>\post_captions.txt` (including a `PINNED COMMENT:` block for every clip, and keep each clip's `<work-dir>\clip_0X_story_plan.md` available for review if asked).
2. **Paste the copy-ready Title, Hook Caption, Credit/CTA, Required Hashtags, and Pinned Comment for every rendered clip directly inside your final chat response** (in clean copyable blocks) so the user can post immediately without opening extra files.

**Pre-Delivery Self-Check:** Confirm every required hashtag, credit, platform CTA from the Stage 0 brief, and a tailored `PINNED COMMENT` appears in **every single clip's** output before sending.

---

## Git & GitHub Versioning (Conventional Commits & Mandatory Change Reporting)

**Core Rule:** `EVERY CHANGE → REVIEW → VERIFY → REPORT` *(commit only when explicitly requested)*

This skill folder is tracked inside the `mr-clippers` Git repository (`https://github.com/Jay339173737/mr-clippers`, `main` branch). Every time any project file, skill file, script, configuration, or asset in `podcast-clipper` is modified or created:

1. **After Every Change (Review & Verify):**
   - Review all modified and newly created files (`git status`, `git diff`).
   - Identify exactly what changed and why the change was made.
   - Check for accidental modifications and run relevant verification checks before committing.
2. **Never Commit Automatically (Explicit Approval Only):**
   - **Do NOT commit or push changes automatically.** Always list all modified files after editing and wait for explicit user approval before running `git add`, `git commit`, `git push`, or `sync_github.ps1`.
   - When the user explicitly asks to commit, stage **only** the files belonging to one logical change (commit changes 1 by 1; never include unrelated files) using Conventional Commits:
     - `feat(<scope>): ...` — new capability, renderer, B-roll engine, or workflow stage
     - `fix(<scope>): ...` — bug fix, framing/caption/audio/path correction
     - `docs(<scope>): ...` — updates to `SKILL.md`, `README.md`, or `references/`
     - `refactor(<scope>): ...` — code cleanup without behavior change
     - `perf(<scope>): ...` — speed, memory, or token-efficiency improvement
     - `chore(<scope>): ...` — `.gitignore`, tooling, or housekeeping
   - **Never commit** `__pycache__/`, `.pyc`, temporary files, caches, generated junk, rendered episode `.mp4`/`.wav` clips, or sensitive information (`local_brand.json` / private handles).
   - **Never** overwrite or rewrite existing commit history without permission, and ask before any destructive Git operation.
   - Only when explicitly approved, commit and push (for a single isolated skill change, `sync_github.ps1` may be run):
     ```powershell
     powershell -ExecutionPolicy Bypass -File "C:\Users\jayro\.gemini\config\skills\podcast-clipper\scripts\sync_github.ps1" "feat(scope): short summary of change"
     ```
3. **Mandatory Change Report (After Every Edit or Approved Commit):**
   - **What changed:** List modified/created files and explain each change in plain language.
   - **Commit information:** Commit message, commit hash, and exact files included.
   - **Verification:** Checks performed and whether each passed or failed.
4. **Honesty & Safety Rules:**
   - Never silently modify files without reporting it.
   - Never claim a commit or push succeeded if it failed.
   - Report clearly if Git is unavailable or the folder is not a repository.
   - Never pretend an incomplete change is finished.
