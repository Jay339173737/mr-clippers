#!/usr/bin/env python3
"""Apply non-destructive Tweet-Card branding & Coolvetica Rg dual-speaker subtitles onto a user-edited Short.

Preserves 100% of the source video's cuts, B-roll, timing, FPS, music, and SFX (`-c:a copy`).
Approved Tweet-Card + Coolvetica Rg Format (1080x1920):
  - Pure #000000 canvas
  - Circular 148x148 avatar at (80, 249) — 1:1 center-cropped, 4x supersampled anti-aliased circle
  - Display name (`Roboto Bold 52px`, #FFFFFF) at x=256, cap-top y=279
  - Vector 8-lobe scalloped blue verified badge (52x52, #41B0FB, crisp white checkmark, zero white box)
  - Handle (`Roboto Regular 38px`, #A5A5A5) at x=256, top y=341
  - Right-side menu dots `...` (11px dia., 26px spacing, #A1A1A1) at centroids (906/932/958, 303)
  - 2-line post body (`Poppins Regular 38px`, #FFFFFF body, #72AEDB `#Hashtag`) at x=91, y=457/515
  - Video window: 1080x863 (5:4 aspect ratio) at y=613..1476, preserving original aspect ratio
  - Spoken captions: `Coolvetica Rg.otf` (`Coolvetica`, 75px, 0px tracking), centered at x=540, visual center y=1177
    (baseline ~1202), natural sentence case + full punctuation, 1-3 words single-line, 1-frame hard cuts,
    0px hard stroke + soft black Gaussian drop shadow. Speaker 1 = #FFFFFF, Speaker 2 = #FFFF00.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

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

# Exact measured 1080x1920 layout constants
CANVAS_W = 1080
CANVAS_H = 1920

AVATAR_X, AVATAR_Y, AVATAR_D = 80, 249, 148
NAME_X, NAME_CAP_TOP_Y, NAME_FONT_SIZE = 256, 279, 52
BADGE_GAP, BADGE_D = 25, 52
BADGE_BLUE = (65, 176, 251)        # #41B0FB
HANDLE_X, HANDLE_TOP_Y, HANDLE_FONT_SIZE = 256, 341, 38
HANDLE_COLOR = (165, 165, 165)     # #A5A5A5
DOT_CY, DOT_D = 303, 11
DOT_CENTERS_X = (906, 932, 958)
DOT_COLOR = (161, 161, 161)        # #A1A1A1

BODY_X = 91
BODY_L1_TOP_Y, BODY_L2_TOP_Y = 457, 515
BODY_FONT_SIZE = 38
BODY_WHITE = "#FFFFFF"
DEFAULT_HASHTAG_HEX = "#72AEDB"

WIN_W, WIN_H, WIN_Y = 1080, 863, 613

CAP_FONT_NAME = "Coolvetica"
CAP_FONT_SIZE = 75
CAP_CENTER_Y = 1177
CAP_WHITE_HEX = "#FFFFFF"
CAP_YELLOW_HEX = "#FFFF00"

sys.path.insert(0, str(Path(__file__).resolve().parent))
from brand_profiles import resolve_brand  # noqa: E402


def find_font(candidates: list[str]) -> Path:
    for cand in candidates:
        p = Path(os.path.expandvars(cand))
        if p.exists():
            return p
    raise FileNotFoundError(f"None of the candidate fonts exist: {candidates}")


def load_roboto_bold(size: int) -> ImageFont.FreeTypeFont:
    var_path = ASSETS_FONTS / "Roboto[wdth,wght].ttf"
    if var_path.exists():
        f = ImageFont.truetype(str(var_path), size)
        try:
            f.set_variation_by_axes([700, 100])
        except Exception:
            pass
        return f
    p = find_font([
        str(ASSETS_FONTS / "Inter-SemiBold.ttf"),
        str(ASSETS_FONTS / "Poppins-Bold.ttf"),
        r"C:\Windows\Fonts\segoeuib.ttf",
        r"C:\Windows\Fonts\arialbd.ttf",
    ])
    return ImageFont.truetype(str(p), size)


def hex_to_rgb(hex_color: str, fallback: tuple[int, int, int] = BADGE_BLUE) -> tuple[int, int, int]:
    h = hex_color.strip().lstrip("#")
    if len(h) != 6:
        return fallback
    try:
        return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))
    except ValueError:
        return fallback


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


def load_circular_avatar(path: Path, diameter: int = AVATAR_D) -> Image.Image | None:
    """1:1 square center-crop + 4x supersampled anti-aliased circular mask (zero distortion)."""
    if not path or not path.exists():
        return None
    src = Image.open(path).convert("RGB")
    sw, sh = src.size
    side = min(sw, sh)
    # Trim slight edge margin while preserving 1:1 aspect ratio
    crop_side = max(1, int(round(side * 0.90)))
    cx = sw // 2
    cy = int(round(sh * 0.46))
    x0 = max(0, min(sw - crop_side, cx - crop_side // 2))
    y0 = max(0, min(sh - crop_side, cy - crop_side // 2))
    crop = src.crop((x0, y0, x0 + crop_side, y0 + crop_side))

    ss = 4
    big = diameter * ss
    crop_big = crop.resize((big, big), Image.Resampling.LANCZOS)
    mask = Image.new("L", (big, big), 0)
    ImageDraw.Draw(mask).ellipse((0, 0, big - 1, big - 1), fill=255)
    rgba = crop_big.convert("RGBA")
    rgba.putalpha(mask)
    return rgba.resize((diameter, diameter), Image.Resampling.LANCZOS)


def make_verified_badge(
    diameter: int = BADGE_D,
    color_rgb: tuple[int, int, int] = BADGE_BLUE,
    lobes: int = 8,
) -> Image.Image:
    """8x supersampled vector 8-lobe scalloped verified seal with rounded white checkmark (zero white box)."""
    ss = 8
    size = diameter * ss
    cx = cy = size / 2.0
    max_r = size * 0.49
    amp = size * 0.044
    base_r = max_r - amp
    pts = []
    for i in range(360):
        ang = 2.0 * math.pi * i / 360.0
        r = base_r + amp * math.cos(lobes * ang)
        pts.append((cx + r * math.cos(ang), cy + r * math.sin(ang)))

    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.polygon(pts, fill=(*color_rgb, 255))

    p1 = (size * 0.305, size * 0.515)
    p2 = (size * 0.435, size * 0.640)
    p3 = (size * 0.700, size * 0.370)
    sw = int(round(size * 0.088))
    # Use black checkmark on light/white monochrome badges, white checkmark on colored badges
    luma = 0.299 * color_rgb[0] + 0.587 * color_rgb[1] + 0.114 * color_rgb[2]
    check_color = (0, 0, 0, 255) if luma > 180 else (255, 255, 255, 255)
    d.line([p1, p2, p3], fill=check_color, width=sw, joint="curve")
    r_cap = sw / 2.0
    for px, py in (p1, p2, p3):
        d.ellipse((px - r_cap, py - r_cap, px + r_cap, py + r_cap), fill=check_color)

    return img.resize((diameter, diameter), Image.Resampling.LANCZOS)


def draw_menu_dots(canvas: Image.Image) -> None:
    """4x supersampled anti-aliased horizontal '...' menu dots."""
    ss = 4
    w_pad, h_pad = 120 * ss, 40 * ss
    overlay = Image.new("RGBA", (w_pad, h_pad), (0, 0, 0, 0))
    d = ImageDraw.Draw(overlay)
    ox = DOT_CENTERS_X[0] - 20
    oy = DOT_CY - 20
    r = (DOT_D / 2.0) * ss
    for cx in DOT_CENTERS_X:
        lx = (cx - ox) * ss
        ly = (DOT_CY - oy) * ss
        d.ellipse((lx - r, ly - r, lx + r, ly + r), fill=(*DOT_COLOR, 255))
    small = overlay.resize((120, 40), Image.Resampling.LANCZOS)
    canvas.alpha_composite(small, (ox, oy))


def render_tweetcard_overlay_png(
    out_path: Path,
    headline_lines: list[str],
    highlight_words: set[str],
    display_name: str,
    handle: str,
    badge_hex: str = "#41B0FB",
    hashtag_hex: str = DEFAULT_HASHTAG_HEX,
    caption_accent_hex: str = "#FFE81F",
    hook_style: str = "tweet_card",
    avatar_path: Path | None = None,
    show_badge: bool = True,
    width: int = CANVAS_W,
    height: int = CANVAS_H,
) -> Path:
    canvas = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(canvas)

    # 1. Circular avatar (148x148 @ 80, 249)
    av_img = load_circular_avatar(avatar_path, diameter=AVATAR_D) if avatar_path else None
    if av_img is not None:
        canvas.alpha_composite(av_img, (AVATAR_X, AVATAR_Y))

    # 2. Display name (Roboto Bold 52px @ x=256, cap-top y=279)
    f_name = load_roboto_bold(NAME_FONT_SIZE)
    cap_ref = draw.textbbox((0, 0), "T", font=f_name)
    name_draw_y = NAME_CAP_TOP_Y - cap_ref[1]
    draw.text((NAME_X, name_draw_y), display_name, font=f_name, fill=BODY_WHITE)
    nb_raw = draw.textbbox((0, 0), display_name, font=f_name)
    name_right_x = NAME_X + (nb_raw[2] - nb_raw[0])

    # 3. Vector 8-lobe scalloped verified badge (optically centered at y=303)
    if show_badge:
        badge_img = make_verified_badge(BADGE_D, hex_to_rgb(badge_hex, BADGE_BLUE), lobes=8)
        canvas.alpha_composite(badge_img, (name_right_x + BADGE_GAP, DOT_CY - BADGE_D // 2))

    # 4. @handle (Roboto Regular 38px @ x=256, top y=341, #A5A5A5)
    handle_font_p = find_font([
        str(ASSETS_FONTS / "Roboto-Regular.ttf"),
        str(ASSETS_FONTS / "Inter-Medium.ttf"),
        r"C:\Windows\Fonts\segoeui.ttf",
        r"C:\Windows\Fonts\arial.ttf",
    ])
    f_handle = ImageFont.truetype(str(handle_font_p), HANDLE_FONT_SIZE)
    hb_ref = draw.textbbox((0, 0), "@t", font=f_handle)
    draw.text((HANDLE_X, HANDLE_TOP_Y - hb_ref[1]), handle, font=f_handle, fill=HANDLE_COLOR)

    # 5. Right-side "..." menu dots
    draw_menu_dots(canvas)

    # 6. Onscreen Hook Caption
    norm_hl = {w.strip().lower().strip(".,!?;:\"'") for w in highlight_words if w.strip()}
    hs = (hook_style or "tweet_card").strip().lower()

    if hs in {"dominating_hook", "dominating_center"}:
        bold_font_p = find_font([
            str(ASSETS_FONTS / "Poppins-Bold.ttf"),
            str(ASSETS_FONTS / "TikTokSans-SemiBold.ttf"),
            r"C:\Windows\Fonts\arialbd.ttf",
        ])
        max_text_w = width - 152  # 76px safe margin each side
        font_size = 56 if len(headline_lines) == 1 else 48
        while font_size > 34:
            f_hook = ImageFont.truetype(str(bold_font_p), font_size)
            if all(draw.textlength(ln, font=f_hook) <= max_text_w for ln in headline_lines[:2]):
                break
            font_size -= 2
        f_hook = ImageFont.truetype(str(bold_font_p), font_size)

        line_h = int(round(font_size * 1.24))
        total_h = line_h * min(2, len(headline_lines))
        # Position cleanly in the black gap between profile header (~y=397) and video window (y=613)
        band_top, band_bot = 432, WIN_Y - 34
        start_y = band_top + max(0, (band_bot - band_top - total_h) // 2)

        for idx, line in enumerate(headline_lines[:2]):
            tokens = re.findall(r"\S+\s*", line)
            full_w = draw.textlength(line, font=f_hook)
            lx = (width - full_w) / 2.0 if (hs == "dominating_center" or len(headline_lines) == 1) else 80.0
            ly = start_y + idx * line_h
            for tok in tokens:
                stripped = tok.strip()
                clean = stripped.lower().strip(".,!?;:\"'")
                is_accent = clean in norm_hl or stripped.startswith("#")
                color = caption_accent_hex if is_accent else BODY_WHITE
                draw.text((lx, ly), tok, font=f_hook, fill=color)
                lx += draw.textlength(tok, font=f_hook)
    else:
        body_font_p = find_font([
            str(ASSETS_FONTS / "Poppins-Regular.ttf"),
            r"%LOCALAPPDATA%\Microsoft\Windows\Fonts\Poppins-Regular.ttf",
            str(ASSETS_FONTS / "Inter-Medium.ttf"),
            r"C:\Windows\Fonts\segoeui.ttf",
        ])
        f_body = ImageFont.truetype(str(body_font_p), BODY_FONT_SIZE)
        line_ys = [BODY_L1_TOP_Y, BODY_L2_TOP_Y]
        ref_chars = ["W", "t"]
        for idx, line in enumerate(headline_lines[:2]):
            ref_bb = draw.textbbox((0, 0), ref_chars[idx], font=f_body)
            ly = line_ys[idx] - ref_bb[1]
            lx = float(BODY_X)
            tokens = re.findall(r"\S+\s*", line)
            for tok in tokens:
                stripped = tok.strip()
                clean = stripped.lower().strip(".,!?;:\"'")
                is_tag = stripped.startswith("#")
                color = hashtag_hex if (is_tag or clean in norm_hl) else BODY_WHITE
                draw.text((lx, ly), tok, font=f_body, fill=color)
                lx += draw.textlength(tok, font=f_body)

    canvas.save(out_path)
    return out_path


_DANGLING_TAIL_WORDS = {
    "a", "an", "the", "of", "in", "to", "for", "with", "on", "at", "by",
    "from", "as", "is", "are", "was", "were", "be", "my", "your", "his",
    "her", "our", "their", "its", "this", "that", "and", "or", "but", "so",
    "if", "not", "no", "i", "you", "we", "they", "he", "she",
}


def merge_split_tokens(words: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Rejoin hyphenated/contraction fragments emitted by Whisper (e.g. 'non' + '-dual' -> 'non-dual')."""
    merged: list[dict[str, Any]] = []
    for raw in words:
        tok = str(raw.get("word") or "")
        stripped = tok.strip()
        if not stripped:
            continue
        item = {
            "word": stripped,
            "start": float(raw["start"]),
            "end": float(raw["end"]),
            "speaker": int(raw.get("speaker", 1) or 1),
        }
        if merged and (stripped.startswith("-") or stripped.startswith("'") or merged[-1]["word"].endswith("-")):
            merged[-1]["word"] = merged[-1]["word"] + stripped
            merged[-1]["end"] = max(merged[-1]["end"], item["end"])
        else:
            merged.append(item)
    return merged


