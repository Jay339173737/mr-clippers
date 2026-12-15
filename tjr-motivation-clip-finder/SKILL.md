---
name: tjr-motivation-clip-finder
description: Use this skill to find and extract the most powerful, motivational, emotional, and attention-grabbing RAW moments from TJR videos (YouTube URL or local file). Identifies standalone clips with exact timestamps, full verbatim transcripts, and extracts 100% unedited raw footage (no subtitles, no music, no SFX, no effects, no edits) ready for manual editing.
---

# TJR Raw Motivation Clip Finder

## Purpose
Find the strongest, most motivational, emotional, brutally honest, and attention-grabbing moments from **TJR's videos** and extract **raw, unedited footage only**.

The user handles all storytelling, subtitles, music, B-roll, sound design, and final editing themselves. Your job is **ONLY** to act as a professional motivational-content clip selector and extract clean, unedited raw clips.

## Output Directory Structure
Save all outputs under:
`E:\Creatives\02_Projects\TJR_Lifestyle_And_Motivation\TJR_Raw_Clips\<Sanitized_Video_Title>\`
- `source/` — downloaded full source video + verbatim timestamped transcript (`transcript.json`, `transcript.txt`)
- `clips/` — raw unedited `.mp4` clips (`CLIP_01_<slug>.mp4`, `CLIP_02_<slug>.mp4`, ...)
- `clips_report.md` — full formatted clip breakdown

## 1. What to Look For
Analyze the **entire** video from start to finish and identify moments where TJR:
- Says something powerful or brutally honest.
- Shares motivational advice or life lessons.
- Talks about discipline, consistency, hard work, or success.
- Delivers harsh truths that make viewers think.
- Shares personal experiences, struggles, or failures.
- Says something controversial, bold, or thought-provoking.
- Gives advice that can inspire or challenge people.
- Delivers an intense or emotionally impactful statement.

Prioritize moments that have strong meaning and can **stand alone** as short-form content.

## 2. Clip Selection Rules
- **Duration:** Prefer **10–30 seconds**, but allow longer moments (e.g., 30–60s) whenever the complete thought needs more time. **Never** force a clip to be short if doing so destroys the meaning.
- **Selectivity:** Quality over quantity. Only pick genuinely strong moments.
- **Boundaries:** Start cleanly at the beginning of the thought (with ~0.15–0.25s natural breath lead-in) and end cleanly after the final word/natural pause (~0.25–0.4s tail) so nothing is clipped mid-word or mid-thought.

## 3. RAW FOOTAGE ONLY — NO EDITING
Strictly enforced:
- Do **NOT** add subtitles or captions.
- Do **NOT** add background music or sound effects.
- Do **NOT** add transitions, B-roll, zooms, crops, color grading, or visual effects.
- Do **NOT** rearrange TJR's words or remove natural pauses.
- Do **NOT** rewrite or paraphrase what TJR says in the transcript.

Output ONLY the original, unedited footage with its original audio.

## 4. Clip Quality Control
Before finalizing every clip, verify all 5 checks:
1. Does the moment have a strong message?
2. Can viewers understand it without watching the entire video?
3. Does it contain a meaningful statement or memorable line?
4. Does it have enough context?
5. Does it end naturally without cutting off an important thought?

**Avoid:**
- Random conversations with no meaningful message.
- Incomplete sentences.
- Clips that require too much prior context.
- Repetitive statements.
- Moments that sound motivational only when taken out of context.

## 5. Workflow Steps
Use the bundled helper script at:
`C:\Users\jayro\.gemini\config\skills\tjr-motivation-clip-finder\scripts\extract_raw_clips.py`

1. **Download** (if given a YouTube URL):
   ```powershell
   python "C:\Users\jayro\.gemini\config\skills\tjr-motivation-clip-finder\scripts\extract_raw_clips.py" download --url "<YOUTUBE_URL>"
   ```
2. **Transcribe** the full video with word-level timestamps:
   ```powershell
   python "C:\Users\jayro\.gemini\config\skills\tjr-motivation-clip-finder\scripts\extract_raw_clips.py" transcribe --video "<PATH_TO_SOURCE_VIDEO>"
   ```
3. **Analyze** the entire `transcript.txt` (and word timestamps in `transcript.json`) carefully. Select the strongest standalone moments using the quality control checklist.
4. **Extract Raw Clips**: Write `clips_manifest.json` in the project folder and run:
   ```powershell
   python "C:\Users\jayro\.gemini\config\skills\tjr-motivation-clip-finder\scripts\extract_raw_clips.py" extract --video "<PATH_TO_SOURCE_VIDEO>" --manifest "<PATH_TO_MANIFEST>" --out-dir "<PATH_TO_CLIPS_DIR>"
   ```
   The extractor performs frame-accurate raw cuts (no filters, no overlays, original resolution/FPS/audio preserved).
5. **Verify** every extracted `.mp4` (exists, non-zero size, duration matches expected range) and save `clips_report.md`.

## 6. Required Output Format
Present every selected clip in this exact format:

**CLIP 01 — [Short descriptive title]**

- Start: MM:SS
- End: MM:SS
- Duration: XX seconds
- Category: Motivation / Discipline / Harsh Truth / Life Lesson
- Emotion: Intense / Inspirational / Thought-provoking

**VERBATIM TRANSCRIPT:**
[Exact words spoken by TJR]

**WHY THIS CLIP:**
[Brief explanation of why this moment has potential.]

**RAW VIDEO:**
[Clickable file link to the extracted unedited .mp4 file]
