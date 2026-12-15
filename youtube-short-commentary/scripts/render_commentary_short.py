#!/usr/bin/env python3
"""Render a 1080x1920 faceless YouTube Shorts commentary video (@instavidsW style)."""

from __future__ import annotations

import argparse
import json
import math
import shutil
import subprocess
import sys
import tempfile
import textwrap
from pathlib import Path

from make_overlay_assets import ensure_assets

SKILL_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_FONT = str(SKILL_ROOT / "assets" / "fonts" / "Poppins-ExtraBold.ttf")
DEFAULT_FONTSDIR = str(SKILL_ROOT / "assets" / "fonts")
SEGUISYM_FONT = Path(r"C:\Windows\Fonts\seguisym.ttf")
FALLBACK_FONTS = [
    r"C:\Users\jayro\AppData\Local\Microsoft\Windows\Fonts\Poppins-ExtraBold.ttf",
    r"C:\Users\jayro\AppData\Local\CapCut\User Data\Cache\effect\7291877133331206658"
    r"\db445fa3da0c1ede16100ae398ee64c2\TikTok-Display-Medium.ttf",
    r"C:\Windows\Fonts\seguibl.ttf",
    r"C:\Windows\Fonts\segoeuib.ttf",
    r"C:\Windows\Fonts\arialbd.ttf",
]

CANVAS_W = 1080
CANVAS_H = 1920
CARD_MAX_W = 960
CARD_MAX_H = 900
CARD_RADIUS = 28
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp"}


def require_bin(name: str) -> str:
    """Return full binary path or exit."""
    path = shutil.which(name)
    if not path:
        sys.exit(f"Error: required tool '{name}' was not found on PATH.")
    return path


def resolve_font(font_arg: str) -> Path:
    """Return requested font or a verified Windows fallback."""
    candidates = [Path(font_arg)] + [Path(f) for f in FALLBACK_FONTS]
    for c in candidates:
        if c.exists():
            return c
    sys.exit("Error: no usable TTF font found.")


def escape_ff_path(path: Path) -> str:
    """Escape a path for FFmpeg filter options on Windows."""
    s = str(path.resolve()).replace("\\", "/")
    s = s.replace(":", r"\:")
    s = s.replace("'", r"\'")
    return s


def load_json_file(path_str: str | None) -> list[dict]:
    """Load a JSON array file if provided."""
    if not path_str:
        return []
    p = Path(path_str).expanduser().resolve()
    if not p.exists():
        sys.exit(f"Error: JSON file not found: {p}")
    data = json.loads(p.read_text(encoding="utf-8-sig"))
    if not isinstance(data, list):
        sys.exit(f"Error: expected JSON array in {p}")
    return data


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
        "is_image": media_path.suffix.lower() in IMAGE_EXTS,
    }


def build_rounded_rect_mask_expr(w: int, h: int, r: int) -> str:
    """Return an FFmpeg geq luma expression for an anti-aliased rounded rectangle."""
    cx_left = r
    cx_right = w - r - 1
    cy_top = r
    cy_bot = h - r - 1
    dx = f"max(max({cx_left}-X,0),max(X-{cx_right},0))"
    dy = f"max(max({cy_top}-Y,0),max(Y-{cy_bot},0))"
    dist = f"hypot({dx},{dy})"
    return f"clip(round((({r}+0.5)-{dist})*255),0,255)"


def fade_alpha_expr(start: float, end: float, fade: float = 0.14) -> str:
    """Return smooth fade-in/out alpha expression for drawtext."""
    return (
        f"if(lt(t,{start:.3f}),0,"
        f"if(lt(t,{start + fade:.3f}),0.4+0.6*(t-{start:.3f})/{fade:.3f},"
        f"if(lt(t,{end - fade:.3f}),1,"
        f"if(lt(t,{end:.3f}),0.4+0.6*({end:.3f}-t)/{fade:.3f},0))))"
    )