def _make_beat(buf: list[dict[str, Any]]) -> dict[str, Any]:
    text = " ".join(w["word"] for w in buf).strip()
    speakers = [w["speaker"] for w in buf]
    speaker = max(set(speakers), key=speakers.count)
    return {
        "text": text,
        "start": float(buf[0]["start"]),
        "end": float(buf[-1]["end"]),
        "speaker": speaker,
        "words": [w["word"].lower().strip(".,!?;:\"'—-") for w in buf],
        "_raw": list(buf),
    }


def _rebalance_clause_beats(clause_words: list[dict[str, Any]], max_words: int, max_chars: int) -> list[dict[str, Any]]:
    """Split a single continuous speaker clause into balanced, natural-reading phrases."""
    if not clause_words:
        return []
    total_text = " ".join(w["word"] for w in clause_words)
    if len(clause_words) <= max_words and len(total_text) <= max_chars:
        return [_make_beat(clause_words)]

    # Dynamic programming to minimize awkward splits, dangling connectors, and short-duration flashes
    n = len(clause_words)
    INF = 1e9
    dp = [INF] * (n + 1)
    prev = [-1] * (n + 1)
    dp[0] = 0.0

    for i in range(n):
        if dp[i] >= INF:
            continue
        for j in range(i + 1, min(n, i + max_words) + 1):
            seg = clause_words[i:j]
            txt = " ".join(w["word"] for w in seg)
            if len(txt) > max_chars and (j - i) > 1:
                continue
            dur = max(0.05, seg[-1]["end"] - seg[0]["start"])
            cost = 0.0
            # Prefer 2-3 words (balanced density, never overcrowded or single-word flicker)
            wc = j - i
            if wc == 1:
                cost += 3.2 if dur < 0.50 else 1.8
            elif wc == 4:
                cost += 0.9
            else:
                cost += 0.2
            # Penalize very fast beats (<0.55s)
            if dur < 0.45:
                cost += (0.45 - dur) * 12.0
            elif dur < 0.60:
                cost += (0.60 - dur) * 2.5
            # Strongly penalize ending a non-final beat on a dangling article/preposition/connector
            last_word = seg[-1]["word"]
            last_clean = last_word.lower().strip(".,!?;:\"'—-")
            if j < n:
                if last_word.endswith((",", ";", ":", "—")):
                    cost -= 2.2  # Natural comma break!
                elif last_clean in _DANGLING_TAIL_WORDS:
                    cost += 4.5
                # Prefer breaking at natural micro-pauses between words
                next_gap = clause_words[j]["start"] - seg[-1]["end"]
                if next_gap > 0.15:
                    cost -= min(2.0, next_gap * 5.0)
            if dp[i] + cost < dp[j]:
                dp[j] = dp[i] + cost
                prev[j] = i

    if prev[n] == -1:
        return [_make_beat(clause_words)]

    chunks: list[list[dict[str, Any]]] = []
    cur = n
    while cur > 0:
        p = prev[cur]
        chunks.append(clause_words[p:cur])
        cur = p
    chunks.reverse()
    return [_make_beat(c) for c in chunks]


