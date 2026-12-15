#!/usr/bin/env python3
"""Scan the Movie Shorts Inbox folder and report pending jobs as JSON."""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
from pathlib import Path

DEFAULT_INBOX = r"E:\Creatives\01_Inbox\Movie_Shorts"
VIDEO_EXTS = {".mp4", ".mov", ".mkv", ".webm", ".m4v", ".avi"}
AUDIO_EXTS = {".mp3", ".wav", ".m4a", ".aac", ".flac", ".ogg"}
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp"}
SUB_EXTS = {".srt", ".ass", ".vtt"}
DOC_EXTS = {".txt", ".md", ".pdf"}
IGNORED_DOCS = {"settings.txt", "how_to_use.txt"}
SCENE_MAX_SECONDS = 90.0

DEFAULT_SETTINGS = {
    "framing": "square_letterbox",
    "bg_mode": "black",
    "grade": "cinematic_teal",
    "hook": "",
    "accent_color": "#E8451E",
    "ending_text": "",
    "ending_dur": "2.5",
    "movie_title": "",
    "clips": "3",
    "trim_silences": "false",
    "silence_dur": "1.2",
    "uppercase_captions": "false",
    "highlight_words": "false",
    "music": "auto",
    "music_lufs": "-26",
    "whisper_model": "base",
    "focus_x": "0.5",
    "motion": "none",
}


def parse_settings(settings_path: Path) -> dict[str, str]:
    """Parse key=value settings.txt merged over DEFAULT_SETTINGS."""
    cfg = dict(DEFAULT_SETTINGS)
    if not settings_path.exists():
        return cfg
    for raw in settings_path.read_text(encoding="utf-8-sig", errors="replace").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        k = k.strip().lower()
        v = v.strip()
        if k:
            cfg[k] = v
    return cfg


def probe_video_info(ffprobe_bin: str | None, video_path: Path) -> dict:
    """Return basic duration/resolution info for a video file."""
    info = {
        "path": str(video_path),
        "name": video_path.name,
        "duration": None,
        "width": None,
        "height": None,
        "auto_mode": "scene",
    }
    if not ffprobe_bin:
        return info
    cmd = [
        ffprobe_bin,
        "-v",
        "error",
        "-select_streams",
        "v:0",
        "-show_entries",
        "stream=width,height:format=duration",
        "-of",
        "json",
        str(video_path),
    ]
    try:
        res = subprocess.run(cmd, capture_output=True, text=True, check=True)
        data = json.loads(res.stdout)
        dur = float(data.get("format", {}).get("duration") or 0.0)
        streams = data.get("streams") or []
        w = int(streams[0].get("width") or 0) if streams else None
        h = int(streams[0].get("height") or 0) if streams else None
        info["duration"] = round(dur, 2)
        info["width"] = w
        info["height"] = h
        info["auto_mode"] = "extract" if dur > SCENE_MAX_SECONDS else "scene"
    except Exception:
        pass
    return info


def scan_folder(folder: Path, ffprobe_bin: str | None) -> dict:
    """Inspect a single Movie Shorts job folder inside Inbox."""
    videos: list[dict] = []
    music_files: list[str] = []
    watermarks: list[str] = []
    subtitles: list[str] = []
    notes: list[str] = []

    for p in sorted(folder.rglob("*")):
        if not p.is_file():
            continue
        rel_parts = [part.lower() for part in p.relative_to(folder).parts[:-1]]
        if any(part.startswith(".") for part in rel_parts):
            continue
        name_low = p.name.lower()
        if name_low.startswith("."):
            continue
        ext = p.suffix.lower()

        if ext in VIDEO_EXTS:
            videos.append(probe_video_info(ffprobe_bin, p))
        elif ext in AUDIO_EXTS:
            music_files.append(str(p))
        elif ext in IMAGE_EXTS:
            if "watermark" in name_low or "logo" in name_low:
                watermarks.append(str(p))
        elif ext in SUB_EXTS:
            subtitles.append(str(p))
        elif ext in DOC_EXTS and name_low not in IGNORED_DOCS:
            notes.append(str(p))

    done_file = folder / ".done.json"
    done_info = None
    if done_file.exists():
        try:
            done_info = json.loads(done_file.read_text(encoding="utf-8-sig"))
        except Exception:
            done_info = {"raw": True}

    primary_mode = "scene"
    if any(v.get("auto_mode") == "extract" for v in videos):
        primary_mode = "extract"

    return {
        "name": folder.name,
        "path": str(folder),
        "auto_mode": primary_mode,
        "videos": videos,
        "music_files": music_files,
        "watermarks": watermarks,
        "subtitles": subtitles,
        "notes": notes,
        "settings": parse_settings(folder / "settings.txt"),
        "already_processed": done_file.exists(),
        "done_info": done_info,
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Scan Movie Shorts Inbox folders and print pending jobs as JSON."
    )
    parser.add_argument(
        "--inbox",
        default=DEFAULT_INBOX,
        help=f"Inbox directory path. Default: {DEFAULT_INBOX}",
    )
    parser.add_argument(
        "--include-done",
        action="store_true",
        help="Include folders that already contain .done.json.",
    )
    args = parser.parse_args()

    ffprobe_bin = shutil.which("ffprobe")
    inbox = Path(args.inbox).expanduser().resolve()
    jobs: list[dict] = []
    if inbox.exists():
        for entry in sorted(inbox.iterdir()):
            if not entry.is_dir():
                continue
            if entry.name.startswith("_") or entry.name.startswith("."):
                continue
            job = scan_folder(entry, ffprobe_bin)
            if args.include_done or not job["already_processed"]:
                jobs.append(job)

    payload = {
        "inbox": str(inbox),
        "pending_count": sum(1 for j in jobs if not j["already_processed"]),
        "returned_count": len(jobs),
        "jobs": jobs,
    }
    print(json.dumps(payload, indent=2))


if __name__ == "__main__":
    main()
