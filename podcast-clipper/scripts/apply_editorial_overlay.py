#!/usr/bin/env python3
"""Apply non-destructive editorial branding & prominent Poppins Bold subtitles onto a user-edited Short.

Preserves 100% of the source video's cuts, B-roll, timing, music, and SFX (`-c:a copy`).
Approved Editorial Profile + Dark-Mode Vermilion (#E5484D) Spec:
  - Clean circular profile avatar (84x84, square center-cropped, zero distortion) + @handle + white-free verified badge
  - Static 2-line left-aligned Poppins SemiBold sentence-case headline (x=108, y=468) with #E5484D keywords
  - Video fitted cleanly into a 1080x785 window at (0, 705) on pure #000000 canvas (zero stretching/distortion)
  - Prominent centered 1-2 word lowercase Poppins Bold (70px) subtitles with crisp dark outline + shadow for high contrast
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
from collections import deque
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageDraw, ImageFont

SKILL_ROOT = Path(__file__).resolve().parent.parent
ASSETS_FONTS = SKILL_ROOT / "assets" / "fonts"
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

CANVAS_W = 1080
CANVAS_H = 1920
WIN_W = 1080
WIN_H = 785
WIN_Y = 705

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


def probe_video_info(video_path: Path) -> tuple[int, int, str]:
    cmd = [
        "ffprobe", "-v", "error",
        "-select_streams", "v:0",
        "-show_entries", "stream=width,height,r_frame_rate",
        "-of", "csv=p=0:s=,",
        str(video_path),
    ]
    out = subprocess.check_output(cmd, text=True).strip()
    w_s, h_s, fps_s = out.splitlines()[0].split(",")
    return int(w_s), int(h_s), (fps_s.strip() or "30")


def load_circular_avatar(path: Path, size: int = 84) -> Image.Image | None:
    """Center-crop to 1:1 square first (zero stretching), then apply 4x supersampled anti-aliased circular mask."""
    if not path.exists():
        return None
    av = Image.open(path).convert("RGBA")
    w, h = av.size
    side = min(w, h)
    # Trim 2% inset to eliminate any JPEG border artifacts while keeping 1:1 aspect ratio
    crop_side = max(1, int(round(side * 0.96)))
    left = (w - crop_side) // 2
    top = (h - crop_side) // 2
    av = av.crop((left, top, left + crop_side, top + crop_side))

    ss = size * 4
    av_hi = av.resize((ss, ss), Image.Resampling.LANCZOS)
    mask_hi = Image.new("L", (ss, ss), 0)
    ImageDraw.Draw(mask_hi).ellipse((2, 2, ss - 3, ss - 3), fill=255)
    out_hi = Image.new("RGBA", (ss, ss), (0, 0, 0, 0))
    out_hi.paste(av_hi, (0, 0), mask_hi)
    return out_hi.resize((size, size), Image.Resampling.LANCZOS)


def load_clean_badge(path: Path, size: int = 32) -> Image.Image | None:
    """Strip white or black outer square background via border flood-fill, preserving the interior checkmark."""
    if not path.exists():
        return None
    work_sz = 256
    im = Image.open(path).convert("RGBA").resize((work_sz, work_sz), Image.Resampling.LANCZOS)
    arr = np.array(im)
    rgb = arr[:, :, :3].astype(np.int16)

    # Detect whether corners are light (white JPEG bg) or dark (black bg)
    corner_lum = int(rgb[2, 2].mean())
    if corner_lum > 180:
        is_bg = (rgb[:, :, 0] > 215) & (rgb[:, :, 1] > 215) & (rgb[:, :, 2] > 215)
    else:
        is_bg = (rgb[:, :, 0] < 35) & (rgb[:, :, 1] < 35) & (rgb[:, :, 2] < 35)

    h, w = is_bg.shape
    visited = np.zeros((h, w), dtype=bool)
    q: deque[tuple[int, int]] = deque()
    for x in range(w):
        if is_bg[0, x]:
            visited[0, x] = True
            q.append((0, x))
        if is_bg[h - 1, x]:
            visited[h - 1, x] = True
            q.append((h - 1, x))
    for y in range(h):
        if is_bg[y, 0] and not visited[y, 0]:
            visited[y, 0] = True
            q.append((y, 0))
        if is_bg[y, w - 1] and not visited[y, w - 1]:
            visited[y, w - 1] = True
            q.append((y, w - 1))

    while q:
        cy, cx = q.popleft()
        for ny, nx in ((cy - 1, cx), (cy + 1, cx), (cy, cx - 1), (cy, cx + 1)):
            if 0 <= ny < h and 0 <= nx < w and not visited[ny, nx] and is_bg[ny, nx]:
                visited[ny, nx] = True
                q.append((ny, nx))

    arr[visited, 3] = 0

    # Trim tight bounding box of the visible badge + slight circular anti-alias shave (removes 1px white fringe)
    ys, xs = np.where(arr[:, :, 3] > 20)
    if len(ys) == 0:
        return None
    crop = Image.fromarray(arr[ys.min():ys.max() + 1, xs.min():xs.max() + 1])
    cw, ch = crop.size
    mask = Image.new("L", (cw, ch), 0)
    inset = max(2, int(round(min(cw, ch) * 0.025)))
    ImageDraw.Draw(mask).ellipse((inset, inset, cw - 1 - inset, ch - 1 - inset), fill=255)
    clean = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
    clean.paste(crop, (0, 0), mask)
    return clean.resize((size, size), Image.Resampling.LANCZOS)


def render_top_overlay_png(
    out_path: Path,
    headline_lines: list[str],
    highlight_words: set[str],
    handle: str,
    accent_hex: str,
    avatar_path: Path | None = None,
    badge_path: Path | None = None,
    width: int = CANVAS_W,
    height: int = CANVAS_H,
    x_left: int = 108,
    y_profile: int = 330,
    y_head: int = 450,
    head_size: int = 60,
    line_step: int = 78,
) -> Path:
    head_font_path = find_font([
        str(ASSETS_FONTS / "YDGothic 160 Pro.ttf"),
        r"%LOCALAPPDATA%\Microsoft\Windows\Fonts\Poppins-SemiBold.ttf",
        str(ASSETS_FONTS / "Poppins-Bold.ttf"),
        r"C:\Windows\Fonts\Poppins-SemiBold.ttf",
        r"C:\Windows\Fonts\segoeuib.ttf",
        r"C:\Windows\Fonts\arialbd.ttf",
    ])
    handle_font_path = find_font([
        str(ASSETS_FONTS / "TikTokSans-SemiBold.ttf"),
        str(ASSETS_FONTS / "Inter-SemiBold.ttf"),
        r"%LOCALAPPDATA%\Microsoft\Windows\Fonts\Poppins-SemiBold.ttf",
        r"C:\Windows\Fonts\segoeuib.ttf",
    ])

    f_head = ImageFont.truetype(str(head_font_path), head_size)
    f_handle = ImageFont.truetype(str(handle_font_path), 34)

    canvas = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(canvas)

    # Profile header row: 84x84 circular avatar + vertically centered @handle + white-free verified badge
    cur_x = x_left
    av_size = 84
    center_y = y_profile + av_size // 2

    av_img = load_circular_avatar(avatar_path, size=av_size) if avatar_path else None
    if av_img is not None:
        canvas.alpha_composite(av_img, (cur_x, y_profile))
        cur_x += av_size + 20

    if handle:
        hb = draw.textbbox((0, 0), handle, font=f_handle)
        th = hb[3] - hb[1]
        ty = center_y - th // 2 - hb[1]
        draw.text((cur_x, ty), handle, font=f_handle, fill="#FFFFFF")
        cur_x += (hb[2] - hb[0]) + 10

    bd_size = 32
    bd_img = load_clean_badge(badge_path, size=bd_size) if badge_path else None
    if bd_img is not None:
        canvas.alpha_composite(bd_img, (cur_x, center_y - bd_size // 2))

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
    y_pos: int = 1230,
    font_name: str = "YDGO16",
    font_size: int = 84,
) -> Path:
    """Write prominent YDGothic 100 Pro (160 Pro) captions with crisp dark outline + drop shadow."""
    norm_climax = {w.strip().lower().strip(".,!?;:\"'") for w in climax_words if w.strip()}
    accent_ass = hex_to_ass_bgr(accent_hex)

    # BorderStyle=1, Bold=0 (YDGothic 160 Pro is natively bold weight 160), Outline=3.5 black, Shadow=4 deep shadow
    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: MinimalSub,{font_name},{font_size},&H00FFFFFF,&H00FFFFFF,&H18000000,&H90000000,0,0,0,0,100,100,-1,0,1,3.5,4,5,80,80,0,1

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
            f"Dialogue: 0,{start_s},{end_s},MinimalSub,,0,0,0,,{{\\an5\\pos(540,{y_pos})\\blur0.6{color_tag}}}{text}\n"
        )
    out_path.write_text("".join(lines), encoding="utf-8")
    return out_path


def build_window_filter(src_w: int, src_h: int, fps_str: str, fit_window: bool, crop_y_frac: float = 0.50) -> str:
    """Build aspect-ratio-preserving FFmpeg video placement matching the 1080x785 window at y=705."""
    if not fit_window:
        return "[0:v]scale=1080:1920:force_original_aspect_ratio=decrease,pad=1080:1920:(ow-iw)/2:(oh-ih)/2:black[base]"

    # Scale preserving original aspect ratio so the footage covers 1080x785 cleanly, then crop without distortion
    if src_w >= src_h:
        # Landscape / square input -> scale height/width to cover 1080x785 and center-crop
        vid_chain = (
            f"[0:v]scale={WIN_W}:{WIN_H}:force_original_aspect_ratio=increase:flags=lanczos,"
            f"crop={WIN_W}:{WIN_H}:(iw-{WIN_W})/2:(ih-{WIN_H})*{crop_y_frac:.3f}[win]"
        )
    else:
        # Vertical input -> scale width to 1080 preserving exact aspect ratio, then crop 1080x785 vertically
        vid_chain = (
            f"[0:v]scale={WIN_W}:-2:flags=lanczos,"
            f"crop={WIN_W}:{WIN_H}:0:max(0\\,min(ih-{WIN_H}\\,(ih-{WIN_H})*{crop_y_frac:.3f}))[win]"
        )

    return (
        f"color=c=black:s={CANVAS_W}x{CANVAS_H}:r={fps_str}[bg];"
        f"{vid_chain};"
        f"[bg][win]overlay=0:{WIN_Y}:shortest=1[base]"
    )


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
    parser = argparse.ArgumentParser(description="Apply editorial branding & prominent Poppins Bold subtitles without altering edits/audio.")
    parser.add_argument("--input", required=True, help="Path to user-edited video.")
    parser.add_argument("--output", required=True, help="Output MP4 path.")
    parser.add_argument("--brand", default="legacy", help="Brand profile ID in local_brand.json.")
    parser.add_argument("--headline", required=True, help="Exact onscreen headline text (use \\n for 2nd line).")
    parser.add_argument("--highlight-words", default="", help="Comma-separated headline words to tint with brand accent.")
    parser.add_argument("--climax-words", default="", help="Comma-separated spoken words to tint with brand accent.")
    parser.add_argument("--words-json", default="", help="Optional pre-transcribed word-level JSON path.")
    parser.add_argument("--whisper-model", default="small", help="faster-whisper model size if transcribing.")
    parser.add_argument("--y-profile", type=int, default=330, help="Top Y coordinate of profile header.")
    parser.add_argument("--y-head", type=int, default=450, help="Top Y coordinate of headline.")
    parser.add_argument("--y-sub", type=int, default=1230, help="Center Y coordinate of spoken subtitles.")
    parser.add_argument("--sub-size", type=int, default=84, help="Poppins Bold subtitle font size.")
    parser.add_argument("--crop-y", type=float, default=0.50, help="Vertical crop anchor (0.0=top, 0.5=center, 1.0=bottom) when fitting into 1080x785 window.")
    parser.add_argument("--no-fit-window", action="store_true", help="Skip 1080x785 window placement and keep input canvas as-is.")
    args = parser.parse_args()

    in_path = Path(args.input).resolve()
    out_path = Path(args.output).resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)

    src_w, src_h, src_fps = probe_video_info(in_path)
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
            font_name="YDGO16",
            font_size=args.sub_size,
        )
        ass_escaped = str(ass_file).replace("\\", "/").replace(":", "\\:")
        fonts_escaped = str(ASSETS_FONTS).replace("\\", "/").replace(":", "\\:")
        win_filter = build_window_filter(src_w, src_h, src_fps, fit_window=not args.no_fit_window, crop_y_frac=args.crop_y)
        filter_complex = (
            f"{win_filter};"
            f"[base][1:v]overlay=0:0:shortest=1[ov];"
            f"[ov]ass='{ass_escaped}':fontsdir='{fonts_escaped}'[vout]"
        )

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
