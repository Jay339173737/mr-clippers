#!/usr/bin/env python3
"""Scan the podcast Inbox folder and report pending clipping jobs as JSON."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from brand_profiles import list_brands, load_brand_config

SKILL_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_INBOX = r"E:\Creatives\01_Inbox\Podcast_Shorts"
VIDEO_EXTS = {".mp4", ".mkv", ".mov", ".webm", ".m4v"}
BRIEF_EXTS = {".pdf", ".txt", ".md", ".docx"}
IGNORED_TXT = {"settings.txt", "how_to_use.txt"}
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp"}

DEFAULT_SETTINGS = {
    "brand": "ask",               # ask (always ask first) | brand id from local_brand.json
    "clips": "5",
    "platform": "youtube",
    "style": "text_stack",        # text_stack (default) | dark_cinema | kinetic_editorial | campaign_strict
    "camera": "punch_cuts",       # locked | slow_push | punch_cuts | track_face
    "crop_x": "auto",             # auto (inspect 1 frame) | 0.50..0.65
    "crop_y": "0.48",
    "safe_left": "0.0",           # e.g. 0.22 to crop out source left-corner logo
    "safe_right": "1.0",
    "broll": "off",               # off (default speaker-first) | minimal | auto
    "transitions": "hard_cut",    # hard_cut (default) | subtle | mixed
    "sfx": "subtle",              # subtle (default 52Hz sub-breaths on hero words) | cinematic | off
    "music": "default",
    "music_lufs": "-24",
    "captions": "text_stack",     # text_stack (default stacked type) | invert | off
    "profile": "on",              # on | off
}


def parse_settings(settings_path: Path) -> dict[str, str]:
    """Parse key=value settings.txt with defaults."""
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


def scan_folder(folder: Path) -> dict:
    """Inspect a single podcast job folder inside Inbox."""
    videos = []
    briefs = []
    watermarks = []

    for p in sorted(folder.iterdir()):
        if not p.is_file():
            continue
        ext = p.suffix.lower()
        name_low = p.name.lower()
        if name_low == ".done.json":
            continue
        if ext in VIDEO_EXTS:
            videos.append(str(p))
        elif ext in BRIEF_EXTS and name_low not in IGNORED_TXT:
            briefs.append(str(p))
        elif ext in IMAGE_EXTS:
            watermarks.append(str(p))

    done_file = folder / ".done.json"
    done_info = None
    if done_file.exists():
        try:
            done_info = json.loads(done_file.read_text(encoding="utf-8-sig"))
        except Exception:
            done_info = {"raw": True}

    return {
        "name": folder.name,
        "path": str(folder),
        "videos": videos,
        "briefs": briefs,
        "watermarks": watermarks,
        "settings": parse_settings(folder / "settings.txt"),
        "already_processed": done_file.exists(),
        "done_info": done_info,
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Scan podcast Inbox folders and print pending jobs as JSON."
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

    brand_cfg = load_brand_config(SKILL_ROOT)
    payload = {
        "inbox": str(inbox),
        "default_brand": str(brand_cfg.get("default_brand") or "ask"),
        "available_brands": list_brands(SKILL_ROOT),
        "pending_count": sum(1 for j in jobs if not j["already_processed"]),
        "returned_count": len(jobs),
        "jobs": jobs,
    }
    print(json.dumps(payload, indent=2))


if __name__ == "__main__":
    main()