def build_motion_filters(w: int, h: int, dur: float, motion: str) -> list[str]:
    """Return FFmpeg filter steps implementing smooth camera motion within (w, h)."""
    m = (motion or "none").lower()
    if m in ("none", "freeze"):
        return []
    safe_dur = max(0.1, dur)
    if m == "zoom_in":
        return [
            f"scale=w='trunc({w}*(1+0.08*t/{safe_dur:.3f})/2)*2':"
            f"h='trunc({h}*(1+0.08*t/{safe_dur:.3f})/2)*2':eval=frame",
            f"crop={w}:{h}",
        ]
    if m == "zoom_out":
        return [
            f"scale=w='trunc({w}*(1.08-0.08*t/{safe_dur:.3f})/2)*2':"
            f"h='trunc({h}*(1.08-0.08*t/{safe_dur:.3f})/2)*2':eval=frame",
            f"crop={w}:{h}",
        ]
    if m == "punch_in":
        return [
            f"scale=w='trunc({w}*(1.12+0.06*t/{safe_dur:.3f})/2)*2':"
            f"h='trunc({h}*(1.12+0.06*t/{safe_dur:.3f})/2)*2':eval=frame",
            f"crop={w}:{h}",
        ]
    if m == "pan_left":
        ow = ((int(round(w * 1.12)) + 1) // 2) * 2
        oh = ((int(round(h * 1.12)) + 1) // 2) * 2
        return [
            f"scale={ow}:{oh}:force_original_aspect_ratio=disable",
            f"crop={w}:{h}:x='(iw-{w})*(1-t/{safe_dur:.3f})':y='(ih-{h})/2'",
        ]
    if m == "pan_right":
        ow = ((int(round(w * 1.12)) + 1) // 2) * 2
        oh = ((int(round(h * 1.12)) + 1) // 2) * 2
        return [
            f"scale={ow}:{oh}:force_original_aspect_ratio=disable",
            f"crop={w}:{h}:x='(iw-{w})*(t/{safe_dur:.3f})':y='(ih-{h})/2'",
        ]
    return []


def fit_box(src_w: int, src_h: int, max_w: int, max_h: int) -> tuple[int, int]:
    """Compute even dimensions fitting inside (max_w, max_h) preserving aspect ratio."""
    sw = max(2, src_w)
    sh = max(2, src_h)
    scale = min(max_w / sw, max_h / sh)
    cw = max(2, (int(round(sw * scale)) // 2) * 2)
    ch = max(2, (int(round(sh * scale)) // 2) * 2)
    return min(cw, max_w), min(ch, max_h)


def add_overlays(
    filters: list[str],
    cur_stage: str,
    overlays: list[dict],
    popup_inputs: list[tuple[int, dict, dict]],
    overlay_asset_indices: dict[str, int],
    custom_cta_idx: int | None,
    font_esc: str,
    fps: float,
    tmp_dir: Path,
) -> str:
    """Layer @instavidsW pointers, sound labels, badges, CTAs, flashes, tints, and cards."""
    cur = cur_stage
    popup_map = {id(ov): (in_idx, meta) for in_idx, ov, meta in popup_inputs}
    sym_font_esc = escape_ff_path(SEGUISYM_FONT) if SEGUISYM_FONT.exists() else font_esc

    arrow_dirs = {
        "right": (0.0, 1.0, 0.0),
        "left": (math.pi, -1.0, 0.0),
        "top_right": (-math.pi / 4, 0.7071, -0.7071),
        "top_left": (-3 * math.pi / 4, -0.7071, -0.7071),
        "bottom_right": (math.pi / 4, 0.7071, 0.7071),
        "bottom_left": (3 * math.pi / 4, -0.7071, 0.7071),
    }

    for idx, ov in enumerate(overlays):
        otype = str(ov.get("type", "")).lower()

        if otype == "flash":
            t0 = float(ov.get("time", ov.get("start", 0.0)))
            fdur = max(0.06, float(ov.get("dur", 0.24)))
            color = str(ov.get("color", "0xFFFFFF"))
            step = fdur / 3.0
            for s_i, op in enumerate((0.85, 0.50, 0.20)):
                st = t0 + s_i * step
                en = t0 + (s_i + 1) * step
                lbl = f"ov_fl_{idx}_{s_i}"
                filters.append(
                    f"[{cur}]drawbox=x=0:y=0:w={CANVAS_W}:h={CANVAS_H}:"
                    f"color={color}@{op:.2f}:t=fill:enable='between(t\\,{st:.3f}\\,{en:.3f})'[{lbl}]"
                )
                cur = lbl
            continue

        start = float(ov.get("start", 0.0))
        end = float(ov.get("end", start + 3.0))
        if end <= start:
            continue
        dur = end - start
        enable_expr = f"between(t\\,{start:.3f}\\,{end:.3f})"
        alpha_expr = fade_alpha_expr(start, end, 0.14)

        if otype == "tint":
            color = str(ov.get("color", "0x39FF14"))
            opacity = float(ov.get("opacity", 0.45))
            lbl = f"ov_tint_{idx}"
            filters.append(
                f"[{cur}]drawbox=x=0:y=0:w={CANVAS_W}:h={CANVAS_H}:"
                f"color={color}@{opacity:.2f}:t=fill:enable='{enable_expr}'[{lbl}]"
            )
            cur = lbl

        elif otype == "pointer":
            cx = int(ov.get("x", 540))
            cy = int(ov.get("y", 720))
            r = max(30, int(ov.get("r", 110)))
            ring_sz = r * 2
            arrow_from = str(ov.get("arrow_from", "top_right")).lower()
            ang, dx, dy = arrow_dirs.get(arrow_from, arrow_dirs["top_right"])

            ring_in = overlay_asset_indices["red_ring"]
            ring_lbl = f"ov_ring_{idx}"
            rx = cx - r
            ry = cy - r
            filters.append(
                f"[{ring_in}:v]loop=loop=-1:size=1:start=0,fps={fps:.4f},"
                f"trim=duration={dur:.3f},setpts=PTS-STARTPTS,"
                f"scale={ring_sz}:{ring_sz},format=rgba,"
                f"fade=in:st=0:d=0.12:alpha=1,"
                f"setpts=PTS-STARTPTS+{start:.3f}/TB[{ring_lbl}]"
            )
            nxt1 = f"ov_ptr1_{idx}"
            filters.append(
                f"[{cur}][{ring_lbl}]overlay={rx}:{ry}:enable='{enable_expr}':eof_action=pass[{nxt1}]"
            )
            cur = nxt1

            arrow_in = overlay_asset_indices["red_arrow"]
            arrow_lbl = f"ov_arr_{idx}"
            ax = int(round(cx + (r + 150) * dx))
            ay = int(round(cy + (r + 150) * dy))
            rot_part = (
                f",rotate=a={ang:.5f}:c=none:ow=rotw({ang:.5f}):oh=roth({ang:.5f})"
                if abs(ang) > 1e-4
                else ""
            )
            filters.append(
                f"[{arrow_in}:v]loop=loop=-1:size=1:start=0,fps={fps:.4f},"
                f"trim=duration={dur:.3f},setpts=PTS-STARTPTS,"
                f"scale=260:-1,format=rgba{rot_part},"
                f"fade=in:st=0:d=0.12:alpha=1,"
                f"setpts=PTS-STARTPTS+{start:.3f}/TB[{arrow_lbl}]"
            )
            nxt2 = f"ov_ptr2_{idx}"
            filters.append(
                f"[{cur}][{arrow_lbl}]overlay=x={ax}-w/2:y={ay}-h/2:enable='{enable_expr}':eof_action=pass[{nxt2}]"
            )
            cur = nxt2

            label = str(ov.get("label", "")).strip()
            if label:
                lx = max(40, min(900, int(round(cx + (r + 295) * dx - len(label) * 18))))
                ly = max(170, min(1680, int(round(cy + (r + 280) * dy - 32))))
                txt_file = tmp_dir / f"ov_ptrlbl_{idx}.txt"
                txt_file.write_text(label, encoding="utf-8", newline="\n")
                nxt3 = f"ov_ptr3_{idx}"
                filters.append(
                    f"[{cur}]drawtext=fontfile='{font_esc}':textfile='{escape_ff_path(txt_file)}':"
                    f"expansion=none:fontsize=64:fontcolor=0xFFE600:"
                    f"borderw=7:bordercolor=0x000000:shadowx=3:shadowy=3:shadowcolor=0x000000@0.9:"
                    f"x={lx}:y={ly}:alpha='{alpha_expr}':enable='{enable_expr}'[{nxt3}]"
                )
                cur = nxt3

        elif otype == "sound_label":
            raw_txt = str(ov.get("text", "")).strip()
            if not raw_txt:
                continue
            fsize = int(ov.get("size", 48))
            sy = int(ov.get("y", 720))
            x_expr = str(int(ov["x"])) if "x" in ov and ov["x"] is not None else "(w-text_w)/2"
            txt_file = tmp_dir / f"ov_snd_{idx}.txt"
            txt_file.write_text(raw_txt, encoding="utf-8", newline="\n")
            lbl = f"ov_snd_{idx}"
            filters.append(
                f"[{cur}]drawtext=fontfile='{font_esc}':textfile='{escape_ff_path(txt_file)}':"
                f"expansion=none:fontsize={fsize}:fontcolor=0xFFE600:"
                f"borderw=5:bordercolor=0x000000:shadowx=2:shadowy=2:shadowcolor=0x000000@0.9:"
                f"x={x_expr}:y={sy}:alpha='{alpha_expr}':enable='{enable_expr}'[{lbl}]"
            )
            cur = lbl

        elif otype == "number_badge":
            num_txt = str(ov.get("n", "1"))
            bx = int(ov.get("x", 540))
            by = int(ov.get("y", 960))
            badge_in = overlay_asset_indices["orange_badge"]
            badge_lbl = f"ov_bdg_{idx}"
            filters.append(
                f"[{badge_in}:v]loop=loop=-1:size=1:start=0,fps={fps:.4f},"
                f"trim=duration={dur:.3f},setpts=PTS-STARTPTS,format=rgba,"
                f"fade=in:st=0:d=0.10:alpha=1,"
                f"setpts=PTS-STARTPTS+{start:.3f}/TB[{badge_lbl}]"
            )
            nxt1 = f"ov_bdgov_{idx}"
            filters.append(
                f"[{cur}][{badge_lbl}]overlay={bx - 60}:{by - 60}:enable='{enable_expr}':eof_action=pass[{nxt1}]"
            )
            txt_file = tmp_dir / f"ov_bdg_{idx}.txt"
            txt_file.write_text(num_txt, encoding="utf-8", newline="\n")
            nxt2 = f"ov_bdgtxt_{idx}"
            filters.append(
                f"[{nxt1}]drawtext=fontfile='{font_esc}':textfile='{escape_ff_path(txt_file)}':"
                f"expansion=none:fontsize=60:fontcolor=0xFFFFFF:"
                f"borderw=4:bordercolor=0x000000:"
                f"x={bx}-text_w/2:y={by}-text_h/2:enable='{enable_expr}'[{nxt2}]"
            )
            cur = nxt2

        elif otype == "subscribe_cta":
            by = int(ov.get("y", 820))
            if custom_cta_idx is not None:
                cta_lbl = f"ov_ccta_{idx}"
                filters.append(
                    f"[{custom_cta_idx}:v]trim=duration={dur:.3f},setpts=PTS-STARTPTS,"
                    f"fps={fps:.4f},scale=720:-1,format=rgba,"
                    f"setpts=PTS-STARTPTS+{start:.3f}/TB[{cta_lbl}]"
                )
                nxt = f"ov_ctaov_{idx}"
                filters.append(
                    f"[{cur}][{cta_lbl}]overlay=(W-w)/2:{by}:enable='{enable_expr}':eof_action=pass[{nxt}]"
                )
                cur = nxt
                continue

            bw, bh = 700, 130
            bx = (CANVAS_W - bw) // 2  # 190
            t_like = min(end, start + 0.5)
            t_sub = min(end, start + 1.1)
            t_bell = min(end, start + 1.5)

            bar_bg = f"ov_ctabg_{idx}"
            bar_bd = f"ov_ctabd_{idx}"
            filters.append(
                f"[{cur}]drawbox=x={bx}:y={by}:w={bw}:h={bh}:"
                f"color=0xFFFFFF@0.97:t=fill:enable='{enable_expr}'[{bar_bg}]"
            )
            filters.append(
                f"[{bar_bg}]drawbox=x={bx}:y={by}:w={bw}:h={bh}:"
                f"color=0xE5E7EB@1.0:t=4:enable='{enable_expr}'[{bar_bd}]"
            )
            cur = bar_bd

            # Thumb icon (gray -> blue)
            thumb_file = tmp_dir / f"ov_thumb_{idx}.txt"
            thumb_file.write_text("\U0001f44d", encoding="utf-8", newline="\n")
            thumb_esc = escape_ff_path(thumb_file)
            for s_lbl, col, t_a, t_b in (
                ("g", "0x9CA3AF", start, t_like),
                ("b", "0x2563EB", t_like, end),
            ):
                if t_b <= t_a:
                    continue
                nxt = f"ov_th_{idx}_{s_lbl}"
                filters.append(
                    f"[{cur}]drawtext=fontfile='{sym_font_esc}':textfile='{thumb_esc}':"
                    f"expansion=none:fontsize=54:fontcolor={col}:"
                    f"x={bx + 52}:y={by + 36}:enable='between(t\\,{t_a:.3f}\\,{t_b:.3f})'[{nxt}]"
                )
                cur = nxt

            # Subscribe button box + text (gray SUBSCRIBE -> red SUBSCRIBED)
            sub_txt1 = tmp_dir / f"ov_sub1_{idx}.txt"
            sub_txt1.write_text("SUBSCRIBE", encoding="utf-8", newline="\n")
            sub_txt2 = tmp_dir / f"ov_sub2_{idx}.txt"
            sub_txt2.write_text("SUBSCRIBED", encoding="utf-8", newline="\n")
            btn_x, btn_y, btn_w, btn_h = bx + 190, by + 25, 320, 80
            for s_lbl, bcol, tfile, t_a, t_b in (
                ("g", "0x6B7280", sub_txt1, start, t_sub),
                ("r", "0xE11D1D", sub_txt2, t_sub, end),
            ):
                if t_b <= t_a:
                    continue
                en_sub = f"between(t\\,{t_a:.3f}\\,{t_b:.3f})"
                b_lbl = f"ov_sbtn_{idx}_{s_lbl}"
                t_lbl = f"ov_stxt_{idx}_{s_lbl}"
                filters.append(
                    f"[{cur}]drawbox=x={btn_x}:y={btn_y}:w={btn_w}:h={btn_h}:"
                    f"color={bcol}@1.0:t=fill:enable='{en_sub}'[{b_lbl}]"
                )
                filters.append(
                    f"[{b_lbl}]drawtext=fontfile='{font_esc}':textfile='{escape_ff_path(tfile)}':"
                    f"expansion=none:fontsize=34:fontcolor=0xFFFFFF:"
                    f"x={btn_x}+({btn_w}-text_w)/2:y={btn_y}+({btn_h}-text_h)/2:"
                    f"enable='{en_sub}'[{t_lbl}]"
                )
                cur = t_lbl

            # Bell icon (gray -> gold)
            bell_file = tmp_dir / f"ov_bell_{idx}.txt"
            bell_file.write_text("\U0001f514", encoding="utf-8", newline="\n")
            bell_esc = escape_ff_path(bell_file)
            for s_lbl, col, t_a, t_b in (
                ("g", "0x9CA3AF", start, t_bell),
                ("y", "0xF5B700", t_bell, end),
            ):
                if t_b <= t_a:
                    continue
                nxt = f"ov_bl_{idx}_{s_lbl}"
                filters.append(
                    f"[{cur}]drawtext=fontfile='{sym_font_esc}':textfile='{bell_esc}':"
                    f"expansion=none:fontsize=54:fontcolor={col}:"
                    f"x={bx + 575}:y={by + 36}:enable='between(t\\,{t_a:.3f}\\,{t_b:.3f})'[{nxt}]"
                )
                cur = nxt

        elif otype == "screenshot_popup":
            in_idx, meta = popup_map[id(ov)]
            max_w = int(ov.get("max_w", 920))
            max_h = int(ov.get("max_h", 620))
            pw, ph = fit_box(meta["width"] or 900, meta["height"] or 500, max_w, max_h)
            px = (CANVAS_W - pw) // 2
            py = int(ov.get("y", 335))
            motion = str(ov.get("motion", "none"))

            bg_lbl = f"ov_popbg_{idx}"
            filters.append(
                f"[{cur}]drawbox=x={px - 4}:y={py - 4}:w={pw + 8}:h={ph + 8}:"
                f"color=0x0E0E12@0.92:t=fill:enable='{enable_expr}'[{bg_lbl}]"
            )
            cur = bg_lbl

            bdr_lbl = f"ov_popbd_{idx}"
            filters.append(
                f"[{cur}]drawbox=x={px - 4}:y={py - 4}:w={pw + 8}:h={ph + 8}:"
                f"color=0xFFFFFF@0.28:t=2:enable='{enable_expr}'[{bdr_lbl}]"
            )
            cur = bdr_lbl

            chain = [
                f"[{in_idx}:v]trim=duration={dur:.3f},setpts=PTS-STARTPTS,fps={fps:.4f}",
                f"scale={pw}:{ph}:force_original_aspect_ratio=disable",
            ]
            chain.extend(build_motion_filters(pw, ph, dur, motion))
            chain.append("setsar=1,format=rgba")
            pop_rgba = f"ov_poprgba_{idx}"
            filters.append(",".join(chain) + f"[{pop_rgba}]")

            mask_expr = build_rounded_rect_mask_expr(pw, ph, 22)
            pop_mask = f"ov_popmask_{idx}"
            filters.append(
                f"color=c=black:s={pw}x{ph}:r={fps:.4f}:d=0.04,"
                f"format=gray,geq=lum='{mask_expr}',"
                f"loop=loop=-1:size=1:start=0,fps={fps:.4f},trim=duration={dur:.3f}[{pop_mask}]"
            )
            pop_rnd = f"ov_poprnd_{idx}"
            filters.append(
                f"[{pop_rgba}][{pop_mask}]alphamerge,"
                f"setpts=PTS-STARTPTS+{start:.3f}/TB[{pop_rnd}]"
            )
            next_lbl = f"ov_pop_{idx}"
            filters.append(
                f"[{cur}][{pop_rnd}]overlay={px}:{py}:enable='{enable_expr}':eof_action=pass[{next_lbl}]"
            )
            cur = next_lbl

        elif otype == "highlight_box":
            hx = int(ov.get("x", 120))
            hy = int(ov.get("y", 600))
            hw = int(ov.get("w", 840))
            hh = int(ov.get("h", 64))
            color = str(ov.get("color", "0xFACC15"))
            opacity = float(ov.get("opacity", 0.32))
            fill_lbl = f"ov_hbf_{idx}"
            bdr_lbl = f"ov_hbb_{idx}"
            filters.append(
                f"[{cur}]drawbox=x={hx}:y={hy}:w={hw}:h={hh}:"
                f"color={color}@{opacity:.2f}:t=fill:enable='{enable_expr}'[{fill_lbl}]"
            )
            filters.append(
                f"[{fill_lbl}]drawbox=x={hx}:y={hy}:w={hw}:h={hh}:"
                f"color={color}@0.85:t=2:enable='{enable_expr}'[{bdr_lbl}]"
            )
            cur = bdr_lbl

        elif otype == "headline_banner":
            raw_txt = str(ov.get("text", "")).strip()
            if not raw_txt:
                continue
            wrapped = textwrap.wrap(raw_txt, width=26)[:2]
            lines_txt = "\n".join(wrapped)
            n_lines = len(wrapped)
            bw = int(ov.get("width", 920))
            bh = 74 if n_lines == 1 else 124
            bx = (CANVAS_W - bw) // 2
            by = int(ov.get("y", 190))
            accent = str(ov.get("accent", "0xF59E0B"))

            bg_lbl = f"ov_hlbg_{idx}"
            bdr_lbl = f"ov_hlbd_{idx}"
            bar_lbl = f"ov_hlbar_{idx}"
            txt_lbl = f"ov_hltxt_{idx}"
            filters.append(
                f"[{cur}]drawbox=x={bx}:y={by}:w={bw}:h={bh}:"
                f"color=0x0E0E12@0.90:t=fill:enable='{enable_expr}'[{bg_lbl}]"
            )
            filters.append(
                f"[{bg_lbl}]drawbox=x={bx}:y={by}:w={bw}:h={bh}:"
                f"color=0xFFFFFF@0.24:t=2:enable='{enable_expr}'[{bdr_lbl}]"
            )
            filters.append(
                f"[{bdr_lbl}]drawbox=x={bx}:y={by}:w=8:h={bh}:"
                f"color={accent}@0.95:t=fill:enable='{enable_expr}'[{bar_lbl}]"
            )
            txt_file = tmp_dir / f"ov_hl_{idx}.txt"
            txt_file.write_text(lines_txt, encoding="utf-8", newline="\n")
            filters.append(
                f"[{bar_lbl}]drawtext=fontfile='{font_esc}':textfile='{escape_ff_path(txt_file)}':"
                f"expansion=none:fontsize=40:fontcolor=0xFFFFFF:line_spacing=8:"
                f"x={bx + 28}:y={by + (16 if n_lines == 1 else 18)}:"
                f"alpha='{alpha_expr}':enable='{enable_expr}'[{txt_lbl}]"
            )
            cur = txt_lbl

        elif otype == "source_tag":
            raw_txt = str(ov.get("text", "")).strip()
            if not raw_txt:
                continue
            sx = int(ov.get("x", 64))
            sy = int(ov.get("y", 185))
            sw = max(220, min(640, len(raw_txt) * 16 + 44))
            sh = 46
            bg_lbl = f"ov_srcbg_{idx}"
            bdr_lbl = f"ov_srcbd_{idx}"
            txt_lbl = f"ov_srctxt_{idx}"
            filters.append(
                f"[{cur}]drawbox=x={sx}:y={sy}:w={sw}:h={sh}:"
                f"color=0x0E0E12@0.86:t=fill:enable='{enable_expr}'[{bg_lbl}]"
            )
            filters.append(
                f"[{bg_lbl}]drawbox=x={sx}:y={sy}:w={sw}:h={sh}:"
                f"color=0xFFFFFF@0.24:t=1:enable='{enable_expr}'[{bdr_lbl}]"
            )
            txt_file = tmp_dir / f"ov_src_{idx}.txt"
            txt_file.write_text(raw_txt, encoding="utf-8", newline="\n")
            filters.append(
                f"[{bdr_lbl}]drawtext=fontfile='{font_esc}':textfile='{escape_ff_path(txt_file)}':"
                f"expansion=none:fontsize=24:fontcolor=0xE5E7EB:"
                f"x={sx + 18}:y={sy + 11}:alpha='{alpha_expr}':enable='{enable_expr}'[{txt_lbl}]"
            )
            cur = txt_lbl

        elif otype in ("stat_card", "callout"):
            pos = str(ov.get("position", "top_center"))
            card_w = int(ov.get("width", 780 if "center" in pos else 660))
            card_h = int(ov.get("height", 154 if otype == "stat_card" else 118))
            x = (CANVAS_W - card_w) // 2 if "center" in pos else 70
            y = 190 if "top" in pos else 1280
            accent = str(ov.get("accent", "0xF59E0B" if otype == "stat_card" else "0x38BDF8"))

            bg_lbl = f"ov_cbg_{idx}"
            bdr_lbl = f"ov_cbd_{idx}"
            bar_lbl = f"ov_cbar_{idx}"
            filters.append(
                f"[{cur}]drawbox=x={x}:y={y}:w={card_w}:h={card_h}:"
                f"color=0x0E0E12@0.88:t=fill:enable='{enable_expr}'[{bg_lbl}]"
            )
            filters.append(
                f"[{bg_lbl}]drawbox=x={x}:y={y}:w={card_w}:h={card_h}:"
                f"color=0xFFFFFF@0.22:t=2:enable='{enable_expr}'[{bdr_lbl}]"
            )
            filters.append(
                f"[{bdr_lbl}]drawbox=x={x}:y={y}:w=6:h={card_h}:"
                f"color={accent}@0.95:t=fill:enable='{enable_expr}'[{bar_lbl}]"
            )
            cur = bar_lbl

            if otype == "stat_card":
                rows = [
                    (str(ov.get("eyebrow", "KEY STAT")).upper(), 20, "0x9CA3AF", y + 18),
                    (str(ov.get("value", "")), 48, "0xFFFFFF", y + 46),
                    (str(ov.get("subtext", "")), 22, "0xD1D5DB", y + 108),
                ]
            else:
                rows = [
                    (str(ov.get("title", "")), 30, "0xFFFFFF", y + 20),
                    (str(ov.get("body", "")), 22, "0xD1D5DB", y + 66),
                ]

            for r_idx, (txt, fsize, color, ry) in enumerate(rows):
                if not txt.strip():
                    continue
                txt_file = tmp_dir / f"ov_card_{idx}_{r_idx}.txt"
                txt_file.write_text(txt, encoding="utf-8", newline="\n")
                nxt = f"ov_ctxt_{idx}_{r_idx}"
                filters.append(
                    f"[{cur}]drawtext=fontfile='{font_esc}':textfile='{escape_ff_path(txt_file)}':"
                    f"expansion=none:fontsize={fsize}:fontcolor={color}:x={x + 26}:y={ry}:"
                    f"alpha='{alpha_expr}':enable='{enable_expr}'[{nxt}]"
                )
                cur = nxt

    return cur


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Render a 1080x1920 faceless YouTube Shorts commentary video."
    )
    parser.add_argument("--voiceover", required=True, help="User voiceover audio/video path.")
    parser.add_argument("--timeline-json", required=True, help="Visual timeline JSON array.")
    parser.add_argument("--output", required=True, help="Output MP4 path.")
    parser.add_argument("--cuts-json", default=None, help="Optional voiceover cuts JSON.")
    parser.add_argument("--overlays-json", default=None, help="Optional overlays JSON.")
    parser.add_argument(
        "--sfx-json", default=None, help="Optional SFX triggers JSON [{path, time, volume_db}]."
    )
    parser.add_argument("--subtitles", default=None, help="Optional .ass or .srt subtitles.")
    parser.add_argument("--font", default=DEFAULT_FONT, help="TTF font path.")
    parser.add_argument(
        "--captions-fontsdir",
        default=DEFAULT_FONTSDIR,
        help="Directory containing caption fonts for libass.",
    )
    parser.add_argument(
        "--grade",
        choices=["punchy", "none"],
        default="punchy",
        help="Color grade applied to video canvas before overlays. Default: punchy.",
    )
    parser.add_argument("--music", default=None, help="Background music path.")
    parser.add_argument("--no-music", action="store_true", help="Disable music bed.")
    parser.add_argument("--music-lufs", type=float, default=-19.0, help="Music target LUFS. Default: -19.0.")
    parser.add_argument("--music-db", type=float, default=0.0, help="Extra music trim dB.")
    parser.add_argument("--watermark", default=None, help="Optional watermark image.")
    parser.add_argument(
        "--watermark-pos",
        choices=["top_center", "bottom_center", "center_low"],
        default="bottom_center",
    )
    parser.add_argument("--watermark-width", type=int, default=280)
    parser.add_argument("--watermark-opacity", type=float, default=0.85)
    parser.add_argument("--fps", type=float, default=30.0, help="Output FPS. Default: 30.0.")
    parser.add_argument("--verify-frames", default=None, help="Directory for 5 QA PNGs.")
    args = parser.parse_args()

    ffmpeg_bin = require_bin("ffmpeg")
    ffprobe_bin = require_bin("ffprobe")

    vo_path = Path(args.voiceover).expanduser().resolve()
    if not vo_path.exists():
        sys.exit(f"Error: voiceover file not found: {vo_path}")
    out_path = Path(args.output).expanduser().resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    font_path = resolve_font(args.font)

    vo_meta = probe_media(ffprobe_bin, vo_path)
    if not vo_meta["has_audio"]:
        sys.exit(f"Error: voiceover file has no audio stream: {vo_path}")
    vo_dur = vo_meta["duration"]

    cuts = load_json_file(args.cuts_json)
    if not cuts:
        cuts = [{"start": 0.0, "end": vo_dur}]
    else:
        cuts = [
            {"start": max(0.0, float(c["start"])), "end": min(vo_dur, float(c["end"]))}
            for c in cuts
            if float(c["end"]) > float(c["start"])
        ]
    total_dur = sum(c["end"] - c["start"] for c in cuts)
    if total_dur <= 0.1:
        sys.exit("Error: total voiceover duration after cuts must be > 0.1s.")

    timeline = load_json_file(args.timeline_json)
    if not timeline:
        sys.exit("Error: timeline JSON is empty.")
    overlays = load_json_file(args.overlays_json)
    sfx_events = load_json_file(args.sfx_json)

    for sfx in sfx_events:
        sp = Path(sfx["path"]).expanduser().resolve()
        if not sp.exists():
            sys.exit(f"Error: SFX file not found: {sp}")
        smeta = probe_media(ffprobe_bin, sp)
        if not smeta["has_audio"]:
            sys.exit(f"Error: SFX file has no audio stream: {sp}")
        sfx["_resolved"] = sp

    # Ensure PNG assets exist if pointer or number_badge overlays are requested
    need_assets = any(
        str(ov.get("type", "")).lower() in ("pointer", "number_badge") for ov in overlays
    )
    overlay_assets = ensure_assets() if need_assets else {}

    # Check optional custom subscribe_cta asset
    custom_cta_path: Path | None = None
    if any(str(ov.get("type", "")).lower() == "subscribe_cta" for ov in overlays):
        ov_dir = SKILL_ROOT / "assets" / "overlays"
        for ext in (".mov", ".webm", ".png"):
            cand = ov_dir / f"subscribe_cta{ext}"
            if cand.exists():
                custom_cta_path = cand
                break

    seg_records: list[dict] = []
    for seg in timeline:
        p = Path(seg["path"]).expanduser().resolve()
        if not p.exists():
            sys.exit(f"Error: timeline media not found: {p}")
        meta = probe_media(ffprobe_bin, p)
        if not meta["has_video"] and not meta["is_image"]:
            sys.exit(f"Error: timeline file has no video/image stream: {p}")
        seg_records.append({"seg": seg, "path": p, "meta": meta})

    popup_records: list[dict] = []
    for ov in overlays:
        if str(ov.get("type", "")).lower() == "screenshot_popup":
            p = Path(ov["path"]).expanduser().resolve()
            if not p.exists():
                sys.exit(f"Error: popup screenshot not found: {p}")
            popup_records.append({"ov": ov, "path": p, "meta": probe_media(ffprobe_bin, p)})

    with tempfile.TemporaryDirectory(prefix="commentary_") as tmp:
        tmp_dir = Path(tmp)
        cmd: list[str] = [ffmpeg_bin, "-y", "-i", str(vo_path)]
        input_idx = 1

        for rec in seg_records:
            seg = rec["seg"]
            meta = rec["meta"]
            p = rec["path"]
            seg_dur = max(0.05, float(seg["end"]) - float(seg["start"]))
            speed = max(0.25, float(seg.get("speed", 1.0)))
            src_start = max(0.0, float(seg.get("src_start", 0.0)))
            motion = str(seg.get("motion", "zoom_in")).lower()
            need_src_dur = 0.1 if motion == "freeze" else (seg_dur * speed)

            if meta["is_image"]:
                cmd.extend(["-loop", "1", "-t", f"{seg_dur + 0.15:.3f}", "-i", str(p)])
                rec["trim_start"] = 0.0
            else:
                src_dur = meta["duration"]
                if src_dur > 0 and src_start >= src_dur:
                    src_start = 0.0
                if src_dur > 0 and (src_dur - src_start) >= need_src_dur + 0.25:
                    cmd.extend(
                        ["-ss", f"{src_start:.3f}", "-t", f"{need_src_dur + 0.25:.3f}", "-i", str(p)]
                    )
                    rec["trim_start"] = 0.0
                else:
                    cmd.extend(["-stream_loop", "-1", "-i", str(p)])
                    rec["trim_start"] = src_start
            rec["input_idx"] = input_idx
            input_idx += 1

        popup_inputs: list[tuple[int, dict, dict]] = []
        for prec in popup_records:
            ov = prec["ov"]
            meta = prec["meta"]
            p = prec["path"]
            dur = max(0.1, float(ov["end"]) - float(ov["start"]))
            if meta["is_image"]:
                cmd.extend(["-loop", "1", "-t", f"{dur + 0.15:.3f}", "-i", str(p)])
            else:
                cmd.extend(["-stream_loop", "-1", "-t", f"{dur + 0.15:.3f}", "-i", str(p)])
            popup_inputs.append((input_idx, ov, meta))
            input_idx += 1

        overlay_asset_indices: dict[str, int] = {}
        for key in ("red_ring", "red_arrow", "orange_badge"):
            if key in overlay_assets:
                cmd.extend(["-i", str(overlay_assets[key])])
                overlay_asset_indices[key] = input_idx
                input_idx += 1

        custom_cta_idx: int | None = None
        if custom_cta_path is not None:
            if custom_cta_path.suffix.lower() in IMAGE_EXTS:
                cmd.extend(["-loop", "1", "-i", str(custom_cta_path)])
            else:
                cmd.extend(["-stream_loop", "-1", "-i", str(custom_cta_path)])
            custom_cta_idx = input_idx
            input_idx += 1

        music_idx = None
        default_music = SKILL_ROOT / "assets" / "music" / "default_bed.mp3"
        m_path: Path | None = None
        if not args.no_music:
            if args.music:
                m_path = Path(args.music).expanduser().resolve()
                if not m_path.exists():
                    sys.exit(f"Error: music file not found: {m_path}")
            elif default_music.exists():
                m_path = default_music
        if m_path is not None:
            cmd.extend(["-stream_loop", "-1", "-i", str(m_path)])
            music_idx = input_idx
            input_idx += 1

        wm_idx = None
        if args.watermark:
            wm_path = Path(args.watermark).expanduser().resolve()
            if not wm_path.exists():
                sys.exit(f"Error: watermark file not found: {wm_path}")
            cmd.extend(["-i", str(wm_path)])
            wm_idx = input_idx
            input_idx += 1

        sfx_inputs: list[tuple[int, dict]] = []
        for sfx in sfx_events:
            cmd.extend(["-i", str(sfx["_resolved"])])
            sfx_inputs.append((input_idx, sfx))
            input_idx += 1

        filters: list[str] = []
        fps = float(args.fps)

        # 1. Matte dark base canvas
        filters.append(
            f"color=c=0x0A0A0C:s={CANVAS_W}x{CANVAS_H}:r={fps:.4f}:d={total_dur:.3f}[base_0]"
        )
        cur_canvas = "base_0"

        # 2. Build and composite each timeline segment
        clip_audio_labels: list[str] = []
        for i, rec in enumerate(seg_records):
            seg = rec["seg"]
            meta = rec["meta"]
            in_idx = rec["input_idx"]
            seg_start = max(0.0, float(seg["start"]))
            seg_end = min(total_dur, float(seg["end"]))
            if seg_end <= seg_start:
                continue
            seg_dur = seg_end - seg_start
            speed = max(0.25, float(seg.get("speed", 1.0)))
            need_src_dur = seg_dur * speed
            trim_st = rec["trim_start"]

            src_w = meta["width"] or 1280
            src_h = meta["height"] or 720
            mode = str(seg.get("mode", "auto")).lower()
            if mode == "auto":
                mode = "fill"
            motion = str(seg.get("motion", "zoom_in")).lower()
            focus_x = max(0.0, min(1.0, float(seg.get("focus_x", 0.5))))
            focus_y = max(0.0, min(1.0, float(seg.get("focus_y", 0.5))))
            seg_zoom = max(1.0, float(seg.get("zoom", 1.0)))
            use_blur = bool(seg.get("blur", False))

            if meta["is_image"]:
                prep = f"[{in_idx}:v]trim=duration={seg_dur:.3f},setpts=PTS-STARTPTS,fps={fps:.4f}"
            elif motion == "freeze":
                prep = (
                    f"[{in_idx}:v]trim=start={trim_st:.3f}:duration=0.100,setpts=PTS-STARTPTS,"
                    f"fps={fps:.4f},loop=loop=-1:size=1:start=0,"
                    f"trim=duration={seg_dur:.3f},setpts=PTS-STARTPTS"
                )
            else:
                prep = (
                    f"[{in_idx}:v]trim=start={trim_st:.3f}:duration={need_src_dur:.3f},"
                    f"setpts=(PTS-STARTPTS)/{speed:.4f},fps={fps:.4f}"
                )

            if mode == "fill":
                steps = [
                    prep,
                    f"scale=w='ceil(iw*max({CANVAS_W}/iw,{CANVAS_H}/ih)*{seg_zoom:.4f}/2)*2':"
                    f"h='ceil(ih*max({CANVAS_W}/iw,{CANVAS_H}/ih)*{seg_zoom:.4f}/2)*2'",
                    f"crop={CANVAS_W}:{CANVAS_H}:x='(iw-{CANVAS_W})*{focus_x:.3f}':y='(ih-{CANVAS_H})*{focus_y:.3f}'",
                ]
                steps.extend(build_motion_filters(CANVAS_W, CANVAS_H, seg_dur, motion))
                if use_blur:
                    steps.append("gblur=sigma=28,eq=brightness=-0.06")
                steps.append(f"setsar=1,setpts=PTS-STARTPTS+{seg_start:.3f}/TB[seg_{i}]")
                filters.append(",".join(steps))
            else:
                cw, ch = fit_box(src_w, src_h, CARD_MAX_W, CARD_MAX_H)
                cx = (CANVAS_W - cw) // 2
                cy = max(310, 310 + (930 - ch) // 2)

                filters.append(f"{prep}[seg_prep_{i}]")
                filters.append(f"[seg_prep_{i}]split=2[bg_raw_{i}][fg_raw_{i}]")
                filters.append(
                    f"[bg_raw_{i}]scale=w='ceil(iw*max({CANVAS_W}/iw,{CANVAS_H}/ih)/2)*2':"
                    f"h='ceil(ih*max({CANVAS_W}/iw,{CANVAS_H}/ih)/2)*2',"
                    f"crop={CANVAS_W}:{CANVAS_H},gblur=sigma=26,"
                    f"eq=brightness=-0.20:saturation=0.85,"
                    f"drawbox=x={cx - 3}:y={cy - 3}:w={cw + 6}:h={ch + 6}:"
                    f"color=0xFFFFFF@0.24:t=3[seg_bg_{i}]"
                )
                fg_steps = [
                    f"[fg_raw_{i}]scale={cw}:{ch}:force_original_aspect_ratio=disable",
                ]
                fg_steps.extend(build_motion_filters(cw, ch, seg_dur, motion))
                if use_blur:
                    fg_steps.append("gblur=sigma=28,eq=brightness=-0.06")
                fg_steps.append(f"setsar=1,format=rgba[fg_rgba_{i}]")
                filters.append(",".join(fg_steps))

                mask_expr = build_rounded_rect_mask_expr(cw, ch, CARD_RADIUS)
                filters.append(
                    f"color=c=black:s={cw}x{ch}:r={fps:.4f}:d=0.04,"
                    f"format=gray,geq=lum='{mask_expr}',"
                    f"loop=loop=-1:size=1:start=0,fps={fps:.4f},trim=duration={seg_dur:.3f}[card_mask_{i}]"
                )
                filters.append(f"[fg_rgba_{i}][card_mask_{i}]alphamerge[fg_round_{i}]")
                filters.append(
                    f"[seg_bg_{i}][fg_round_{i}]overlay={cx}:{cy}:shortest=1,"
                    f"setpts=PTS-STARTPTS+{seg_start:.3f}/TB[seg_{i}]"
                )

            nxt_canvas = f"stage_seg_{i}"
            filters.append(
                f"[{cur_canvas}][seg_{i}]overlay=0:0:enable='between(t\\,{seg_start:.3f}\\,{seg_end:.3f})':eof_action=pass[{nxt_canvas}]"
            )
            cur_canvas = nxt_canvas

            clip_db = seg.get("clip_audio_db")
            if clip_db is not None and meta["has_audio"] and not meta["is_image"] and motion != "freeze":
                delay_ms = int(round(seg_start * 1000))
                tempo_filter = ""
                if abs(speed - 1.0) > 0.01:
                    clamped_spd = min(2.0, max(0.5, speed))
                    tempo_filter = f",atempo={clamped_spd:.4f}"
                ca_lbl = f"ca_{i}"
                filters.append(
                    f"[{in_idx}:a]atrim=start={trim_st:.3f}:duration={need_src_dur:.3f},"
                    f"asetpts=PTS-STARTPTS{tempo_filter},"
                    f"aresample=48000,aformat=channel_layouts=stereo,"
                    f"volume={float(clip_db):.1f}dB,"
                    f"adelay={delay_ms}|{delay_ms},apad=whole_dur={total_dur:.3f}[{ca_lbl}]"
                )
                clip_audio_labels.append(f"[{ca_lbl}]")

        # 2b. Punchy color grade on composited footage before overlays
        if args.grade == "punchy":
            filters.append(
                f"[{cur_canvas}]eq=contrast=1.08:saturation=1.28,unsharp=5:5:0.7[stage_graded]"
            )
            cur_canvas = "stage_graded"

        # 3. Overlays (pointers, sound labels, badges, subscribe CTA, flashes, tints, cards)
        font_esc = escape_ff_path(font_path)
        if overlays:
            cur_canvas = add_overlays(
                filters,
                cur_canvas,
                overlays,
                popup_inputs,
                overlay_asset_indices,
                custom_cta_idx,
                font_esc,
                fps,
                tmp_dir,
            )

        # 4. Word-synced ASS/SRT captions
        if args.subtitles:
            sub_path = Path(args.subtitles).expanduser().resolve()
            if not sub_path.exists():
                sys.exit(f"Error: subtitle file not found: {sub_path}")
            sub_esc = escape_ff_path(sub_path)
            cap_fontsdir = Path(args.captions_fontsdir).expanduser().resolve()
            if not cap_fontsdir.exists():
                cap_fontsdir = font_path.parent
            font_dir_esc = escape_ff_path(cap_fontsdir)
            if sub_path.suffix.lower() == ".ass":
                filters.append(
                    f"[{cur_canvas}]ass='{sub_esc}':fontsdir='{font_dir_esc}'[stage_sub]"
                )
            else:
                filters.append(
                    f"[{cur_canvas}]subtitles='{sub_esc}':fontsdir='{font_dir_esc}'[stage_sub]"
                )
            cur_canvas = "stage_sub"

        # 5. Optional watermark (strictly away from corners)
        if wm_idx is not None:
            wm_w = max(80, int(args.watermark_width))
            wm_op = min(1.0, max(0.05, float(args.watermark_opacity)))
            wm_y_map = {"top_center": 210, "center_low": 1245, "bottom_center": 1480}
            wm_y = wm_y_map[args.watermark_pos]
            filters.append(
                f"[{wm_idx}:v]scale={wm_w}:-1,format=rgba,"
                f"colorchannelmixer=aa={wm_op:.2f},"
                f"loop=loop=-1:size=1:start=0,fps={fps:.4f},trim=duration={total_dur:.3f}[wm_loop]"
            )
            filters.append(
                f"[{cur_canvas}][wm_loop]overlay=(W-w)/2:{wm_y}:shortest=1[stage_wm]"
            )
            cur_canvas = "stage_wm"

        filters.append(f"[{cur_canvas}]format=yuv420p[v_out]")

        # 6. Voiceover jump-cuts + loudnorm + ducked music + clip soundbites + SFX
        n_cuts = len(cuts)
        if n_cuts == 1:
            st, en = cuts[0]["start"], cuts[0]["end"]
            filters.append(
                f"[0:a]atrim=start={st:.3f}:end={en:.3f},asetpts=PTS-STARTPTS[vo_joined]"
            )
        else:
            a_splits = "".join(f"[vo_s_{i}]" for i in range(n_cuts))
            filters.append(f"[0:a]asplit={n_cuts}{a_splits}")
            vo_parts = []
            for i, c in enumerate(cuts):
                filters.append(
                    f"[vo_s_{i}]atrim=start={c['start']:.3f}:end={c['end']:.3f},"
                    f"asetpts=PTS-STARTPTS[vo_c_{i}]"
                )
                vo_parts.append(f"[vo_c_{i}]")
            filters.append(f"{''.join(vo_parts)}concat=n={n_cuts}:v=0:a=1[vo_joined]")

        filters.append(
            "[vo_joined]aresample=48000,aformat=channel_layouts=stereo,"
            "loudnorm=I=-14:TP=-1:LRA=11,"
            "aresample=48000,aformat=channel_layouts=stereo[vo_norm]"
        )

        mix_inputs = ["[vo_main]"]
        if music_idx is not None:
            fade_out_st = max(0.0, total_dur - 1.0)
            filters.append("[vo_norm]asplit=2[vo_main][vo_sc]")
            filters.append(
                f"[{music_idx}:a]silenceremove=start_periods=1:start_threshold=-35dB:start_silence=0.05,"
                f"atrim=duration={total_dur:.3f},asetpts=PTS-STARTPTS,"
                f"aresample=48000,aformat=channel_layouts=stereo,"
                f"loudnorm=I={args.music_lufs}:TP=-4:LRA=11,"
                f"aresample=48000,aformat=channel_layouts=stereo,"
                f"volume={args.music_db}dB,"
                f"afade=t=in:st=0:d=0.08,afade=t=out:st={fade_out_st:.3f}:d=0.8[m_bed]"
            )
            filters.append(
                "[m_bed][vo_sc]sidechaincompress=threshold=0.08:ratio=1.8:"
                "attack=30:release=250:makeup=1.2[m_duck]"
            )
            mix_inputs.append("[m_duck]")
        else:
            filters.append("[vo_norm]anull[vo_main]")

        mix_inputs.extend(clip_audio_labels)
        for s_idx, (in_idx, sfx) in enumerate(sfx_inputs):
            t_sec = max(0.0, float(sfx.get("time", 0.0)))
            if t_sec >= total_dur:
                continue
            delay_ms = int(round(t_sec * 1000))
            vol_db = float(sfx.get("volume_db", -6.0))
            sfx_lbl = f"sfx_{s_idx}"
            filters.append(
                f"[{in_idx}:a]aresample=48000,aformat=channel_layouts=stereo,"
                f"volume={vol_db:.1f}dB,"
                f"adelay={delay_ms}|{delay_ms},apad=whole_dur={total_dur:.3f}[{sfx_lbl}]"
            )
            mix_inputs.append(f"[{sfx_lbl}]")

        if len(mix_inputs) == 1:
            filters.append(
                "[vo_main]alimiter=limit=0.89,aresample=48000,aformat=channel_layouts=stereo[a_out]"
            )
        else:
            filters.append(
                f"{''.join(mix_inputs)}amix=inputs={len(mix_inputs)}:duration=first:normalize=0,"
                "alimiter=limit=0.89,aresample=48000,aformat=channel_layouts=stereo[a_out]"
            )

        filter_script = tmp_dir / "filters.txt"
        filter_script.write_text(";\n".join(filters), encoding="utf-8")

        cmd.extend(
            [
                "-/filter_complex",
                str(filter_script),
                "-map",
                "[v_out]",
                "-map",
                "[a_out]",
                "-c:v",
                "libx264",
                "-preset",
                "medium",
                "-crf",
                "18",
                "-c:a",
                "aac",
                "-b:a",
                "192k",
                "-ar",
                "48000",
                "-ac",
                "2",
                "-movflags",
                "+faststart",
                "-t",
                f"{total_dur:.3f}",
                str(out_path),
            ]
        )

        res = subprocess.run(cmd, capture_output=True, text=True)
        if res.returncode != 0:
            print(res.stderr, file=sys.stderr)
            sys.exit(f"FFmpeg render failed with exit code {res.returncode}")

    if args.verify_frames:
        vdir = Path(args.verify_frames).expanduser().resolve()
        vdir.mkdir(parents=True, exist_ok=True)
        stamps = [
            min(0.5, total_dur * 0.15),
            total_dur * 0.25,
            total_dur * 0.50,
            total_dur * 0.75,
            max(0.0, total_dur - 0.5),
        ]
        for i, ts in enumerate(stamps):
            frame_out = vdir / f"{out_path.stem}_frame_{i + 1}.png"
            subprocess.run(
                [
                    ffmpeg_bin,
                    "-y",
                    "-ss",
                    f"{ts:.3f}",
                    "-i",
                    str(out_path),
                    "-frames:v",
                    "1",
                    str(frame_out),
                ],
                capture_output=True,
                check=True,
            )

    out_meta = probe_media(ffprobe_bin, out_path)
    av_diff = abs(out_meta["video_duration"] - out_meta["audio_duration"])
    qa = {
        "output": str(out_path),
        "width": out_meta["width"],
        "height": out_meta["height"],
        "video_duration": round(out_meta["video_duration"], 3),
        "audio_duration": round(out_meta["audio_duration"], 3),
        "av_sync_diff": round(av_diff, 4),
        "qa_frames_dir": str(Path(args.verify_frames).resolve()) if args.verify_frames else None,
    }
    print(json.dumps(qa, indent=2))


if __name__ == "__main__":
    main()
