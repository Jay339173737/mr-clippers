#!/usr/bin/env python3
"""Render a 1080x1920 Movie Scene YouTube Short (HxCecxSQvIY reference format + hybrid modes)."""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
import tempfile
import textwrap
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_FONTSDIR = str(SKILL_ROOT / "assets" / "fonts")

CANVAS_W = 1080
CANVAS_H = 1920
SQ_WIN_W = 1080
SQ_WIN_H = 1020
SQ_WIN_Y = 450


def require_bin(name: str) -> str:
    """Return full binary path or exit."""
    path = shutil.which(name)
    if not path:
        sys.exit(f"Error: required tool '{name}' was not found on PATH.")
    return path


def escape_ff_path(path: Path) -> str:
    """Escape a file path for FFmpeg filter options on Windows."""
    s = str(path.resolve()).replace("\\", "/")
    s = s.replace(":", r"\:")
    s = s.replace("'", r"\'")
    return s


def hex_to_ass_bgr(hex_color: str) -> str:
    """Convert #RRGGBB to ASS &H00BBGGRR& color string."""
    h = hex_color.strip().lstrip("#")
    if len(h) != 6 or not re.fullmatch(r"[0-9A-Fa-f]{6}", h):
        return "&H001E45E8&"  # Default #E8451E red-orange
    rr, gg, bb = h[0:2], h[2:4], h[4:6]
    return f"&H00{bb.upper()}{gg.upper()}{rr.upper()}&"


def ass_ts(seconds: float) -> str:
    """Format seconds as ASS timestamp H:MM:SS.cc."""
    cs_total = max(0, int(round(max(0.0, seconds) * 100)))
    cs = cs_total % 100
    s_total = cs_total // 100
    s = s_total % 60
    m_total = s_total // 60
    m = m_total % 60
    h = m_total // 60
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def format_accent_ass(text: str, accent_bgr: str, force_upper: bool) -> str:
    """Convert *word* markers into ASS inline color overrides and \\N line breaks."""
    raw = text.replace("\\n", "\n").strip()
    if force_upper:
        raw = raw.upper()

    lines: list[str] = []
    for raw_line in raw.splitlines():
        clean = raw_line.strip()
        if not clean:
            continue
        # Escape ASS braces first
        clean = clean.replace("\\", r"\\").replace("{", r"\{").replace("}", r"\}")
        # Replace *highlighted text* with inline ASS accent color
        rendered = re.sub(
            r"\*([^*]+)\*",
            lambda m: f"{{\\c{accent_bgr}}}{m.group(1)}{{\\c&H00FFFFFF&}}",
            clean,
        )
        lines.append(rendered)
    return r"\N".join(lines[:3])


def build_overlays_ass(
    hook_text: str,
    hook_duration: float,
    movie_title: str,
    ending_text: str,
    ending_start: float,
    total_dur: float,
    accent_bgr: str,
    hook_margin_v: int,
    title_margin_v: int,
    ending_margin_v: int,
    font_name: str,
) -> str:
    """Generate ASS script for Top Hook (ALL CAPS + accent), optional Movie Title, and Ending Punchline."""
    header = "\n".join(
        [
            "[Script Info]",
            "ScriptType: v4.00+",
            "PlayResX: 1080",
            "PlayResY: 1920",
            "WrapStyle: 2",
            "ScaledBorderAndShadow: yes",
            "",
            "[V4+ Styles]",
            "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, "
            "OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, "
            "ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, "
            "Alignment, MarginL, MarginR, MarginV, Encoding",
            # Top Hook: Alignment 2 (bottom-center) anchored cleanly above the movie window
            f"Style: Hook,{font_name},82,&H00FFFFFF&,{accent_bgr},"
            f"&H00000000,&HB0000000,-1,0,0,0,100,100,0,0,1,5,4,2,45,45,{hook_margin_v},1",
            # Optional subtle movie title
            f"Style: MovieTitle,{font_name},32,&H00CCCCCC&,&H00CCCCCC&,"
            f"&H00000000,&HB0000000,-1,0,0,0,100,100,1,0,1,2,2,2,60,60,{title_margin_v},1",
            # Ending Punchline: Alignment 5 (dead-center of movie window)
            f"Style: Ending,{font_name},76,&H00FFFFFF&,{accent_bgr},"
            f"&H00000000,&HC0000000,-1,0,0,0,100,100,0,0,1,6,4,5,55,55,{ending_margin_v},1",
            "",
            "[Events]",
            "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
        ]
    )

    events: list[str] = []
    if hook_text.strip():
        hk_end = hook_duration if (hook_duration and hook_duration > 0) else total_dur
        hk_body = format_accent_ass(hook_text, accent_bgr, force_upper=True)
        events.append(f"Dialogue: 1,{ass_ts(0.0)},{ass_ts(hk_end)},Hook,,0,0,0,,{hk_body}")

    if movie_title.strip():
        mt_body = format_accent_ass(movie_title, accent_bgr, force_upper=True)
        events.append(f"Dialogue: 1,{ass_ts(0.0)},{ass_ts(total_dur)},MovieTitle,,0,0,0,,{mt_body}")

    if ending_text.strip() and ending_start < total_dur:
        end_body = format_accent_ass(ending_text, accent_bgr, force_upper=False)
        events.append(
            f"Dialogue: 2,{ass_ts(ending_start)},{ass_ts(total_dur)},Ending,,0,0,0,,"
            f"{{\\fad(220,0)}}{end_body}"
        )

    return header + "\n" + "\n".join(events) + "\n"


