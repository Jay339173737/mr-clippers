 Podcast Clipper

An automated Python and FFmpeg video production pipeline that transforms raw long-form horizontal (`16:9`) podcasts into publication-ready vertical (`1080×1920`) YouTube Shorts with shot-aware active-speaker framing, word-synced kinetic typography, tactile analog textures, B-roll integration, loudness-normalized audio, and matching portrait thumbnails.

---

## Project Overview

**YouTube Podcast Clipper** is a modular command-line media pipeline built for short-form editorial video production. Given a long-form podcast recording (such as a 40–90 minute interview), the toolkit handles:

1. **Word-level transcription and silence detection** using OpenAI Whisper and FFmpeg.
2. **Non-linear jump-cut assembly** from JSON timestamp timelines (`--cuts-json`).
3. **Shot-aware multi-camera active-speaker reframing** (`16:9` → `9:16`) powered by OpenCV.
4. **Word-synced kinetic typography and analog texture compositing** (35mm grain, dust, cotton-paper statement plates, and B-roll wraps) rendered with Pillow, NumPy, and FFmpeg.
5. **Broadcast-target audio mixing** (`-14 LUFS` dialogue with `-24 LUFS` sidechain-ducked background music and optional transition SFX).
6. **Automated portrait thumbnail generation** (`1080×1920`) from real speaker frames.

The repository separates public rendering code and assets from private channel branding (`local_brand.json` is gitignored) so multiple channel visual identities can share one codebase safely.

---

## What Problem It Solves

Repurposing long-form podcasts into high-retention vertical Shorts manually in an NLE is slow, repetitive, and error-prone:

- **Static center-crops break on multi-camera podcasts:** A fixed `9:16` crop often cuts off speakers when the episode switches between guest close-ups, host close-ups, and wide two-shots, or frames the silent listener instead of the active speaker.
- **Manual captioning and timing is tedious:** Syncing word-level emphasis, typography hierarchy, and pattern-interrupt plates by hand takes hours per episode.
- **Inconsistent audio and branding:** Unnormalized dialogue, silent or delayed music intros, and mismatched channel headers hurt early retention and require constant manual checks.
- **Multi-brand management:** Creators running multiple editorial channels need isolated visual templates, handles, avatars, and output folders without duplicating scripts or leaking private channel details into version control.

This project automates those stages into reproducible CLI steps driven by lightweight JSON timelines and brand configuration profiles.

---

## How the Project Works

From raw podcast file to finished vertical Short, the pipeline executes in six clear stages:

1. **Job Discovery (`scan_inbox.py`)**
   Scans a configured inbox directory for pending podcast folders, parses optional `settings.txt` overrides (brand, camera mode, framing margins, music loudness, B-roll options), detects any attached watermarks or briefs, and skips previously rendered timestamps recorded in `.done.json`.
2. **Transcription & Silence Analysis (`transcribe_podcast.py`)**
   Extracts a `16 kHz` mono WAV track with FFmpeg, runs `silencedetect` to map dead-air gaps (`silences.json`), and invokes Whisper with `--word_timestamps True` to produce word-timed JSON (`*.json`), SRT, VTT, and a compact `transcript_segments.txt` for fast clip selection.
3. **Base Vertical Assembly & Active-Speaker Framing (`render_podcast_clip.py`)**
   Reads a JSON list of `{start, end}` source segments (`--cuts-json`) to stitch non-linear or tightened story arcs. In `--camera-mode multi_cam`, OpenCV detects camera cuts, distinguishes wide two-shots from single-speaker close-ups via dual-sided edge density and face bounding boxes, and measures frame-to-frame speech/gesture motion energy to lock each shot onto the active speaker. It then composites the brand header (avatar, handle, verified/anchor badge, and 2-line hook), rounded video window (`980×1000`), optional B-roll cutaways (`--broll-json`), synced SFX (`--sfx-json`), and loudness-normalized dialogue (`-14 LUFS`) with sidechain-ducked background music (`-24 LUFS`).
4. **Word-Synced Kinetic Plan Generation (`build_kinetic_stacks.py`)**
   Remaps Whisper word timestamps (or ASS subtitles) onto the cut clip timeline with zero dropped words, grouping phrases into rhythmic lockups, assigning accent colors to hero keywords, and aligning transitions with B-roll windows and full-frame editorial paper plates (`offwhite_paper` / `dark_paper`).
5. **Typography & Analog Texture Compositing (`render_text_stack.py`)**
   Renders `0.12s` blur-deblur word reveals using Pillow (`TikTokSans` / `Poppins` / `Yellowtail`) and layers deterministic `10–12 fps` procedural textures (`assets/textures/`: 35mm film grain, perimeter dust, cotton rag paper plates, and tactile B-roll paper grit/relief) onto the base MP4 while preserving crisp `29.97 fps` captions on top.
6. **Portrait Thumbnail Generation (`generate_thumbnail.py`)**
   Extracts or accepts a real speaker frame, applies the active brand's color grade (dark monochrome with emerald/red rim or crimson editorial styling), adds a seamless top fade, and composites bold lowercase 2-line topic typography cleanly above the speaker's head.

---

## Key Features

