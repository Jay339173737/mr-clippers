---
name: larp-motivation-clipper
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

## 1. What to Look For (Powerful Hook & LARP Moment Detection)
Analyze the **entire** video from start to finish and actively hunt for scroll-stopping statements that can become powerful short-form edits. Prioritize moments involving:
- **LARP / Wealth Lifestyle:** Statements about luxury, expensive cars, money, success, status, and living an extraordinary lifestyle.
- **Confidence:** Bold statements, strong opinions, self-belief, and fearless attitudes.
- **Motivation:** Statements about ambition, discipline, consistency, hard work, winning, and overcoming limitations.
- **Controversial Opinions / Harsh Truths:** Unexpected takes, brutally honest truths, or challenging beliefs that make viewers think.
- **Powerful Words:** Short, memorable phrases with intense or emotional delivery.
- **Lifestyle Flex & Personal Stories:** Moments where the speaker talks about their lifestyle, achievements, struggles, failures, possessions, or experiences.
- **Mindset:** Statements about how successful people think, make decisions, and approach life.

## 2. Hook & Clip Selection Rules
Choose clips that:
- Immediately capture attention with a **strong opening sentence (hook)**.
- Sound confident, bold, or intriguing and make viewers curious about what comes next.
- Can **stand alone** without requiring the entire original conversation.
- Have a satisfying or memorable ending without cutting off an important thought.
- **Duration:** Prefer **10–30 seconds**, allowing longer moments when the complete thought needs more time. Never destroy the meaning just to force a shorter clip.
- **Do Not Force It:** Never invent powerful statements, never change the speaker's meaning, never take sentences out of context to make someone sound richer/more confident than they actually are, and never select weak clips just because they mention money or luxury. Prioritize actual delivery and emotional impact.
- **Boundaries:** Start cleanly at the beginning of the thought (~0.15–0.25s lead-in) and end cleanly after the final word/natural pause (~0.25–0.4s tail).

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
`C:\Users\jayro\.gemini\config\skills\larp-motivation-clipper\scripts\extract_raw_clips.py`

1. **Download** (if given a YouTube URL):
   ```powershell
   python "C:\Users\jayro\.gemini\config\skills\larp-motivation-clipper\scripts\extract_raw_clips.py" download --url "<YOUTUBE_URL>"
   ```
2. **Transcribe** the full video with word-level timestamps:
   ```powershell
   python "C:\Users\jayro\.gemini\config\skills\larp-motivation-clipper\scripts\extract_raw_clips.py" transcribe --video "<PATH_TO_SOURCE_VIDEO>"
   ```
3. **Analyze** the entire `transcript.txt` (and word timestamps in `transcript.json`) carefully. Select the strongest standalone moments using the quality control checklist.
4. **Extract Raw Clips**: Write `clips_manifest.json` in the project folder and run:
   ```powershell
   python "C:\Users\jayro\.gemini\config\skills\larp-motivation-clipper\scripts\extract_raw_clips.py" extract --video "<PATH_TO_SOURCE_VIDEO>" --manifest "<PATH_TO_MANIFEST>" --out-dir "<PATH_TO_CLIPS_DIR>"
   ```
   The extractor performs frame-accurate raw cuts (no filters, no overlays, original resolution/FPS/audio preserved).
5. **Verify** every extracted `.mp4` (exists, non-zero size, duration matches expected range) and save `clips_report.md`.

## 6. Required Output Format (Ranked by Hook Strength)
Rank the best moments from strongest to weakest (or list with explicit Hook Strength Rating 1–10). Include **Suggested Visual Direction** as editing suggestions ONLY (never generate or add B-roll automatically):

**CLIP 01 — [Short descriptive title] | Hook Rating: X/10**

- Start: MM:SS
- End: MM:SS
- Duration: XX seconds
- Category: LARP / Wealth / Confidence / Motivation / Mindset / Controversial / Lifestyle Flex
- Hook / Opening Sentence: "[Exact opening line]"

**ORIGINAL TRANSCRIPT:**
[Exact verbatim words spoken — never paraphrased or rearranged]

**WHY IT COULD WORK:**
[Brief explanation of delivery, emotional impact, and scroll-stopping potential.]

**SUGGESTED VISUAL DIRECTION (Editing Idea Only):**
[What B-roll pairs well — e.g., luxury cars, mansions, watches, Miami skyline, anime/movie B-roll.]

**RAW VIDEO:**
[Clickable file link to the extracted unedited .mp4 file]