def polish_beat_timings(beats: list[dict[str, Any]], max_hold: float = 0.22, min_dur: float = 0.52) -> list[dict[str, Any]]:
    """Sync start to exact spoken word, bridge micro-gaps in continuous speech, and clear cleanly before pauses."""
    for idx, b in enumerate(beats):
        nxt = beats[idx + 1] if idx + 1 < len(beats) else None
        is_sent_end = b["text"].rstrip().endswith((".", "!", "?", "—"))
        if nxt is not None:
            gap = nxt["start"] - b["end"]
            same_speaker = (nxt["speaker"] == b["speaker"])
            if same_speaker and not is_sent_end and gap <= 0.26:
                # Continuous speech: seamless handoff right on the next phrase's spoken start
                b["end"] = max(b["end"], nxt["start"])
            else:
                # Sentence/speaker/pause boundary: brief natural readability tail without lingering
                desired_end = max(b["end"] + max_hold, b["start"] + min_dur)
                cap_end = nxt["start"] - (0.04 if same_speaker else 0.05)
                b["end"] = max(b["end"], min(desired_end, cap_end))
        else:
            b["end"] = max(b["end"] + 0.20, b["start"] + min_dur)
        b.pop("_raw", None)
    return beats


def group_words_into_beats(
    words: list[dict[str, Any]],
    max_words: int = 4,
    max_chars: int = 24,
) -> list[dict[str, Any]]:
    """Group word timestamps into natural, phrase-aware single-line beats with synced durations."""
    merged = merge_split_tokens(words)
    if not merged:
        return []

    # First split into natural clauses on speaker changes, sentence punctuation, or clear pauses (>0.40s)
    clauses: list[list[dict[str, Any]]] = []
    buf: list[dict[str, Any]] = []
    for w in merged:
        if buf:
            gap = w["start"] - buf[-1]["end"]
            if w["speaker"] != buf[-1]["speaker"] or gap > 0.40:
                clauses.append(buf)
                buf = []
        buf.append(w)
        if w["word"].endswith((".", "!", "?", "—")):
            clauses.append(buf)
            buf = []
    if buf:
        clauses.append(buf)

    beats: list[dict[str, Any]] = []
    for clause in clauses:
        beats.extend(_rebalance_clause_beats(clause, max_words=max_words, max_chars=max_chars))

    return polish_beat_timings(beats)