- **Flexible Two-Stage Workflow (User Control First):** Always asks before starting whether to deliver **Option A — Raw Clips Only** (ranked candidates + selected original-quality raw extracts with zero edits/overlays/tracking) or **Option B — Complete Editing** (full end-to-end automated production).
- **Strict 30-Second Pacing (`25–35s`) & 10-Point Quality Control:** Enforces tight `25–35s` storytelling arcs (`HOOK 0–3s → DEVELOPMENT 3–15s → PAYOFF 15–27s → ENDING 27–30s`), cuts filler while preserving original meaning, scores candidates `/10`, and runs full start-to-end visual & `ffprobe` QA on every export.
- **Universal Face Tracking & Shot-Aware Multi-Cam Framing (`multi_cam`):** Automatically snaps crop coordinates on hard camera cuts and uses left-vs-right motion energy on wide two-shots so the active speaker stays centered with natural headroom and zero empty-wall frames—with manual frame-level QC to fix any tracking glitches.
- **Additional Camera Modes:** Supports `locked`, `slow_push`, `punch_cuts`, `multi_cam`, and `track_face`, plus `--crop-x`, `--crop-y`, and `--safe-left` / `--safe-right` margin clamps to exclude source corner watermarks.
- **Non-Linear Story Assembly:** Accepts arbitrary `{start, end}` segment arrays via `--cuts-json` to remove dead air, cut tangents, and connect related points into a cohesive narrative.
- **Zero-Drop Safe-Frame Kinetic Typography (Red-Only Accents):** Automatically syncs every spoken word with `0.12s` optical blur-deblur reveals, centered balanced multi-line wrapping (`SAFE_PAD_X = 72px`, `SAFE_MAX_W = 836px`), automatic font scaling for long words so zero text ever touches or clips frame edges, and crimson red (`#D9382E`) accents only (no yellow/gold).
- **Tactile Analog Texture Engine:** Procedural `980×1000` texture pack (`generate_textures.py`) providing 35mm film grain, dust overlays, uncoated off-white cotton paper plates, and B-roll grit/relief wraps.
- **Story-First B-Roll Preview & Approval Gate:** Maps visuals to meaning across 6 documentary categories (Cinematic/Real-Life, Emotional, Symbolic, Anime, Vector/Motion Graphics, Lifestyle) with anti-repetition tracking, keeping original speaker footage whenever delivery is stronger, and requiring an 8-field preview approval before insertion.
- **Broadcast Audio Mixing:** `-14 LUFS` dialogue normalization with mood-matched, `-24 LUFS` sidechain-ducked background music audible from `0:00` and optional transition SFX (`--sfx-json`).
- **Multi-Brand Profiles & Privacy Guard:** `brand_profiles.py` loads isolated brand configurations from gitignored `local_brand.json` (handle, avatar, canvas color, accent color, hook style, thumbnail grade, and output subdirectory), while `sync_github.ps1` validates Conventional Commits and blocks accidental private handle leaks before committing.
- **Automated Portrait Thumbnails & Editable CapCut Desktop Support:** Generates `1080×1920` topic-plus-face thumbnails matched to each brand template, plus documented native 5-track CapCut Desktop 10.0 draft cloning (`references/capcut-preset-1204.md`).

---


## Technologies Used

- **Python 3.12+** — Pipeline orchestration, timeline remapping, image compositing, and computer vision.
- **FFmpeg & FFprobe** — Video trimming, filtergraph compositing, rounded masking, H.264/AAC encoding, `silencedetect`, `loudnorm` (`-14 LUFS`), and `sidechaincompress` audio ducking.
- **OpenAI Whisper (`openai-whisper`)** — Speech-to-text transcription with word-level timestamps.
- **OpenCV (`opencv-python-headless`)** — Scene cut detection, Haar cascade frontal/profile face detection, Canny edge wide-shot classification, and frame-difference active-speaker motion analysis.
- **Pillow (`PIL`) & NumPy** — Kinetic typography rendering, Gaussian blur-deblur reveals, procedural analog texture synthesis, and thumbnail color grading.
- **PowerShell** — Git commit validation and pre-commit privacy leak guard (`scripts/sync_github.ps1`).

---

## Limitations and Future Improvements

### Current Limitations
- **CPU Transcription Speed:** Running Whisper on CPU for 45–60 minute episodes takes several minutes; GPU acceleration (`CUDA`) or `faster-whisper` significantly improves throughput.
- **Motion-Based Active-Speaker Heuristic:** In wide two-shots, `multi_cam` infers the active speaker from visual motion energy rather than audio-visual speaker diarization, so unusually animated listeners can occasionally compete with still speakers.
- **Local File Dependencies:** Custom B-roll libraries, external music folders, and `local_brand.json` are managed locally rather than bundled in the repository to keep repository size small.

### Planned Improvements
- Integrate `faster-whisper` and optional speaker diarization (`pyannote` / audio-visual sync) for faster transcription and multi-speaker attribution.
- Add GPU-accelerated FFmpeg encoding presets (`h264_nvenc` / `h264_qsv`) with automatic CPU fallback.
- Provide a unified single-command CLI entrypoint that chains transcription, cut rendering, kinetic stacking, QA verification, and thumbnail generation in one run.

---

## Credits

- **FFmpeg** for core audio/video processing and loudness normalization.
- **OpenAI Whisper** for open-source speech recognition and word-level timestamp alignment.
- **OpenCV**, **Pillow**, and **NumPy** for computer vision framing and procedural image compositing.
- Bundled open-licensed typography (`Inter`, `TikTokSans`, `Yellowtail`, `GreatVibes`) stored under `assets/fonts/`.