def probe_media(ffprobe_bin: str, media_path: Path) -> dict:
    """Probe dimensions, duration, and stream presence via ffprobe."""
    cmd = [
        ffprobe_bin,
        "-v",
        "error",
        "-show_format",
        "-show_streams",
        "-of",
        "json",
        str(media_path),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, check=True)
    data = json.loads(res.stdout)
    streams = data.get("streams", [])
    v_streams = [s for s in streams if s.get("codec_type") == "video"]
    a_streams = [s for s in streams if s.get("codec_type") == "audio"]
    fmt_dur = float(data.get("format", {}).get("duration") or 0.0)
    v_dur = float(v_streams[0].get("duration") or 0.0) if v_streams else 0.0
    a_dur = float(a_streams[0].get("duration") or 0.0) if a_streams else 0.0
    w = int(v_streams[0].get("width") or 0) if v_streams else 0
    h = int(v_streams[0].get("height") or 0) if v_streams else 0
    return {
        "width": w,
        "height": h,
        "duration": fmt_dur or v_dur or a_dur,
        "video_duration": v_dur,
        "audio_duration": a_dur,
        "has_video": len(v_streams) > 0,
        "has_audio": len(a_streams) > 0,
    }


def grade_filters(grade: str) -> list[str]:
    """Return FFmpeg video filter chain for the requested cinematic color grade."""
    g = (grade or "cinematic_teal").lower()
    if g == "cinematic_teal":
        return [
            "eq=contrast=1.08:brightness=-0.01:saturation=1.04",
            "colorbalance=rs=-0.04:gs=0.01:bs=0.06:rm=0.01:gm=0.00:bm=-0.01:rh=0.03:gh=0.01:bh=-0.02",
            "unsharp=5:5:0.45:5:5:0.0",
            "vignette=PI/5",
        ]
    if g == "dark_noir":
        return [
            "eq=contrast=1.15:brightness=-0.04:saturation=0.78",
            "colorbalance=rs=-0.03:gs=-0.01:bs=0.05:rh=0.02:gh=0.01:bh=-0.02",
            "unsharp=5:5:0.40:5:5:0.0",
            "vignette=PI/4.2",
        ]
    if g == "moody_warm":
        return [
            "eq=contrast=1.07:brightness=-0.01:saturation=1.08",
            "colorbalance=rs=0.03:gs=0.01:bs=-0.04:rh=0.06:gh=0.02:bh=-0.05",
            "unsharp=5:5:0.35:5:5:0.0",
            "vignette=PI/5.2",
        ]
    if g == "crisp":
        return [
            "eq=contrast=1.06:saturation=1.06",
            "unsharp=5:5:0.50:5:5:0.0",
        ]
    return []