def write_coolvetica_ass(
    out_path: Path,
    beats: list[dict[str, Any]],
    speaker1_hex: str = CAP_WHITE_HEX,
    speaker2_hex: str = CAP_YELLOW_HEX,
    speaker2_words: set[str] | None = None,
    y_center: int = CAP_CENTER_Y,
    font_name: str = CAP_FONT_NAME,
    font_size: int = CAP_FONT_SIZE,
) -> Path:
    """Write Coolvetica Rg dual-speaker ASS captions (0px hard stroke, soft Gaussian black shadow, hard cuts)."""
    s1_ass = hex_to_ass_bgr(speaker1_hex)
    s2_ass = hex_to_ass_bgr(speaker2_hex)
    norm_s2 = {w.strip().lower().strip(".,!?;:\"'—-") for w in (speaker2_words or set()) if w.strip()}

    # Two-layer soft shadow: Layer 0 blurred black halo (0px hard border), Layer 1 crisp glyph fill
    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: CoolvShadow,{font_name},{font_size},&H28000000,&H28000000,&H28000000,&H00000000,0,0,0,0,100,100,0,0,1,3.5,0,5,60,60,0,1
Style: CoolvFill,{font_name},{font_size},{s1_ass},{s1_ass},&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,0,0,5,60,60,0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    lines = [header]
    for b in beats:
        start_s = format_ass_time(b["start"])
        end_s = format_ass_time(max(b["end"], b["start"] + 0.12))
        is_s2 = b.get("speaker", 1) == 2 or any(w in norm_s2 for w in b["words"])
        color_tag = f"\\c{s2_ass}" if is_s2 else f"\\c{s1_ass}"
        text = b["text"].replace("{", "(").replace("}", ")")
        lines.append(
            f"Dialogue: 0,{start_s},{end_s},CoolvShadow,,0,0,0,,{{\\an5\\pos(540,{y_center + 2})\\blur7}}{text}\n"
        )
        lines.append(
            f"Dialogue: 1,{start_s},{end_s},CoolvFill,,0,0,0,,{{\\an5\\pos(540,{y_center}){color_tag}}}{text}\n"
        )
    out_path.write_text("".join(lines), encoding="utf-8")
    return out_path


