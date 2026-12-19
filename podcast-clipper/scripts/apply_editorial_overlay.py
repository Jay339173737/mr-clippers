#!/usr/bin/env python3
"""Apply non-destructive editorial branding & minimal lowercase subtitles onto a user-edited Short.

Preserves 100% of the source video's cuts, B-roll, timing, music, and SFX (`-c:a copy`).
Approved Editorial Profile + Dark-Mode Vermilion (#E5484D) Spec:
  - Real circular profile avatar + @handle + verified badge (left-aligned at x=108, y=355)
  - Static 2-line left-aligned Poppins SemiBold sentence-case headline (y=468) with #E5484D keywords
  - Centered 1-2 word all-lowercase bold subtitles (y=1180) with soft black drop shadow and optional climax pop
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageDraw, ImageFont

SKILL_ROOT = Path(__file__).resolve().parent.parent
_LOCAL_APPDATA = Path(os.environ.get("LOCALAPPDATA", r"C:\Users\jayro\AppData\Local"))
DEFAULT_AVATAR = (
    _LOCAL_APPDATA
    / "CapCut"
    / "User Data"
    / "Presets"
    / "Combination"
    / "Resources"
    / "c000e74334afaf146e9c9ca5656e666d.jpg"
)
DEFAULT_BADGE = (
    _LOCAL_APPDATA
    / "CapCut"
    / "User Data"
    / "Presets"
    / "Combination"
    / "Resources"
    / "ab984babbeffb9ebe0e608d461f6734a.jpg"
)

sys.path.insert(0, str(Path(__file__).resolve().parent))
from brand_profiles import resolve_brand  # noqa: E402


def find_font(candidates: list[str]) -> Path:
    for cand in candidates:
        p = Path(os.path.expandvars(cand))
        if p.exists():
            return p
    raise FileNotFoundError(f"None of the candidate fonts exist: {candidates}")


def hex_to_ass_bgr(hex_color: str) -> str:
    h = hex_color.strip().lstrip("#")
    if len(h) != 6:
        return "&H00FFFFFF"
    r, g, b = h[0:2], h[2:4], h[4:6]
    return f"&H00{b.upper()}{g.upper()}{r.upper()}"


def format_ass_time(seconds: float) -> str:
    seconds = max(0.0, float(seconds))
    h = int(seconds // 3600)
    m = int((seconds % 3600) // 60)
    s = int(seconds % 60)
    cs = int(round((seconds - int(seconds)) * 100))
    if cs >= 100:
        s += 1
        cs = 0
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def load_circular_avatar(path: Path, size: int = 76) -> Image.Image | None:
    if not path.exists():
        return None
    av = Image.open(path).convert("RGBA").resize((size, size), Image.Resampling.LANCZOS)
    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).ellipse((0, 0, size - 1, size - 1), fill=255)
    out = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    out.paste(av, (0, 0), mask)
    return out


def load_clean_badge(path: Path, size: int = 30) -> Image.Image | None:
    if not path.exists():
        return None
    bg = Image.open(path).convert("RGBA").resize((size, size), Image.Resampling.LANCZOS)
    ba = np.array(bg)
    is_dark = (ba[:, :, 0] < 25) & (ba[:, :, 1] < 25) & (ba[:, :, 2] < 25)
    ba[is_dark, 3] = 0
    return Image.fromarray(ba)


def render_top_overlay_png(
    out_path: Path,
    headline_lines: list[str],
    highlight_words: set[str],
    handle: str,
    accent_hex: str,
    avatar_path: Path | None = None,
    badge_path: Path | None = None,
    width: int = 1080,
    height: int = 1920,
    x_left: int = 108,
    y_profile: int = 355,
    y_head: int = 468,
    head_size: int = 52,
    line_step: int = 70,
) -> Path:
    poppins_sb = find_font([
        r"%LOCALAPPDATA%\Microsoft\Windows\Fonts\Poppins-SemiBold.ttf",
        r"C:\Windows\Fonts\Poppins-SemiBold.ttf",
        r"C:\Windows\Fonts\segoeuib.ttf",
        r"C:\Windows\Fonts\arialbd.ttf",
    ])
    handle_font_path = find_font([
        str(SKILL_ROOT / "assets" / "fonts" / "TikTokSans-SemiBold.ttf"),
        str(SKILL_ROOT / "assets" / "fonts" / "Inter-SemiBold.ttf"),
        r"%LOCALAPPDATA%\Microsoft\Windows\Fonts\Poppins-SemiBold.ttf",
        r"C:\Windows\Fonts\segoeuib.ttf",
    ])

    f_head = ImageFont.truetype(str(poppins_sb), head_size)
    f_handle = ImageFont.truetype(str(handle_font_path), 32)

    canvas = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(canvas)

    # Profile header row: circular avatar + @handle + verified badge
    cur_x = x_left
    av_size = 76
    av_img = load_circular_avatar(avatar_path, size=av_size) if avatar_path else None
    if av_img is not None:
        canvas.alpha_composite(av_img, (cur_x, y_profile))
        cur_x += av_size + 18

    if handle:
        draw.text((cur_x, y_profile + 18), handle, font=f_handle, fill="#FFFFFF")
        hb = draw.textbbox((0, 0), handle, font=f_handle)
        cur_x += (hb[2] - hb[0]) + 10

    bd_img = load_clean_badge(badge_path, size=30) if badge_path else None
    if bd_img is not None:
        canvas.alpha_composite(bd_img, (cur_x, y_profile + 23))

    norm_hl = {w.strip().lower().strip(".,!?;:\"'") for w in highlight_words if w.strip()}

    for line_idx, line in enumerate(headline_lines[:2]):
        y = y_head + line_idx * line_step
        lx = x_left
        tokens = re.findall(r"\S+\s*", line)
        for tok in tokens:
            clean = tok.strip().lower().strip(".,!?;:\"'")
            color = accent_hex if clean in norm_hl else "#FFFFFF"
            draw.text((lx, y), tok, font=f_head, fill=color)
            bbox = draw.textbbox((0, 0), tok, font=f_head)
            lx += bbox[2] - bbox[0]

    canvas.save(out_path)
    return out_path


def group_words_into_beats(words: list[dict[str, Any]], max_words: int = 2, max_chars: int = 16) -> list[dict[str, Any]]:
    """Group word timestamps into crisp 1-2 word single-line lowercase beats."""
    beats: list[dict[str, Any]] = []
    buf: list[dict[str, Any]] = []

    def flush() -> None:
        nonlocal buf
        if not buf:
            return
        text = " ".join(w["word"].strip() for w in buf).strip().lower()
        beats.append({
            "text": text,
            "start": float(buf[0]["start"]),
            "end": float(buf[-1]["end"]),
            "words": [w["word"].strip().lower().strip(".,!?;:\"'") for w in buf],
        })
        buf = []

    for w in words:
        token = str(w.get("word") or "").strip()
        if not token:
            continue
        candidate_len = sum(len(x["word"].strip()) for x in buf) + len(token) + len(buf)
        gap = (float(w["start"]) - float(buf[-1]["end"])) if buf else 0.0
        if buf and (len(buf) >= max_words or candidate_len > max_chars or gap > 0.35):
            flush()
        buf.append(w)
        if token.endswith((".", "!", "?", ",")):
            flush()
    flush()
    return beats


def write_minimal_ass(
    out_path: Path,
    beats: list[dict[str, Any]],
    accent_hex: str,
    climax_words: set[str],
    y_pos: int = 1180,
    font_name: str = "Poppins ExtraBold",
    font_size: int = 82,
) -> Path:
    norm_climax = {w.strip().lower().strip(".,!?;:\"'") for w in climax_words if w.strip()}
    accent_ass = hex_to_ass_bgr(accent_hex)

    # Crisp dark outline (4.0px) + strong soft drop shadow (4.5px) guarantees legibility even on pure white clothing
    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: MinimalSub,{font_name},{font_size},&H00FFFFFF,&H00FFFFFF,&H10000000,&H55000000,-1,0,0,0,100,100,-1,0,1,4.0,4.5,5,80,80,0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    lines = [header]
    for b in beats:
        start_s = format_ass_time(b["start"])
        end_s = format_ass_time(max(b["end"], b["start"] + 0.12))
        is_climax = any(w in norm_climax for w in b["words"])
        color_tag = f"\\c{accent_ass}" if is_climax else ""
        text = b["text"].replace("{", "(").replace("}", ")")
        lines.append(
            f"Dialogue: 0,{start_s},{end_s},MinimalSub,,0,0,0,,{{\\an5\\pos(540,{y_pos})\\blur0.8{color_tag}}}{text}\n"
        )
    out_path.write_text("".join(lines), encoding="utf-8")
    return out_path


def transcribe_words(video_path: Path, model_size: str = "small") -> list[dict[str, Any]]:
    from faster_whisper import WhisperModel  # type: ignore

    model = WhisperModel(model_size, device="cpu", compute_type="int8")
    segments, _ = model.transcribe(str(video_path), word_timestamps=True, vad_filter=True)
    words: list[dict[str, Any]] = []
    for seg in segments:
        for w in (seg.words or []):
            words.append({"word": w.word, "start": float(w.start), "end": float(w.end)})
    return words


def main() -> int:
    parser = argparse.ArgumentParser(description="Apply editorial branding & minimal subtitles without altering edits/audio.")
    parser.add_argument("--input", required=True, help="Path to user-edited 1080x1920 video.")
    parser.add_argument("--output", required=True, help="Output MP4 path.")
    parser.add_argument("--brand", default="legacy", help="Brand profile ID in local_brand.json.")
    parser.add_argument("--headline", required=True, help="Exact onscreen headline text (use \\n for 2nd line).")
    parser.add_argument("--highlight-words", default="", help="Comma-separated headline words to tint with brand accent.")
    parser.add_argument("--climax-words", default="", help="Comma-separated spoken words to tint with brand accent.")
    parser.add_argument("--words-json", default="", help="Optional pre-transcribed word-level JSON path.")
    parser.add_argument("--whisper-model", default="small", help="faster-whisper model size if transcribing.")
    parser.add_argument("--y-profile", type=int, default=355, help="Top Y coordinate of profile header.")
    parser.add_argument("--y-head", type=int, default=468, help="Top Y coordinate of headline.")
    parser.add_argument("--y-sub", type=int, default=1180, help="Center Y coordinate of spoken subtitles.")
    args = parser.parse_args()

    in_path = Path(args.input).resolve()
    out_path = Path(args.output).resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)

    brand = resolve_brand(SKILL_ROOT, args.brand)
    accent = brand["accent_color"]
    handle = brand["handle"]
    avatar_p = Path(brand["avatar"]).resolve() if brand.get("avatar") else DEFAULT_AVATAR
    badge_raw = brand.get("badge", "").strip()
    badge_p = None if badge_raw.lower() == "none" else (Path(badge_raw).resolve() if badge_raw else DEFAULT_BADGE)

    headline_lines = [ln.strip() for ln in args.headline.replace("\\n", "\n").splitlines() if ln.strip()]
    hl_words = {w.strip() for w in args.highlight_words.split(",") if w.strip()}
    climax_words = {w.strip() for w in args.climax_words.split(",") if w.strip()}

    if args.words_json:
        raw = json.loads(Path(args.words_json).read_text(encoding="utf-8"))
        words = raw.get("words", raw) if isinstance(raw, dict) else raw
    else:
        words = transcribe_words(in_path, model_size=args.whisper_model)

    beats = group_words_into_beats(words, max_words=2, max_chars=16)

    with tempfile.TemporaryDirectory(prefix="editorial_overlay_") as tmp:
        tmp_dir = Path(tmp)
        overlay_png = render_top_overlay_png(
            tmp_dir / "top_overlay.png",
            headline_lines=headline_lines,
            highlight_words=hl_words,
            handle=handle,
            accent_hex=accent,
            avatar_path=avatar_p,
            badge_path=badge_p,
            y_profile=args.y_profile,
            y_head=args.y_head,
        )
        ass_file = write_minimal_ass(
            tmp_dir / "subs.ass",
            beats=beats,
            accent_hex=accent,
            climax_words=climax_words,
            y_pos=args.y_sub,
        )
        ass_escaped = str(ass_file).replace("\\", "/").replace(":", "\\:")
        fonts_dir = _LOCAL_APPDATA / "Microsoft" / "Windows" / "Fonts"
        if fonts_dir.exists():
            fonts_escaped = str(fonts_dir).replace("\\", "/").replace(":", "\\:")
            ass_filter = f"ass='{ass_escaped}':fontsdir='{fonts_escaped}'"
        else:
            ass_filter = f"ass='{ass_escaped}'"
        filter_complex = f"[0:v][1:v]overlay=0:0:shortest=1[ov];[ov]{ass_filter}[vout]"

        cmd = [
            "ffmpeg", "-y",
            "-i", str(in_path),
            "-loop", "1", "-i", str(overlay_png),
            "-filter_complex", filter_complex,
            "-map", "[vout]",
            "-map", "0:a?",
            "-c:v", "libx264", "-preset", "medium", "-crf", "17", "-pix_fmt", "yuv420p",
            "-c:a", "copy",
            "-movflags", "+faststart",
            str(out_path),
        ]
        subprocess.run(cmd, check=True)

    print(f"Rendered editorial overlay cleanly -> {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
