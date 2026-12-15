#!/usr/bin/env python3
"""Generate crisp RGBA overlay PNGs (red_ring, red_arrow, orange_badge) via FFmpeg."""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

DEFAULT_OUT_DIR = Path(__file__).resolve().parent.parent / "assets" / "overlays"


def require_bin(name: str) -> str:
    """Return full binary path or exit."""
    path = shutil.which(name)
    if not path:
        sys.exit(f"Error: required tool '{name}' was not found on PATH.")
    return path


def run_ffmpeg(cmd: list[str]) -> None:
    """Run FFmpeg and raise a clear error if it fails."""
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        sys.exit(f"FFmpeg failed:\n{res.stderr}")


def ensure_assets(out_dir: Path | None = None) -> dict[str, Path]:
    """Generate missing overlay PNGs idempotently and return their paths."""
    target = (out_dir or DEFAULT_OUT_DIR).resolve()
    target.mkdir(parents=True, exist_ok=True)
    ffmpeg_bin = require_bin("ffmpeg")

    ring_path = target / "red_ring.png"
    arrow_path = target / "red_arrow.png"
    badge_path = target / "orange_badge.png"

    if not ring_path.exists():
        # 400x400 crisp red ring with dark outer shadow edge for visibility on bright backgrounds
        ring_alpha = (
            "if(lt(abs(hypot(X-199.5,Y-199.5)-182),11),"
            "clip(round((11-abs(hypot(X-199.5,Y-199.5)-182))*140),0,255),0)"
        )
        run_ffmpeg([
            ffmpeg_bin, "-y", "-f", "lavfi",
            "-i", "color=c=0xFF1A1A:s=400x400:d=0.04",
            "-vf", f"format=rgba,geq=r='r(X,Y)':g='g(X,Y)':b='b(X,Y)':a='{ring_alpha}'",
            "-frames:v", "1", "-pix_fmt", "rgba", str(ring_path),
        ])

    if not arrow_path.exists():
        # 380x170 LEFT-pointing red arrow with 6px dark #9B0000 border
        # Outer dark shape: triangle tip (2,85), base x=154 y=0..170; shaft x=134..378 y=49..121
        outer_cond = (
            "((gte(X,2)*lte(X,154)*lte(abs(Y-85),(X-2)*85/152))+"
            "(gte(X,134)*lte(X,378)*gte(Y,49)*lte(Y,121)))"
        )
        # Inner bright #FF1A1A shape inset by ~6px
        inner_cond = (
            "((gte(X,12)*lte(X,148)*lte(abs(Y-85),(X-12)*74/136))+"
            "(gte(X,140)*lte(X,372)*gte(Y,55)*lte(Y,115)))"
        )
        fc = (
            f"color=c=0x9B0000:s=380x170:d=0.04,format=rgba,"
            f"geq=r='r(X,Y)':g='g(X,Y)':b='b(X,Y)':a='if(gt({outer_cond},0),255,0)'[dark];"
            f"color=c=0xFF1A1A:s=380x170:d=0.04,format=rgba,"
            f"geq=r='r(X,Y)':g='g(X,Y)':b='b(X,Y)':a='if(gt({inner_cond},0),255,0)'[bright];"
            f"[dark][bright]overlay=0:0:format=auto"
        )
        run_ffmpeg([
            ffmpeg_bin, "-y", "-filter_complex", fc,
            "-frames:v", "1", "-pix_fmt", "rgba", str(arrow_path),
        ])

    if not badge_path.exists():
        # 120x120 orange circle (#FF8A00) with 5px darker #7A3500 border
        fc = (
            "color=c=0x7A3500:s=120x120:d=0.04,format=rgba,"
            "geq=r='r(X,Y)':g='g(X,Y)':b='b(X,Y)':"
            "a='clip(round((57-hypot(X-59.5,Y-59.5))*255),0,255)'[outer];"
            "color=c=0xFF8A00:s=120x120:d=0.04,format=rgba,"
            "geq=r='r(X,Y)':g='g(X,Y)':b='b(X,Y)':"
            "a='clip(round((52-hypot(X-59.5,Y-59.5))*255),0,255)'[inner];"
            "[outer][inner]overlay=0:0:format=auto"
        )
        run_ffmpeg([
            ffmpeg_bin, "-y", "-filter_complex", fc,
            "-frames:v", "1", "-pix_fmt", "rgba", str(badge_path),
        ])

    return {
        "red_ring": ring_path,
        "red_arrow": arrow_path,
        "orange_badge": badge_path,
    }


def main() -> None:
    assets = ensure_assets()
    for name, path in assets.items():
        print(f"{name}: {path} ({path.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
