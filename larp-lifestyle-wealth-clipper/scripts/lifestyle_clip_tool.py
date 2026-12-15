#!/usr/bin/env python3
"""
TJR Lifestyle & Wealth Showcase Clip Finder - Helper CLI
Downloads source video, builds timestamped visual contact sheets for frame inspection,
and extracts 100% unedited raw video clips (original video, original audio, zero effects).
"""

import argparse
import json
import math
import re
import subprocess
import sys
from pathlib import Path

DEFAULT_BASE_DIR = Path(r"E:\Creatives\02_Projects\TJR_Lifestyle_And_Motivation\TJR_Lifestyle_Clips")


def sanitize_filename(name: str, max_len: int = 80) -> str:
    cleaned = re.sub(r'[<>:"/\\|?*]+', "", name)
    cleaned = re.sub(r"\s+", "_", cleaned.strip())
    cleaned = re.sub(r"_+", "_", cleaned)
    return cleaned[:max_len].strip("_") or "TJR_Video"


def format_ts(seconds: float) -> str:
    seconds = max(0.0, float(seconds))
    mins = int(seconds // 60)
    secs = seconds % 60
    return f"{mins:02d}:{secs:05.2f}"


def parse_ts(ts) -> float:
    if isinstance(ts, (int, float)):
        return float(ts)
    s = str(ts).strip()
    parts = s.split(":")
    if len(parts) == 1:
        return float(parts[0])
    if len(parts) == 2:
        return int(parts[0]) * 60 + float(parts[1])
    if len(parts) == 3:
        return int(parts[0]) * 3600 + int(parts[1]) * 60 + float(parts[2])
    raise ValueError(f"Unsupported timestamp format: {ts}")


def get_duration(video_path: Path) -> float:
    out = subprocess.check_output(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            str(video_path),
        ],
        text=True,
    ).strip()
    return float(out)


def cmd_download(args):
    url = args.url
    probe = subprocess.run(
        ["yt-dlp", "--no-update", "--skip-download", "--print", "%(title)s", url],
        capture_output=True,
        text=True,
        check=True,
    )
    title = probe.stdout.strip().splitlines()[-1]
    folder_name = sanitize_filename(title)
    project_dir = Path(args.base_dir) / folder_name
    source_dir = project_dir / "source"
    preview_dir = project_dir / "preview"
    clips_dir = project_dir / "clips"
    source_dir.mkdir(parents=True, exist_ok=True)
    preview_dir.mkdir(parents=True, exist_ok=True)
    clips_dir.mkdir(parents=True, exist_ok=True)

    video_path = source_dir / "source_video.mp4"
    if video_path.exists() and video_path.stat().st_size > 1_000_000 and not args.force:
        print(f"[download] Already exists: {video_path}")
        return str(video_path)

    out_template = str(source_dir / "source_video.%(ext)s")
    # Prefer H.264 (avc1) up to 1080p/4K for crisp quality + fast raw extraction
    cmd = [
        "yt-dlp",
        "--no-update",
        "-f",
        "bestvideo[vcodec^=avc1][ext=mp4]+bestaudio[ext=m4a]/bestvideo[ext=mp4]+bestaudio[ext=m4a]/best",
        "--merge-output-format",
        "mp4",
        "-o",
        out_template,
        url,
    ]
    print(f"[download] Title: {title}")
    print(f"[download] Project dir: {project_dir}")
    subprocess.run(cmd, check=True)
    print(f"[download] Saved: {video_path}")
    return str(video_path)


def cmd_overview(args):
    """Generate timestamped contact sheets (4x4 grids) across the whole video for visual review."""
    video_path = Path(args.video)
    if not video_path.exists():
        sys.exit(f"Video not found: {video_path}")

    preview_dir = video_path.parent.parent / "preview" / "overview"
    preview_dir.mkdir(parents=True, exist_ok=True)
    # Clean old overview sheets
    for old in preview_dir.glob("sheet_*.jpg"):
        old.unlink()

    interval = int(round(float(args.interval)))
    fps_expr = f"1/{max(1, interval)}"
    # Burn timestamp ONLY onto temporary preview contact sheets (never onto raw clips)
    vf = (
        f"fps={fps_expr},"
        "scale=400:225,"
        "drawtext=fontfile='C\\:/Windows/Fonts/arial.ttf':text='%{pts\\:hms}':"
        "x=8:y=8:fontsize=22:fontcolor=yellow:box=1:boxcolor=black@0.75:boxborderw=4,"
        "tile=4x4"
    )
    out_pattern = str(preview_dir / "sheet_%03d.jpg")
    print(f"[overview] Generating contact sheets every {interval}s -> {preview_dir}")
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-skip_frame",
            "nokey",
            "-i",
            str(video_path),
            "-vf",
            vf,
            "-fps_mode",
            "vfr",
            "-q:v",
            "4",
            out_pattern,
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    sheets = sorted(preview_dir.glob("sheet_*.jpg"))
    print(f"[overview] Generated {len(sheets)} contact sheets:")
    for s in sheets:
        print(f"  - {s}")