def motion_filters(w: int, h: int, dur: float, motion: str) -> list[str]:
    """Return subtle camera motion filters for fill mode."""
    m = (motion or "none").lower()
    safe_dur = max(0.1, dur)
    if m == "zoom_in":
        return [
            f"scale=w='trunc({w}*(1+0.06*t/{safe_dur:.3f})/2)*2':"
            f"h='trunc({h}*(1+0.06*t/{safe_dur:.3f})/2)*2':eval=frame",
            f"crop={w}:{h}",
        ]
    if m == "zoom_out":
        return [
            f"scale=w='trunc({w}*(1.06-0.06*t/{safe_dur:.3f})/2)*2':"
            f"h='trunc({h}*(1.06-0.06*t/{safe_dur:.3f})/2)*2':eval=frame",
            f"crop={w}:{h}",
        ]
    if m == "pan_left":
        ow = ((int(round(w * 1.10)) + 1) // 2) * 2
        oh = ((int(round(h * 1.10)) + 1) // 2) * 2
        return [
            f"scale={ow}:{oh}:force_original_aspect_ratio=disable",
            f"crop={w}:{h}:x='(iw-{w})*(1-t/{safe_dur:.3f})':y='(ih-{h})/2'",
        ]
    if m == "pan_right":
        ow = ((int(round(w * 1.10)) + 1) // 2) * 2
        oh = ((int(round(h * 1.10)) + 1) // 2) * 2
        return [
            f"scale={ow}:{oh}:force_original_aspect_ratio=disable",
            f"crop={w}:{h}:x='(iw-{w})*(t/{safe_dur:.3f})':y='(ih-{h})/2'",
        ]
    return []


def extract_qa_frames(ffmpeg_bin: str, mp4_path: Path, dur: float, qa_dir: Path) -> list[str]:
    """Extract 5 verification PNG frames across the rendered Short."""
    qa_dir.mkdir(parents=True, exist_ok=True)
    safe_dur = max(1.0, dur)
    stamps = [
        ("01_start", min(0.5, safe_dur * 0.1)),
        ("02_q1", safe_dur * 0.25),
        ("03_mid", safe_dur * 0.50),
        ("04_q3", safe_dur * 0.75),
        ("05_end", max(0.2, safe_dur - 0.5)),
    ]
    paths: list[str] = []
    for label, ts in stamps:
        out_png = qa_dir / f"{label}.png"
        cmd = [
            ffmpeg_bin,
            "-y",
            "-ss",
            f"{ts:.3f}",
            "-i",
            str(mp4_path),
            "-frames:v",
            "1",
            str(out_png),
        ]
        subprocess.run(cmd, capture_output=True, text=True, check=True)
        paths.append(str(out_png))
    return paths


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Render a 1080x1920 Movie Scene YouTube Short (HxCecxSQvIY reference format)."
    )
    parser.add_argument("--input", required=True, help="Source movie video path.")
    parser.add_argument("--output", required=True, help="Output MP4 path.")
    parser.add_argument("--cuts-json", default=None, help="Optional cuts JSON [{start, end}].")
    parser.add_argument("--start", type=float, default=None, help="Optional clip start (sec).")
    parser.add_argument("--end", type=float, default=None, help="Optional clip end (sec).")
    parser.add_argument(
        "--framing",
        choices=["square_letterbox", "widescreen", "fill"],
        default="square_letterbox",
        help="Framing style: square_letterbox (default HxCecxSQvIY), widescreen, or fill.",
    )
    parser.add_argument(
        "--bg-mode",
        choices=["black", "blur"],
        default="black",
        help="Background for letterbox modes: black (default) or blur.",
    )
    parser.add_argument(
        "--grade",
        choices=["cinematic_teal", "dark_noir", "moody_warm", "crisp", "none"],
        default="cinematic_teal",
        help="Cinematic color grade preset. Default: cinematic_teal.",
    )
    parser.add_argument(
        "--hook",
        default="",
        help="2-line ALL-CAPS top hook (use \\n for lines, *word* for accent color).",
    )
    parser.add_argument(
        "--hook-duration",
        type=float,
        default=0.0,
        help="Hook display duration in seconds (0 = full clip). Default: 0.",
    )
    parser.add_argument(
        "--accent-color",
        default="#E8451E",
        help="Hex color for *accent* words in hook & ending text. Default: #E8451E.",
    )
    parser.add_argument(
        "--ending-text",
        default="",
        help="Optional dimmed ending moral/punchline (2-3 lines Title Case, *word* for accent).",
    )
    parser.add_argument(
        "--ending-dur",
        type=float,
        default=2.5,
        help="Duration in seconds for dimmed ending punchline. Default: 2.5.",
    )
    parser.add_argument(
        "--movie-title",
        default="",
        help="Optional subtle movie title tag (off by default for clean HxCecxSQvIY look).",
    )
    parser.add_argument("--subtitles", default=None, help="Optional .ass dialogue subtitles path.")
    parser.add_argument("--music", default=None, help="Optional background music track path.")
    parser.add_argument(
        "--music-lufs", type=float, default=-26.0, help="Target music LUFS. Default: -26.0."
    )
    parser.add_argument("--watermark", default=None, help="Optional watermark PNG path.")
    parser.add_argument(
        "--watermark-pos",
        choices=["bottom_center", "top_right"],
        default="bottom_center",
        help="Watermark position. Default: bottom_center.",
    )
    parser.add_argument("--watermark-width", type=int, default=240, help="Watermark width px.")
    parser.add_argument(
        "--watermark-opacity", type=float, default=0.75, help="Watermark opacity 0..1."
    )
    parser.add_argument(
        "--focus-x",
        type=float,
        default=0.5,
        help="Horizontal crop center (0.0 left .. 1.0 right). Default: 0.5.",
    )
    parser.add_argument(
        "--zoom", type=float, default=1.0, help="Extra zoom multiplier in fill mode. Default: 1.0."
    )
    parser.add_argument(
        "--motion",
        choices=["none", "zoom_in", "zoom_out", "pan_left", "pan_right"],
        default="none",
        help="Optional subtle camera motion in fill mode. Default: none.",
    )
    parser.add_argument("--fade-in", type=float, default=0.20, help="Fade-in seconds. Default: 0.20.")
    parser.add_argument("--fade-out", type=float, default=0.30, help="Fade-out seconds. Default: 0.30.")
    parser.add_argument("--fps", type=int, default=30, help="Output FPS. Default: 30.")
    parser.add_argument("--font-name", default="Poppins ExtraBold", help="ASS font name.")
    parser.add_argument(
        "--verify-frames",
        default=None,
        help="Optional directory to dump 5 QA verification PNG frames.",
    )
    args = parser.parse_args()

    ffmpeg_bin = require_bin("ffmpeg")
    ffprobe_bin = require_bin("ffprobe")

    in_path = Path(args.input).expanduser().resolve()
    if not in_path.exists():
        sys.exit(f"Error: input video not found: {in_path}")
    out_path = Path(args.output).expanduser().resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)

    meta = probe_media(ffprobe_bin, in_path)
    if not meta["has_video"]:
        sys.exit("Error: input file has no video stream.")

    src_dur = meta["duration"]
    if args.cuts_json:
        c_path = Path(args.cuts_json).expanduser().resolve()
        cuts = json.loads(c_path.read_text(encoding="utf-8-sig"))
    elif args.start is not None or args.end is not None:
        st = max(0.0, float(args.start or 0.0))
        en = min(src_dur, float(args.end)) if args.end is not None else src_dur
        cuts = [{"start": st, "end": en}]
    else:
        cuts = [{"start": 0.0, "end": src_dur}]

    cuts = [c for c in cuts if float(c["end"]) > float(c["start"]) + 0.05]
    if not cuts:
        sys.exit("Error: no valid cut intervals found.")

    total_dur = sum(float(c["end"]) - float(c["start"]) for c in cuts)
    accent_bgr = hex_to_ass_bgr(args.accent_color)
    fx = max(0.0, min(1.0, float(args.focus_x)))

    with tempfile.TemporaryDirectory(prefix="movie_short_") as tmp_str:
        tmp_dir = Path(tmp_str)
        cmd: list[str] = [ffmpeg_bin, "-y", "-i", str(in_path)]
        next_in_idx = 1

        music_idx: int | None = None
        if args.music:
            m_path = Path(args.music).expanduser().resolve()
            if not m_path.exists():
                sys.exit(f"Error: music file not found: {m_path}")
            cmd.extend(["-stream_loop", "-1", "-i", str(m_path)])
            music_idx = next_in_idx
            next_in_idx += 1

        wm_idx: int | None = None
        if args.watermark:
            w_path = Path(args.watermark).expanduser().resolve()
            if not w_path.exists():
                sys.exit(f"Error: watermark file not found: {w_path}")
            cmd.extend(["-i", str(w_path)])
            wm_idx = next_in_idx
            next_in_idx += 1

        filters: list[str] = []

        # 1. Trim & concat video (+ audio if present)
        if len(cuts) == 1:
            st, en = float(cuts[0]["start"]), float(cuts[0]["end"])
            filters.append(f"[0:v]trim=start={st:.3f}:end={en:.3f},setpts=PTS-STARTPTS[v_raw]")
            if meta["has_audio"]:
                filters.append(f"[0:a]atrim=start={st:.3f}:end={en:.3f},asetpts=PTS-STARTPTS[a_raw]")
        else:
            v_parts = []
            a_parts = []
            for i, c in enumerate(cuts):
                st, en = float(c["start"]), float(c["end"])
                filters.append(
                    f"[0:v]trim=start={st:.3f}:end={en:.3f},setpts=PTS-STARTPTS[v_c{i}]"
                )
                v_parts.append(f"[v_c{i}]")
                if meta["has_audio"]:
                    filters.append(
                        f"[0:a]atrim=start={st:.3f}:end={en:.3f},asetpts=PTS-STARTPTS[a_c{i}]"
                    )
                    a_parts.append(f"[a_c{i}]")
            filters.append(f"{''.join(v_parts)}concat=n={len(cuts)}:v=1:a=0[v_raw]")
            if meta["has_audio"]:
                filters.append(f"{''.join(a_parts)}concat=n={len(cuts)}:v=0:a=1[a_raw]")

        filters.append(f"[v_raw]fps={args.fps},setsar=1[v_fps]")

        # 2. Color grade
        g_chain = grade_filters(args.grade)
        if g_chain:
            filters.append(f"[v_fps]{','.join(g_chain)}[v_graded]")
        else:
            filters.append("[v_fps]null[v_graded]")

        # 3. Framing: square_letterbox (default HxCecxSQvIY), widescreen, or fill
        win_x, win_y, win_w, win_h = 0, 0, CANVAS_W, CANVAS_H
        if args.framing == "square_letterbox":
            win_w, win_h, win_x, win_y = SQ_WIN_W, SQ_WIN_H, 0, SQ_WIN_Y
            crop_step = (
                f"scale={win_w}:{win_h}:force_original_aspect_ratio=increase:flags=lanczos,"
                f"crop={win_w}:{win_h}:x='(iw-{win_w})*{fx:.3f}':y='(ih-{win_h})/2'"
            )
            if args.bg_mode == "blur":
                filters.append("[v_graded]split=2[v_fg_in][v_bg_in]")
                filters.append(
                    f"[v_bg_in]scale={CANVAS_W}:{CANVAS_H}:force_original_aspect_ratio=increase,"
                    f"crop={CANVAS_W}:{CANVAS_H},boxblur=28:4,eq=brightness=-0.22:saturation=0.85[v_bg]"
                )
                filters.append(f"[v_fg_in]{crop_step}[v_fg]")
                filters.append(f"[v_bg][v_fg]overlay=x={win_x}:y={win_y}[v_framed]")
            else:
                filters.append(
                    f"[v_graded]{crop_step},pad={CANVAS_W}:{CANVAS_H}:{win_x}:{win_y}:color=black[v_framed]"
                )
            hook_margin_v = CANVAS_H - (win_y - 26)  # bottom of hook sits 26px above movie window
            title_margin_v = CANVAS_H - (win_y - 16)
            ending_margin_v = 0
        elif args.framing == "widescreen":
            src_w = max(2, meta["width"])
            src_h = max(2, meta["height"])
            scale_ratio = min(CANVAS_W / src_w, 1020.0 / src_h)
            win_w = max(2, (int(round(src_w * scale_ratio)) // 2) * 2)
            win_h = max(2, (int(round(src_h * scale_ratio)) // 2) * 2)
            win_x = (CANVAS_W - win_w) // 2
            win_y = max(460, min(680, int(round((CANVAS_H - win_h) / 2 - 40))))
            if args.bg_mode == "blur":
                filters.append("[v_graded]split=2[v_fg_in][v_bg_in]")
                filters.append(
                    f"[v_bg_in]scale={CANVAS_W}:{CANVAS_H}:force_original_aspect_ratio=increase,"
                    f"crop={CANVAS_W}:{CANVAS_H},boxblur=28:4,eq=brightness=-0.22:saturation=0.85[v_bg]"
                )
                filters.append(f"[v_fg_in]scale={win_w}:{win_h}:flags=lanczos[v_fg]")
                filters.append(f"[v_bg][v_fg]overlay=x={win_x}:y={win_y}[v_framed]")
            else:
                filters.append(
                    f"[v_graded]scale={win_w}:{win_h}:flags=lanczos,"
                    f"pad={CANVAS_W}:{CANVAS_H}:{win_x}:{win_y}:color=black[v_framed]"
                )
            hook_margin_v = CANVAS_H - (win_y - (62 if args.movie_title.strip() else 28))
            title_margin_v = CANVAS_H - (win_y - 18)
            ending_margin_v = 0
        else:
            z = max(1.0, float(args.zoom))
            tw = ((int(round(CANVAS_W * z)) + 1) // 2) * 2
            th = ((int(round(CANVAS_H * z)) + 1) // 2) * 2
            fill_chain = [
                f"scale={tw}:{th}:force_original_aspect_ratio=increase:flags=lanczos",
                f"crop={CANVAS_W}:{CANVAS_H}:x='(iw-{CANVAS_W})*{fx:.3f}':y='(ih-{CANVAS_H})/2'",
            ]
            fill_chain.extend(motion_filters(CANVAS_W, CANVAS_H, total_dur, args.motion))
            filters.append(f"[v_graded]{','.join(fill_chain)}[v_framed]")
            hook_margin_v = 1520
            title_margin_v = 1470
            ending_margin_v = 0

        cur_v = "v_framed"

        # 4. Optional dim overlay over movie window during ending punchline
        ending_start = max(0.0, total_dur - max(0.5, float(args.ending_dur)))
        if args.ending_text.strip() and ending_start < total_dur:
            filters.append(
                f"[{cur_v}]drawbox=x={win_x}:y={win_y}:w={win_w}:h={win_h}:"
                f"color=black@0.48:t=fill:enable='gte(t\\,{ending_start:.3f})'[v_dim]"
            )
            cur_v = "v_dim"

        # 5. Burn-in dialogue captions (.ass)
        fdir = Path(DEFAULT_FONTSDIR)
        fdir_opt = f":fontsdir='{escape_ff_path(fdir)}'" if fdir.exists() else ""
        if args.subtitles:
            sub_path = Path(args.subtitles).expanduser().resolve()
            if not sub_path.exists():
                sys.exit(f"Error: subtitles file not found: {sub_path}")
            filters.append(f"[{cur_v}]ass='{escape_ff_path(sub_path)}'{fdir_opt}[v_sub]")
            cur_v = "v_sub"

        # 6. Burn-in Top Hook (ALL CAPS + accent), optional Movie Title, and Ending Punchline via ASS
        if args.hook.strip() or args.movie_title.strip() or args.ending_text.strip():
            ov_ass_path = tmp_dir / "overlays.ass"
            ov_ass_content = build_overlays_ass(
                hook_text=args.hook,
                hook_duration=args.hook_duration,
                movie_title=args.movie_title,
                ending_text=args.ending_text,
                ending_start=ending_start,
                total_dur=total_dur,
                accent_bgr=accent_bgr,
                hook_margin_v=hook_margin_v,
                title_margin_v=title_margin_v,
                ending_margin_v=ending_margin_v,
                font_name=args.font_name,
            )
            ov_ass_path.write_text(ov_ass_content, encoding="utf-8", newline="\n")
            filters.append(f"[{cur_v}]ass='{escape_ff_path(ov_ass_path)}'{fdir_opt}[v_ov]")
            cur_v = "v_ov"

        # 7. Optional Watermark
        if wm_idx is not None:
            filters.append(
                f"[{wm_idx}:v]scale={args.watermark_width}:-1,format=rgba,"
                f"colorchannelmixer=aa={args.watermark_opacity:.2f}[wm_scaled]"
            )
            wx, wy = ("W-w-48", "140") if args.watermark_pos == "top_right" else ("(W-w)/2", "H-h-240")
            filters.append(f"[{cur_v}][wm_scaled]overlay=x={wx}:y={wy}[v_wm]")
            cur_v = "v_wm"

        # 8. Subtle Cinematic Fade In / Fade Out
        fades: list[str] = []
        if args.fade_in > 0:
            fades.append(f"fade=t=in:st=0:d={args.fade_in:.3f}")
        if args.fade_out > 0 and total_dur > args.fade_out + 0.5:
            fades.append(f"fade=t=out:st={total_dur - args.fade_out:.3f}:d={args.fade_out:.3f}")
        if fades:
            filters.append(f"[{cur_v}]{','.join(fades)}[v_out]")
        else:
            filters.append(f"[{cur_v}]null[v_out]")

        # 9. Audio: Original Movie Dialogue (-14 LUFS) + optional ducked music bed
        audio_map: str | None = None
        if meta["has_audio"]:
            a_fades = []
            if args.fade_in > 0:
                a_fades.append(f"afade=t=in:st=0:d={min(0.2, args.fade_in):.3f}")
            if args.fade_out > 0 and total_dur > args.fade_out + 0.5:
                a_fades.append(
                    f"afade=t=out:st={total_dur - args.fade_out:.3f}:d={args.fade_out:.3f}"
                )
            fade_suffix = ("," + ",".join(a_fades)) if a_fades else ""
            filters.append(
                f"[a_raw]aresample=48000,aformat=channel_layouts=stereo,"
                f"loudnorm=I=-14:TP=-1.5:LRA=11{fade_suffix}[a_dialog]"
            )
            if music_idx is not None:
                filters.append(
                    f"[{music_idx}:a]atrim=start=0:end={total_dur:.3f},asetpts=PTS-STARTPTS,"
                    f"aresample=48000,aformat=channel_layouts=stereo,"
                    f"loudnorm=I={args.music_lufs:.1f}:TP=-2.0:LRA=11[a_mus]"
                )
                filters.append("[a_dialog]asplit=2[a_d_mix][a_d_sc]")
                filters.append(
                    "[a_mus][a_d_sc]sidechaincompress=threshold=0.02:ratio=6:attack=25:release=300[a_mus_duck]"
                )
                filters.append(
                    "[a_d_mix][a_mus_duck]amix=inputs=2:duration=first:dropout_transition=2:normalize=0[a_out]"
                )
                audio_map = "[a_out]"
            else:
                audio_map = "[a_dialog]"
        elif music_idx is not None:
            filters.append(
                f"[{music_idx}:a]atrim=start=0:end={total_dur:.3f},asetpts=PTS-STARTPTS,"
                f"aresample=48000,aformat=channel_layouts=stereo,"
                f"loudnorm=I=-16:TP=-1.5:LRA=11[a_out]"
            )
            audio_map = "[a_out]"

        filter_graph = ";\n".join(filters)
        cmd.extend(["-filter_complex", filter_graph, "-map", "[v_out]"])
        if audio_map:
            cmd.extend(["-map", audio_map, "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2"])
        else:
            cmd.append("-an")

        cmd.extend(
            [
                "-c:v",
                "libx264",
                "-preset",
                "medium",
                "-crf",
                "18",
                "-pix_fmt",
                "yuv420p",
                "-movflags",
                "+faststart",
                str(out_path),
            ]
        )

        res = subprocess.run(cmd, capture_output=True, text=True)
        if res.returncode != 0:
            sys.stderr.write(res.stderr[-2500:] + "\n")
            sys.exit(f"FFmpeg render failed with exit code {res.returncode}")

    out_meta = probe_media(ffprobe_bin, out_path)
    av_diff = (
        round(abs(out_meta["video_duration"] - out_meta["audio_duration"]), 4)
        if out_meta["has_audio"]
        else 0.0
    )

    qa_frames: list[str] = []
    if args.verify_frames:
        qa_frames = extract_qa_frames(
            ffmpeg_bin, out_path, out_meta["duration"], Path(args.verify_frames).expanduser().resolve()
        )

    report = {
        "output": str(out_path),
        "width": out_meta["width"],
        "height": out_meta["height"],
        "duration": round(out_meta["duration"], 3),
        "video_duration": round(out_meta["video_duration"], 3),
        "audio_duration": round(out_meta["audio_duration"], 3),
        "av_sync_diff": av_diff,
        "framing": args.framing,
        "bg_mode": args.bg_mode,
        "grade": args.grade,
        "accent_color": args.accent_color,
        "qa_frames": qa_frames,
    }
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
