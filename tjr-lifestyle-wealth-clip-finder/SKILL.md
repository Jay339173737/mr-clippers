---
name: tjr-lifestyle-wealth-clip-finder
description: Use this skill to find and extract visually powerful lifestyle, wealth, luxury, cars, travel, and success RAW footage from TJR videos (YouTube URL or local file) for motivational LARP edits, luxury lifestyle edits, and success-themed short-form videos. Uses visual contact-sheet inspection (never audio-only) and extracts 100% unedited raw footage with original audio and quality.
---

# TJR Lifestyle & Wealth Showcase Clip Finder

## Purpose
Find visually interesting, high-impact moments that showcase TJR's lifestyle, success, environment, and experiences for:
- Motivational LARP edits
- Luxury lifestyle edits
- Wealth showcase edits
- Success-themed short-form videos
- Cinematic personal-brand edits

The user handles all editing themselves. Your job is **ONLY** to act as a luxury lifestyle footage researcher and raw clip selector: visually inspect the footage, select the strongest shots, and extract **100% unedited raw footage**.

## Output Directory Structure
Save all outputs under:
`E:\Creatives\02_Projects\TJR_Lifestyle_And_Motivation\TJR_Lifestyle_Clips\<Sanitized_Video_Title>\`
- `source/` — downloaded source video (`source_video.mp4`)
- `preview/` — temporary timestamped contact sheets used only for visual inspection (never delivered as clips)
- `clips/` — raw unedited `.mp4` clips (`CLIP_01_<slug>.mp4`, `CLIP_02_<slug>.mp4`, ...)
- `clips_report.md` — full formatted clip breakdown

## 1. What to Look For (Visual-First)
Do **NOT** focus on conversations alone. Prioritize visually appealing footage featuring:

- **CARS & AUTOMOBILES:** Luxury/sports cars, car showcases, cinematic driving shots, TJR standing beside or inside cars, car interiors & details.
- **WEALTH & LUXURY:** Expensive-looking environments, luxury houses/apartments/properties, hotels/resorts/premium locations, shopping & luxury experiences, watches/accessories/luxury items.
- **LIFESTYLE:** Traveling & exploring, restaurants & fine dining, parties/events/social gatherings, relaxing & daily lifestyle moments, gym/fitness/personal routines.
- **SUCCESS & STATUS:** Achievements, celebrations & milestones, business environments, success-related experiences, visually impressive surroundings.

## 2. Clip Selection Rules
Prioritize:
- Clear, visually appealing shots with good framing or camera movement.
- Footage that immediately communicates luxury, lifestyle, or success.
- Shots that work independently as B-roll / LARP edit clips.
- Both short punchy shots (e.g., 3–10s) and longer visual sequences (10–35s) when appropriate.
- **Quality over quantity:** Pick the most visually impressive moments, not every frame that happens to contain a car or expensive object.

## 3. RAW FOOTAGE ONLY — NO EDITING
Strictly enforced:
- No subtitles or captions.
- No background music or added sound effects.
- No transitions, B-roll generation, color grading, zoom effects, crops, or rearranging footage.
- Keep the original video, original audio, and original visual quality.

## 4. Quality Control
- **Do not invent wealth or luxury context.** Only describe what is actually shown on screen.
- **Do not assume ownership** of an expensive-looking car, house, or item unless the video establishes it.
- Avoid blurry/obstructed shots, uninteresting talking-head filler, repetitive clips of the same subject, long dead sections, or misleading out-of-context clips.

## 5. Workflow Steps
Use the bundled helper script at:
`C:\Users\jayro\.gemini\config\skills\tjr-lifestyle-wealth-clip-finder\scripts\lifestyle_clip_tool.py`

1. **Download** the video(s):
   ```powershell
   python "C:\Users\jayro\.gemini\config\skills\tjr-lifestyle-wealth-clip-finder\scripts\lifestyle_clip_tool.py" download --url "<YOUTUBE_URL>"
   ```
2. **Generate visual overview contact sheets** (e.g., 1 frame every 5s in 4x4 grids with `MM:SS` timestamps on the preview JPGs):
   ```powershell
   python "C:\Users\jayro\.gemini\config\skills\tjr-lifestyle-wealth-clip-finder\scripts\lifestyle_clip_tool.py" overview --video "<PATH_TO_SOURCE_VIDEO>" --interval 5
   ```
3. **Inspect the overview contact sheets** via `read_file` to identify all visually impressive lifestyle/car/wealth/travel/success scenes.
4. **Zoom in on candidate windows** with 1-second contact sheets (`zoom`) to pinpoint exact clean shot start/end timestamps (avoiding mid-cut or shaky transition frames):
   ```powershell
   python "C:\Users\jayro\.gemini\config\skills\tjr-lifestyle-wealth-clip-finder\scripts\lifestyle_clip_tool.py" zoom --video "<PATH_TO_SOURCE_VIDEO>" --ranges "01:10-01:35,04:20-04:50"
   ```
5. **Extract raw unedited clips** from `clips_manifest.json`:
   ```powershell
   python "C:\Users\jayro\.gemini\config\skills\tjr-lifestyle-wealth-clip-finder\scripts\lifestyle_clip_tool.py" extract --video "<PATH_TO_SOURCE_VIDEO>" --manifest "<PATH_TO_MANIFEST>" --out-dir "<PATH_TO_CLIPS_DIR>"
   ```
6. **Verify** every extracted `.mp4` with `ffprobe` and save `clips_report.md`.

## 6. Required Output Format
For every selected clip:

**CLIP 01 — [Descriptive Title]**

- Start timestamp: MM:SS
- End timestamp: MM:SS
- Duration: XX seconds
- Category: Cars / Luxury / Lifestyle / Wealth / Travel / Success
- Visual description: [Objective description of what is actually shown]
- Why this shot is useful for LARP edits: [Why it works visually in a luxury/success edit]

**RAW FOOTAGE:**
[Clickable file link to the extracted unedited .mp4 file]
