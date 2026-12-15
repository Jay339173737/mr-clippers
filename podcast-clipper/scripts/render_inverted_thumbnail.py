#!/usr/bin/env python3
"""Composite crisp Poppins ExtraBold RGB-inverted topic text onto a portrait thumbnail base."""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

DEFAULT_FONT = r"C:\Users\jayro\AppData\Local\Microsoft\Windows\Fonts\Poppins-ExtraBold.ttf"
FALLBACK_FONTS = [
    r"C:\Windows\Fonts\segoeuib.ttf",
    r"C:\Windows\Fonts\arialbd.ttf",
]


def require_bin(name: str) -> str:
    """Return full binary path or exit."""
    path = shutil.which(name)
    if not path:
        sys.exit(f"Error: required tool '{name}' was not found on PATH.")
    return path


def resolve_font(font_arg: str) -> Path:
    """Return requested font or a verified Windows fallback."""
    for candidate in [Path(font_arg)] + [Path(f) for f in FALLBACK_FONTS]:
        if candidate.exists():
            return candidate
    sys.exit("Error: no usable TTF font found.")


def escape_ff_path(path: Path) -> str:
    """Escape a Windows path for FFmpeg filter options."""
    return str(path.resolve()).replace("\\", "/").replace(":", r"\:").replace("'", r"\'")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Composite inverted Poppins ExtraBold topic text onto a studio thumbnail."
    )
    parser.add_argument("--base", required=True, help="Textless AI studio portrait base image.")
    parser.add_argument("--text", required=True, help="Topic text (use \\n for 2 lines).")
    parser.add_argument("--output", required=True, help="Output PNG file path.")
    parser.add_argument("--width", type=int, default=1080, help="Target width. Default: 1080.")
    parser.add_argument("--height", type=int, default=1920, help="Target height. Default: 1920.")
    parser.add_argument("--fontsize", type=int, default=126, help="Font size. Default: 126.")
    parser.add_argument("--line-spacing", type=int, default=-14, help="Line spacing. Default: -14.")
    parser.add_argument("--y", type=int, default=495, help="Top Y position in pixels. Default: 495.")
    parser.add_argument("--font", default=DEFAULT_FONT, help="TTF font path.")
    parser.add_argument(
        "--keep-case",
        action="store_true",
        help="Preserve original letter casing instead of forcing lowercase.",
    )
    args = parser.parse_args()

    ffmpeg_bin = require_bin("ffmpeg")
    ffprobe_bin = require_bin("ffprobe")

    base_path = Path(args.base).expanduser().resolve()
    if not base_path.exists():
        sys.exit(f"Error: base image not found: {base_path}")
    out_path = Path(args.output).expanduser().resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    font_path = resolve_font(args.font)

    text_norm = args.text.replace("\\n", "\n").strip()
    if not args.keep_case:
        text_norm = text_norm.lower()

    with tempfile.TemporaryDirectory(prefix="inv_thumb_") as tmp:
        txt_file = Path(tmp) / "headline.txt"
        txt_file.write_text(text_norm, encoding="utf-8", newline="\n")

        fc = (
            f"[0:v]scale={args.width}:{args.height}:force_original_aspect_ratio=increase:flags=lanczos,"
            f"crop={args.width}:{args.height},format=gbrp[base];"
            f"color=c=black:s={args.width}x{args.height}:d=0.1,"
            f"drawtext=fontfile='{escape_ff_path(font_path)}':textfile='{escape_ff_path(txt_file)}':"
            f"expansion=none:fontsize={args.fontsize}:fontcolor=white:line_spacing={args.line_spacing}:"
            f"x=(w-text_w)/2:y={args.y},format=gbrp[mask];"
            f"[base][mask]blend=all_mode=difference,format=rgb24[out]"
        )
        res = subprocess.run(
            [
                ffmpeg_bin,
                "-y",
                "-i",
                str(base_path),
                "-filter_complex",
                fc,
                "-map",
                "[out]",
                "-frames:v",
                "1",
                str(out_path),
            ],
            capture_output=True,
            text=True,
        )
        if res.returncode != 0:
            print(res.stderr, file=sys.stderr)
            sys.exit(f"FFmpeg thumbnail composite failed with code {res.returncode}")

    probe = subprocess.run(
        [
            ffprobe_bin,
            "-v",
            "error",
            "-select_streams",
            "v:0",
            "-show_entries",
            "stream=width,height,pix_fmt",
            "-of",
            "csv=p=0",
            str(out_path),
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    print(f"Rendered thumbnail: {out_path} ({probe.stdout.strip()})")


if __name__ == "__main__":
    main()
