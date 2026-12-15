# Editable Multi-Track CapCut Desktop Project Workflow (`E:\CAPCUT_DRAFTS\CapCut Drafts\`)

When the user chooses **Option A (Fully Editable CapCut Project)** or asks to *"put it in CapCut to edit"*, build a **native 5-track editable CapCut Desktop draft** instead of dropping a single pre-baked MP4 onto one track.

> [!CAUTION]
> **NEVER overwrite or modify existing template drafts (`1204`, `1202`, `1211`).** Always clone into a brand-new named folder (e.g., `E:\CAPCUT_DRAFTS\CapCut Drafts\<Project_Name>_EDITABLE\`).

---

## Native 5-Track Structure

Clone the shell of an existing multi-track draft created by the user's installed CapCut Desktop version (such as `1211`, which already contains verified native `video`, `text`, and `audio` material/segment prototypes) and populate:

1. **Track 1 — `video` (Main Podcast Jump-Cuts):**
   - Point directly to the original `source.mp4` material (`has_audio: true`, `volume: 1.0`).
   - Emit one separate segment per cut in `clip_0X_cuts.json` with exact `source_timerange` (microseconds) and contiguous `target_timerange`, so every cut handle, transition, and framing scale remains live-editable.
2. **Track 2 — `video` (B-Roll Overlays):**
   - Separate overlay track (`render_index: 100`, `volume: 0.0`) containing each approved B-roll cutaway at its exact `target_timerange`.
3. **Track 3 — `text` (Editable 2-Line Header Hook):**
   - Native CapCut text segment spanning `0 → total_dur_us` (`TikTok-Display-Medium.ttf` from CapCut's local effect cache, pure white `[1.0, 1.0, 1.0]`, positioned at top `y ≈ +0.62`).
4. **Track 4 — `text` (Timed Editable Subtitles — White + Crimson Red Only):**
   - One native CapCut text segment per lockup in `clip_0X_stacks.json` at its exact millisecond `target_timerange` (`y ≈ -0.28`).
   - Use white `[1.0, 1.0, 1.0]` as default and crimson red `[0.85, 0.22, 0.18]` (`useLetterColor: true`) ONLY on hero emphasis words—**zero yellow/gold**.
5. **Track 5 — `audio` (Separate Music Bed):**
   - Mood-matched track from `E:\Creatives\03_Asset_Library\Audio\Music\Podcast\` on its own audio track (`volume: 0.22`, starting at `0:00`) so volume, ducking keyframes, fades, or track swaps take 1 click.

## Required Metadata & CapCut Desktop 10.0 Compatibility Rules
- **Clone an unencrypted clean shell** (e.g., `1212` — **zero** `crypto_key_store.dat`, **zero** `draft.extra`, **zero** `draft_virtual_store.json`) and pull only native segment/material prototypes from a multi-track draft (`1211`).
- **Populate `extra_material_refs` on EVERY segment** (video: `speeds`, `placeholder_infos`, `canvases`, `material_animations`, `sound_channel_mappings`, `material_colors`, `loudnesses`, `vocal_separations`; audio: `speeds`, `placeholder_infos`, `beats`, `sound_channel_mappings`, `loudnesses`, `vocal_separations`; text: `material_animations`).
- **Keep `draft_content.json["id"] == tl_id`** matching `timeline_layout.json` (`timelineIds[0]`) and `Timelines\project.json` (`main_timeline_id`)—changing `dc["id"]` away from `tl_id` causes CapCut Desktop 10.0 to spin infinitely on *"loading draft"*.
- Write the updated timeline JSON to **BOTH** the draft root (`draft_content.json`, `.bak`, `template-2.tmp`) **AND** `Timelines\<tl_id>\` (`draft_content.json`, `.bak`, `template-2.tmp`, `template.json`, `template.tmp`).
- Sync `draft_id`, `draft_name`, `draft_fold_path`, `tm_duration`, `tm_draft_create`, `tm_draft_modified`, and `draft_cover.jpg`, and register the new draft in `C:\Users\jayro\AppData\Local\CapCut\User Data\Projects\com.lveditor.draft\root_meta_info.json` (with `.bak` backup first).
