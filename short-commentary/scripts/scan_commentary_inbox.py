#!/usr/bin/env python3
"""Scan the Commentary Shorts Inbox folder and report pending edit jobs as JSON."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

DEFAULT_INBOX = r"E:\Creatives\01_Inbox\Commentary_Shorts"
DEFAULT_SHARED_SFX = r"E:\Creatives\03_Asset_Library\Audio\Sound_Effects\Core_SFX"
AUDIO_EXTS = {".mp3", ".wav", ".m4a", ".aac", ".flac", ".ogg"}
VIDEO_EXTS = {".mp4", ".mov", ".mkv", ".webm", ".m4v"}
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp"}
DOC_EXTS = {".txt", ".md", ".pdf", ".docx"}
IGNORED_DOCS = {"settings.txt", "how_to_use.txt"}

DEFAULT_SETTINGS = {
    "platform": "youtube",
    "music": "default",
    "music_lufs": "-25",
    "trim_silences": "true",
    "silence_dur": "0.35",
    "uppercase_captions": "true",
    "highlight_color": "&H0000D4FF&",
    "headline": "",
    "aspect_mode": "auto",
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


def is_music_name(name_low: str) -> bool:
    """Return True if filename suggests background music rather than voiceover."""
    tokens = ("music", "bgm", "_bed", "bed_", "soundtrack")
    return any(tok in name_low for tok in tokens)


def is_sfx_name(name_low: str) -> bool:
    """Return True if filename suggests a sound effect (shutter, whoosh, pop, etc.)."""
    tokens = ("sfx", "shutter", "whoosh", "pop", "boom", "riser")
    return any(tok in name_low for tok in tokens)


def scan_folder(folder: Path) -> dict:
    """Recursively inspect a commentary job folder inside Inbox."""
    voiceovers: list[str] = []
    clips: list[str] = []
    screenshots: list[str] = []
    music_files: list[str] = []
    sfx_files: list[str] = []
    watermarks: list[str] = []
    scripts: list[str] = []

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

        if ext in AUDIO_EXTS:
            if "sfx" in rel_parts or is_sfx_name(name_low):
                sfx_files.append(str(p))
            elif "music" in rel_parts or is_music_name(name_low):
                music_files.append(str(p))
            elif not rel_parts or "voiceover" in rel_parts or "vo" in rel_parts or "audio" in rel_parts:
                voiceovers.append(str(p))
            else:
                voiceovers.append(str(p))
        elif ext in VIDEO_EXTS:
            clips.append(str(p))
        elif ext in IMAGE_EXTS:
            if "watermark" in name_low or "logo" in name_low:
                watermarks.append(str(p))
            else:
                screenshots.append(str(p))
        elif ext in DOC_EXTS and name_low not in IGNORED_DOCS:
            scripts.append(str(p))

    done_file = folder / ".done.json"
    done_info = None
    if done_file.exists():
        try:
            done_info = json.loads(done_file.read_text(encoding="utf-8-sig"))
        except Exception:
            done_info = {"raw": True}

    if not sfx_files:
        shared_sfx_dir = Path(DEFAULT_SHARED_SFX)
        if shared_sfx_dir.exists():
            sfx_files = [
                str(sp)
                for sp in sorted(shared_sfx_dir.rglob("*"))
                if sp.is_file() and sp.suffix.lower() in AUDIO_EXTS
            ]

    return {
        "name": folder.name,
        "path": str(folder),
        "voiceovers": voiceovers,
        "clips": clips,
        "screenshots": screenshots,
        "music_files": music_files,
        "sfx_files": sfx_files,
        "watermarks": watermarks,
        "scripts": scripts,
        "settings": parse_settings(folder / "settings.txt"),
        "already_processed": done_file.exists(),
        "done_info": done_info,
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Scan Commentary Shorts Inbox folders and print pending jobs as JSON."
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

    inbox = Path(args.inbox).expanduser().resolve()
    jobs: list[dict] = []
    if inbox.exists():
        for entry in sorted(inbox.iterdir()):
            if not entry.is_dir():
                continue
            if entry.name.startswith("_") or entry.name.startswith("."):
                continue
            job = scan_folder(entry)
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