def cmd_zoom(args):
    """Generate 1-fps contact sheets for specific MM:SS-MM:SS ranges to pinpoint exact cuts."""
    video_path = Path(args.video)
    if not video_path.exists():
        sys.exit(f"Video not found: {video_path}")

    zoom_dir = video_path.parent.parent / "preview" / "zoom"
    zoom_dir.mkdir(parents=True, exist_ok=True)

    ranges = [r.strip() for r in args.ranges.split(",") if r.strip()]
    for idx, rng in enumerate(ranges, 1):
        start_str, end_str = rng.split("-")
        start_s = parse_ts(start_str)
        end_s = parse_ts(end_str)
        dur = end_s - start_s
        if dur <= 0:
            continue
        cols = 4
        n_frames = max(1, int(math.ceil(dur)))
        rows = max(1, int(math.ceil(n_frames / cols)))
        # Offset pts by start_s so the burned preview timestamp shows true video time
        vf = (
            "fps=1,"
            "scale=400:225,"
            f"drawtext=fontfile='C\\:/Windows/Fonts/arial.ttf':text='%{{pts\\:hms\\:{int(start_s)}}}':"
            "x=8:y=8:fontsize=22:fontcolor=yellow:box=1:boxcolor=black@0.75:boxborderw=4,"
            f"tile={cols}x{rows}"
        )
        safe_rng = f"{int(start_s):04d}_{int(end_s):04d}"
        out_jpg = zoom_dir / f"zoom_{idx:02d}_{safe_rng}.jpg"
        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-ss",
                f"{start_s:.2f}",
                "-i",
                str(video_path),
                "-t",
                f"{dur:.2f}",
                "-vf",
                vf,
                "-frames:v",
                "1",
                "-update",
                "1",
                "-q:v",
                "4",
                str(out_jpg),
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        print(f"[zoom] {rng} -> {out_jpg}")


def cmd_extract(args):
    video_path = Path(args.video)
    manifest_path = Path(args.manifest)
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    with open(manifest_path, "r", encoding="utf-8") as f:
        clips = json.load(f)

    results = []
    for clip in clips:
        num = int(clip["number"])
        title = clip["title"]
        start_s = parse_ts(clip["start"])
        end_s = parse_ts(clip["end"])
        duration = round(end_s - start_s, 3)
        if duration <= 0:
            raise ValueError(f"Invalid clip duration for CLIP {num:02d}: {start_s} -> {end_s}")

        slug = sanitize_filename(title, max_len=50)
        out_file = out_dir / f"CLIP_{num:02d}_{slug}.mp4"

        if getattr(args, "skip_existing", False) and out_file.exists() and out_file.stat().st_size > 100_000:
            size_mb = out_file.stat().st_size / (1024 * 1024)
            print(f"[extract] CLIP {num:02d}: skipping existing ({out_file.name}, {size_mb:.2f} MB)")
            results.append({"number": num, "title": title, "file": str(out_file), "duration": duration, "size_mb": round(size_mb, 2)})
            continue

        # 100% RAW UNEDITED EXTRACTION: no filters, no crops, no color grading, no effects.
        # Visually lossless frame-accurate cut preserving original resolution, FPS, and audio.
        cmd = [
            "ffmpeg",
            "-y",
            "-ss",
            f"{start_s:.3f}",
            "-i",
            str(video_path),
            "-t",
            f"{duration:.3f}",
            "-map",
            "0:v:0",
            "-map",
            "0:a:0?",
            "-c:v",
            "libx264",
            "-preset",
            "superfast",
            "-crf",
            "17",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            "-movflags",
            "+faststart",
            str(out_file),
        ]
        print(f"[extract] CLIP {num:02d}: {format_ts(start_s)} -> {format_ts(end_s)} ({duration:.2f}s) -> {out_file.name}")
        subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

        size_mb = out_file.stat().st_size / (1024 * 1024)
        results.append(
            {
                "number": num,
                "title": title,
                "file": str(out_file),
                "duration": duration,
                "size_mb": round(size_mb, 2),
            }
        )

    print(f"[extract] Extracted {len(results)} raw clips successfully.")
    for r in results:
        print(f"  - CLIP {r['number']:02d}: {r['file']} ({r['duration']:.1f}s, {r['size_mb']} MB)")


def main():
    parser = argparse.ArgumentParser(description="TJR Lifestyle & Wealth Showcase Clip Finder CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    p_dl = sub.add_parser("download", help="Download a TJR YouTube video")
    p_dl.add_argument("--url", required=True, help="YouTube video URL")
    p_dl.add_argument("--base-dir", default=str(DEFAULT_BASE_DIR), help="Base output directory")
    p_dl.add_argument("--force", action="store_true", help="Re-download even if file exists")
    p_dl.set_defaults(func=cmd_download)

    p_ov = sub.add_parser("overview", help="Generate timestamped contact sheets across the full video")
    p_ov.add_argument("--video", required=True, help="Path to source video")
    p_ov.add_argument("--interval", type=float, default=6.0, help="Seconds between sampled frames (default: 6)")
    p_ov.set_defaults(func=cmd_overview)

    p_zm = sub.add_parser("zoom", help="Generate 1-fps contact sheets for candidate MM:SS-MM:SS ranges")
    p_zm.add_argument("--video", required=True, help="Path to source video")
    p_zm.add_argument("--ranges", required=True, help="Comma-separated MM:SS-MM:SS ranges")
    p_zm.set_defaults(func=cmd_zoom)

    p_ex = sub.add_parser("extract", help="Extract raw unedited clips from manifest JSON")
    p_ex.add_argument("--video", required=True, help="Path to source video")
    p_ex.add_argument("--manifest", required=True, help="Path to clips manifest JSON")
    p_ex.add_argument("--out-dir", required=True, help="Directory to save raw clips")
    p_ex.add_argument("--skip-existing", action="store_true", help="Skip clips that already exist")
    p_ex.set_defaults(func=cmd_extract)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