def build_window_filter(src_w: int, src_h: int, fps_str: str, fit_window: bool, crop_y_frac: float = 0.50) -> str:
    """Place video inside exact 1080x863 (5:4) window at y=613 preserving aspect ratio (zero distortion)."""
    if not fit_window:
        return "[0:v]scale=1080:1920:force_original_aspect_ratio=decrease,pad=1080:1920:(ow-iw)/2:(oh-ih)/2:black[base]"

    if src_w >= src_h:
        vid_chain = (
            f"[0:v]scale={WIN_W}:{WIN_H}:force_original_aspect_ratio=increase:flags=lanczos,"
            f"crop={WIN_W}:{WIN_H}:(iw-{WIN_W})/2:(ih-{WIN_H})*{crop_y_frac:.3f}[win]"
        )
    else:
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
            words.append({"word": w.word, "start": float(w.start), "end": float(w.end), "speaker": 1})
    return words


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Apply Tweet-Card branding & Coolvetica Rg dual-speaker subtitles without altering edits/audio."
    )
    parser.add_argument("--input", required=True, help="Path to user-edited video.")
    parser.add_argument("--output", required=True, help="Output MP4 path.")
    parser.add_argument("--brand", default="legacy", help="Brand profile ID in local_brand.json.")
    parser.add_argument("--headline", required=True, help="Exact 2-line post body text (use \\n for line 2; #hashtags auto-tinted).")
    parser.add_argument("--highlight-words", default="", help="Optional comma-separated headline words to highlight with the accent color.")
    parser.add_argument("--hook-style", default="", help="Optional override: tweet_card, dominating_hook (bold yellow-accent), or dominating_center.")
    parser.add_argument("--speaker2-words", default="", help="Optional comma-separated words to tint yellow (#FFFF00).")
    parser.add_argument("--words-json", default="", help="Optional pre-transcribed word JSON (supports per-word 'speaker': 1|2).")
    parser.add_argument("--whisper-model", default="small", help="faster-whisper model size if transcribing.")
    parser.add_argument("--y-sub", type=int, default=CAP_CENTER_Y, help="Vertical center Y of Coolvetica captions.")
    parser.add_argument("--sub-size", type=int, default=CAP_FONT_SIZE, help="Coolvetica font size at 1080x1920.")
    parser.add_argument("--crop-y", type=float, default=0.50, help="Vertical crop anchor (0.0=top, 0.5=center, 1.0=bottom) for 1080x863 window.")
    parser.add_argument("--no-fit-window", action="store_true", help="Skip 1080x863 window placement and keep input canvas as-is.")
    args = parser.parse_args()

    in_path = Path(args.input).resolve()
    out_path = Path(args.output).resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)

    src_w, src_h, src_fps = probe_video_info(in_path)
    brand = resolve_brand(SKILL_ROOT, args.brand)
    display_name = brand.get("display_name") or brand["handle"].lstrip("@")
    handle = brand["handle"]
    badge_hex = brand.get("accent_color") or "#41B0FB"
    hashtag_hex = brand.get("hashtag_color") or DEFAULT_HASHTAG_HEX
    caption_accent_hex = brand.get("caption_accent_color") or "#FFE81F"
    hook_style = args.hook_style.strip() or brand.get("hook_style") or "tweet_card"
    avatar_p = Path(brand["avatar"]).resolve() if brand.get("avatar") else DEFAULT_AVATAR
    show_badge = brand.get("badge", "").strip().lower() != "none"

    headline_lines = [ln.strip() for ln in args.headline.replace("\\n", "\n").splitlines() if ln.strip()]
    hl_words = {w.strip() for w in args.highlight_words.split(",") if w.strip()}
    s2_words = {w.strip() for w in args.speaker2_words.split(",") if w.strip()}

    if args.words_json:
        raw = json.loads(Path(args.words_json).read_text(encoding="utf-8"))
        words = raw.get("words", raw) if isinstance(raw, dict) else raw
    else:
        words = transcribe_words(in_path, model_size=args.whisper_model)

    beats = group_words_into_beats(words, max_words=4, max_chars=24)

    with tempfile.TemporaryDirectory(prefix="tweetcard_overlay_") as tmp:
        tmp_dir = Path(tmp)
        overlay_png = render_tweetcard_overlay_png(
            tmp_dir / "tweetcard_overlay.png",
            headline_lines=headline_lines,
            highlight_words=hl_words,
            display_name=display_name,
            handle=handle,
            badge_hex=badge_hex,
            hashtag_hex=hashtag_hex,
            caption_accent_hex=caption_accent_hex,
            hook_style=hook_style,
            avatar_path=avatar_p,
            show_badge=show_badge,
        )
        ass_file = write_coolvetica_ass(
            tmp_dir / "subs.ass",
            beats=beats,
            speaker1_hex=CAP_WHITE_HEX,
            speaker2_hex=CAP_YELLOW_HEX,
            speaker2_words=s2_words,
            y_center=args.y_sub,
            font_name=CAP_FONT_NAME,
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

    print(f"Rendered Tweet-Card overlay cleanly -> {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
