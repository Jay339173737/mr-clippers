#!/usr/bin/env python3
"""Render a 1080x1920 vertical podcast clip with B-roll, hard-edit motion & invert captions."""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from brand_profiles import resolve_brand

SKILL_ROOT = Path(__file__).resolve().parent.parent
ASSETS_FONTS = SKILL_ROOT / "assets" / "fonts"
_LOCAL_APPDATA = Path(os.environ.get("LOCALAPPDATA", r"C:\Users\jayro\AppData\Local"))

DEFAULT_AVATAR = str(
    _LOCAL_APPDATA
    / "CapCut"
    / "User Data"
    / "Presets"
    / "Combination"
    / "Resources"
    / "c000e74334afaf146e9c9ca5656e666d.jpg"
)
DEFAULT_BADGE = str(
    _LOCAL_APPDATA
    / "CapCut"
    / "User Data"
    / "Presets"
    / "Combination"
    / "Resources"
    / "ab984babbeffb9ebe0e608d461f6734a.jpg"
)
DEFAULT_FONT = str(ASSETS_FONTS / "TikTokSans-Medium.ttf")
DEFAULT_HANDLE_FONT = str(ASSETS_FONTS / "TikTokSans-SemiBold.ttf")
USER_FONTS_DIR = str(_LOCAL_APPDATA / "Microsoft" / "Windows" / "Fonts")
FALLBACK_FONTS = [
    str(ASSETS_FONTS / "Inter-Medium.ttf"),
    str(Path(USER_FONTS_DIR) / "Poppins-Medium.ttf"),
    r"C:\Windows\Fonts\segoeui.ttf",
    r"C:\Windows\Fonts\arial.ttf",
]

CANVAS_W = 1080
CANVAS_H = 1920
FPS = 30000 / 1001  # 29.97 fps matching CapCut 1204/1202
WIN_X = 50
WIN_Y = 585
WIN_W = 980
WIN_H = 1000
WIN_RADIUS = 52


def require_bin(name: str) -> str:
    """Return full binary path or exit."""
    path = shutil.which(name)
    if not path:
        sys.exit(f"Error: required tool '{name}' was not found on PATH.")
    return path


def parse_time(val: str | float | int) -> float:
    """Parse seconds or HH:MM:SS(.ms) into float seconds."""
    if isinstance(val, (int, float)):
        return float(val)
    text = str(val).strip()
    if ":" not in text:
        return float(text)
    parts = [float(p) for p in text.split(":")]
    if len(parts) == 2:
        return parts[0] * 60 + parts[1]
    if len(parts) == 3:
        return parts[0] * 3600 + parts[1] * 60 + parts[2]
    raise ValueError(f"Unsupported timestamp format: {val}")


def escape_ff_path(path: Path) -> str:
    """Escape a path for FFmpeg filter options on Windows."""
    s = str(path.resolve()).replace("\\", "/")
    s = s.replace(":", r"\:")
    s = s.replace("'", r"\'")
    return s


def resolve_font(font_arg: str) -> Path:
    """Return requested font or a verified clean Medium/Regular fallback."""
    candidates = [Path(font_arg)] + [Path(f) for f in FALLBACK_FONTS]
    for c in candidates:
        if c.exists():
            return c
    sys.exit("Error: no usable TTF font found.")


def resolve_handle_font(font_path: Path) -> Path:
    """Return SemiBold companion font for handles/punchlines when available."""
    if font_path.resolve() == Path(DEFAULT_FONT).resolve() and Path(DEFAULT_HANDLE_FONT).exists():
        return Path(DEFAULT_HANDLE_FONT)
    if font_path.stem.endswith("-Medium"):
        semi = font_path.with_name(font_path.stem[:-7] + "-SemiBold" + font_path.suffix)
        if semi.exists():
            return semi
    return font_path


def stage_subtitle_fonts(
    tmp_dir: Path,
    brand_font: Path,
    extra_dir: Path | None,
) -> Path:
    """Copy brand and user Poppins fonts into one staging dir so libass finds all faces."""
    stage = tmp_dir / "fonts"
    stage.mkdir(parents=True, exist_ok=True)
    shutil.copy2(brand_font, stage / brand_font.name)
    if extra_dir and extra_dir.exists():
        for ttf in extra_dir.glob("*.ttf"):
            dest = stage / ttf.name
            if not dest.exists():
                shutil.copy2(ttf, dest)
    return stage


def format_hook_lines(raw_hook: str) -> list[str]:
    """Format hook into at most 2 balanced lines."""
    normalized = raw_hook.replace("\\n", "\n").strip()
    if "\n" in normalized:
        lines = [ln.strip() for ln in normalized.splitlines() if ln.strip()][:2]
        return lines or [""]
    collapsed = " ".join(normalized.split())
    if len(collapsed) > 30 and " " in collapsed:
        mid = len(collapsed) / 2.0
        spaces = [i for i, ch in enumerate(collapsed) if ch == " "]
        split_at = min(spaces, key=lambda idx: abs(idx - mid))
        left = collapsed[:split_at].strip()
        right = collapsed[split_at + 1 :].strip()
        if left and right:
            return [left, right]
    return [collapsed]


def compute_hook_layout(
    lines: list[str], override_size: int, no_profile: bool
) -> tuple[int, int, int]:
    """Return (hook_size, line_pitch, hook_y) sized to avoid clipping and match airy leading."""
    if override_size > 0:
        hook_size = override_size
    else:
        max_len = max((len(ln) for ln in lines), default=1)
        if max_len <= 31:
            hook_size = 58
        elif max_len <= 34:
            hook_size = 54
        elif max_len <= 37:
            hook_size = 50
        else:
            hook_size = max(44, int(round(58 * 31.0 / max_len)))
    line_pitch = int(round(hook_size * 1.46))
    if len(lines) >= 2:
        hook_y = 404 if no_profile else 388
    else:
        hook_y = 442 if no_profile else 432
    return hook_size, line_pitch, hook_y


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


def build_circle_mask_expr(size: int) -> str:
    """Return an FFmpeg geq luma expression for an anti-aliased circle."""
    c = (size - 1) / 2.0
    r = size / 2.0 - 1.5
    dist = f"hypot(X-{c},Y-{c})"
    return f"clip(round((({r}+0.5)-{dist})*255),0,255)"


def fade_alpha_expr(start: float, end: float, fade: float = 0.14) -> str:
    """Return FFmpeg alpha expression keeping text legible whenever the card box is shown."""
    return (
        f"if(lt(t,{start:.3f}),0,"
        f"if(lt(t,{start + fade:.3f}),0.45+0.55*(t-{start:.3f})/{fade:.3f},"
        f"if(lt(t,{end - fade:.3f}),1,"
        f"if(lt(t,{end:.3f}),0.45+0.55*({end:.3f}-t)/{fade:.3f},0))))"
    )


def has_audio_stream(ffprobe_bin: str, media_path: Path) -> bool:
    """Check if a media file contains an audio stream."""
    cmd = [
        ffprobe_bin,
        "-v",
        "error",
        "-select_streams",
        "a",
        "-show_entries",
        "stream=index",
        "-of",
        "json",
        str(media_path),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, check=True)
    data = json.loads(res.stdout)
    return len(data.get("streams", [])) > 0


def load_json_arg(path_str: str | None, expected_type: type = list):
    """Load a JSON file if provided and validate its root type."""
    if not path_str:
        return [] if expected_type is list else {}
    p = Path(path_str).expanduser().resolve()
    if not p.exists():
        sys.exit(f"Error: JSON file not found: {p}")
    data = json.loads(p.read_text(encoding="utf-8-sig"))
    if not isinstance(data, expected_type):
        sys.exit(f"Error: expected a JSON {expected_type.__name__} in {p}")
    return data


def map_clip_time_to_source(clip_t: float, cuts: list[dict]) -> float:
    """Map remapped clip timestamp onto original source media timestamp."""
    acc = 0.0
    for c in cuts:
        dur = max(0.0, c["end"] - c["start"])
        if clip_t <= acc + dur:
            return c["start"] + (clip_t - acc)
        acc += dur
    return cuts[-1]["end"]


def in_any_window(t: float, windows: list[dict] | None) -> bool:
    """Check whether clip time t falls inside any tracking window."""
    if not windows:
        return True
    return any(float(w["start"]) <= t <= float(w["end"]) for w in windows)


def compute_face_track(
    video_path: Path,
    cuts: list[dict],
    total_dur: float,
    track_windows: list[dict] | None,
    sample_step: float = 0.25,
    kf_step: float = 1.0,
) -> list[tuple[float, float, float]]:
    """Detect and smooth speaker face centers selectively inside track_windows."""
    try:
        import cv2
    except ImportError:
        sys.exit("Error: --track-face requires opencv-python-headless (`pip install opencv-python-headless`).")

    casc_dir = Path(cv2.data.haarcascades)
    frontal = cv2.CascadeClassifier(str(casc_dir / "haarcascade_frontalface_alt2.xml"))
    profile = cv2.CascadeClassifier(str(casc_dir / "haarcascade_profileface.xml"))
    if frontal.empty() or profile.empty():
        sys.exit("Error: OpenCV Haar cascades could not be loaded.")

    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        sys.exit(f"Error: OpenCV failed to open {video_path}")

    default_cx, default_cy = 0.50, 0.45
    sm_cx, sm_cy = default_cx, default_cy
    raw_samples: list[tuple[float, float, float]] = []

    t = 0.0
    while t <= total_dur + 1e-6:
        ct = min(t, total_dur)
        if not in_any_window(ct, track_windows):
            sm_cx = sm_cx * 0.7 + default_cx * 0.3
            sm_cy = sm_cy * 0.7 + default_cy * 0.3
            raw_samples.append((ct, sm_cx, sm_cy))
            t += sample_step
            continue

        src_t = map_clip_time_to_source(ct, cuts)
        cap.set(cv2.CAP_PROP_POS_MSEC, src_t * 1000.0)
        ok, frame = cap.read()
        if ok and frame is not None:
            fh, fw = frame.shape[:2]
            scale_w = 640.0
            scale_r = scale_w / float(fw)
            small = cv2.resize(frame, (int(scale_w), int(round(fh * scale_r))))
            gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
            gray = cv2.equalizeHist(gray)
            sh, sw = gray.shape[:2]
            min_sz = (max(36, int(sw * 0.08)), max(36, int(sw * 0.08)))

            cands: list[tuple[float, float, float]] = []
            for (x, y, w, h) in frontal.detectMultiScale(gray, 1.12, 4, minSize=min_sz):
                cands.append(((x + 0.5 * w) / sw, (y + 0.46 * h) / sh, w * h * 1.2))
            for (x, y, w, h) in profile.detectMultiScale(gray, 1.12, 4, minSize=min_sz):
                cands.append(((x + 0.5 * w) / sw, (y + 0.46 * h) / sh, w * h))
            gray_flip = cv2.flip(gray, 1)
            for (x, y, w, h) in profile.detectMultiScale(gray_flip, 1.12, 4, minSize=min_sz):
                fx = sw - (x + w)
                cands.append(((fx + 0.5 * w) / sw, (y + 0.46 * h) / sh, w * h))

            if cands:
                # Prefer candidates close to previous target and away from left-corner logos
                best = max(
                    cands,
                    key=lambda c: c[2] / (1.0 + 4.0 * ((c[0] - sm_cx) ** 2 + (c[1] - sm_cy) ** 2)),
                )
                det_cx = max(0.28, min(0.68, best[0] - 0.02))
                det_cy = max(0.32, min(0.58, best[1]))
                sm_cx = sm_cx * 0.78 + det_cx * 0.22
                sm_cy = sm_cy * 0.78 + det_cy * 0.22

        raw_samples.append((ct, sm_cx, sm_cy))
        t += sample_step

    cap.release()

    # Downsample to ~kf_step keyframes for clean piecewise-linear FFmpeg expressions
    keyframes: list[tuple[float, float, float]] = [raw_samples[0]]
    for s in raw_samples[1:-1]:
        if s[0] - keyframes[-1][0] >= kf_step - 1e-4:
            keyframes.append(s)
    if raw_samples[-1][0] > keyframes[-1][0] + 1e-3:
        keyframes.append(raw_samples[-1])
    return keyframes


def build_pwl_expr(points: list[tuple[float, float]]) -> str:
    """Build a compact FFmpeg piecewise-linear expression over (time, value) pairs."""
    if not points:
        return "0.5000"
    if len(points) == 1:
        return f"{points[0][1]:.4f}"
    expr = f"{points[-1][1]:.4f}"
    for i in range(len(points) - 2, -1, -1):
        t0, v0 = points[i]
        t1, v1 = points[i + 1]
        dt = max(1e-3, t1 - t0)
        seg = f"({v0:.4f}+({v1 - v0:.4f})*(t-{t0:.3f})/{dt:.3f})"
        expr = f"if(lt(t\\,{t1:.3f})\\,{seg}\\,{expr})"
    return expr


def build_step_expr(shots: list[tuple[float, float, float]]) -> str:
    """Build a compact FFmpeg piecewise-constant step expression over (t_start, t_end, val) shots."""
    if not shots:
        return "0.5000"
    if len(shots) == 1:
        return f"{shots[0][2]:.4f}"
    expr = f"{shots[-1][2]:.4f}"
    for i in range(len(shots) - 2, -1, -1):
        _, t1, v = shots[i]
        expr = f"if(lt(t\\,{t1:.3f})\\,{v:.4f}\\,{expr})"
    return expr


def compute_multicam_shots(
    video_path: Path,
    cuts: list[dict],
    total_dur: float,
    preferred_cx: float = 0.50,
    preferred_cy: float = 0.46,
    sample_step: float = 0.15,
) -> tuple[list[tuple[float, float, float]], list[tuple[float, float, float]]]:
    """Detect camera cuts and lock each shot cleanly onto the visible speaker's face/person.

    Returns (cx_shots, cy_shots) as lists of (t_start, t_end, norm_coord) suitable for
    build_step_expr, guaranteeing zero empty-wall frames on multi-cam podcasts.
    """
    try:
        import cv2
        import numpy as np
    except ImportError:
        sys.exit("Error: --camera-mode multi_cam requires opencv-python-headless.")

    casc_dir = Path(cv2.data.haarcascades)
    frontal = cv2.CascadeClassifier(str(casc_dir / "haarcascade_frontalface_alt2.xml"))
    profile = cv2.CascadeClassifier(str(casc_dir / "haarcascade_profileface.xml"))
    if frontal.empty() or profile.empty():
        sys.exit("Error: OpenCV Haar cascades could not be loaded.")

    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        sys.exit(f"Error: OpenCV failed to open {video_path}")

    # Collect cut boundary times in clip timeline
    cut_bounds: list[float] = [0.0]
    acc = 0.0
    for seg in cuts:
        acc += max(0.0, float(seg["end"]) - float(seg["start"]))
        if acc < total_dur - 0.05:
            cut_bounds.append(acc)

    # Pass 1: Detect visual camera cuts at 0.15s resolution
    shot_starts: list[float] = [0.0]
    prev_thumb = None
    prev_seg_idx = 0
    t = 0.0
    while t <= total_dur + 1e-6:
        ct = min(t, total_dur)
        # Identify which cut segment we're in
        seg_idx = 0
        rem = ct
        for idx_s, seg in enumerate(cuts):
            d_s = max(0.0, float(seg["end"]) - float(seg["start"]))
            if rem <= d_s + 1e-6 or idx_s == len(cuts) - 1:
                seg_idx = idx_s
                break
            rem -= d_s

        src_t = map_clip_time_to_source(ct, cuts)
        cap.set(cv2.CAP_PROP_POS_MSEC, src_t * 1000.0)
        ok, frame = cap.read()
        if ok and frame is not None:
            thumb = cv2.resize(cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY), (160, 90))
            is_cut = False
            if seg_idx != prev_seg_idx:
                is_cut = True
            elif prev_thumb is not None:
                diff = float(np.mean(np.abs(thumb.astype(np.float32) - prev_thumb.astype(np.float32))))
                if diff > 16.0:
                    is_cut = True
            if is_cut and (ct - shot_starts[-1]) >= 0.35:
                shot_starts.append(ct)
            prev_thumb = thumb
            prev_seg_idx = seg_idx
        t += sample_step

    raw_shots: list[tuple[float, float]] = []
    for i, s0 in enumerate(shot_starts):
        s1 = shot_starts[i + 1] if i + 1 < len(shot_starts) else total_dur
        if s1 - s0 >= 0.15:
            raw_shots.append((s0, s1))
    if not raw_shots:
        raw_shots = [(0.0, total_dur)]

    # Pass 2: For each shot, classify Wide 2-Shot vs Close-Up & lock onto the ACTIVE SPEAKER
    cx_shots: list[tuple[float, float, float]] = []
    cy_shots: list[tuple[float, float, float]] = []
    empty_warnings = 0

    for s0, s1 in raw_shots:
        dur = s1 - s0
        n_samp = min(6, max(3, int(dur / 0.6) + 1))
        sample_ts = [s0 + dur * (k + 0.5) / n_samp for k in range(n_samp)]
        face_xs: list[float] = []
        face_ys: list[float] = []
        face_ws: list[float] = []
        fg_xs: list[float] = []
        shot_grays: list = []

        for st in sample_ts:
            src_t = map_clip_time_to_source(st, cuts)
            cap.set(cv2.CAP_PROP_POS_MSEC, src_t * 1000.0)
            ok, frame = cap.read()
            if not ok or frame is None:
                continue
            fh, fw = frame.shape[:2]
            scale_w = 640.0
            scale_r = scale_w / float(fw)
            small = cv2.resize(frame, (int(scale_w), int(round(fh * scale_r))))
            gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
            shot_grays.append(gray)
            eq = cv2.equalizeHist(gray)
            sh, sw = eq.shape[:2]
            min_sz = (max(26, int(sw * 0.045)), max(26, int(sw * 0.045)))

            cands: list[tuple[float, float, float, float]] = []
            for (x, y, w, h) in frontal.detectMultiScale(eq, 1.10, 4, minSize=min_sz):
                if y + 0.5 * h < sh * 0.72:
                    cands.append(((x + 0.5 * w) / sw, (y + 0.46 * h) / sh, float(w * h) * 1.25, w / float(sw)))
            for (x, y, w, h) in profile.detectMultiScale(eq, 1.10, 4, minSize=min_sz):
                if y + 0.5 * h < sh * 0.72:
                    cands.append(((x + 0.5 * w) / sw, (y + 0.46 * h) / sh, float(w * h), w / float(sw)))
            eq_flip = cv2.flip(eq, 1)
            for (x, y, w, h) in profile.detectMultiScale(eq_flip, 1.10, 4, minSize=min_sz):
                fx = sw - (x + w)
                if y + 0.5 * h < sh * 0.72:
                    cands.append(((fx + 0.5 * w) / sw, (y + 0.46 * h) / sh, float(w * h), w / float(sw)))

            if cands:
                for c in cands:
                    face_ws.append(c[3])
                best = max(cands, key=lambda c: c[2])
                face_xs.append(best[0])
                face_ys.append(best[1])
            else:
                hsv = cv2.cvtColor(small[: int(sh * 0.65), :], cv2.COLOR_BGR2HSV)
                skin = cv2.inRange(hsv, (0, 25, 45), (28, 220, 255))
                if int(np.count_nonzero(skin)) > 120:
                    ys_s, xs_s = np.where(skin > 0)
                    fg_xs.append(float(np.median(xs_s)) / sw)

        # Determine if this shot is a Wide 2-Shot via dual-sided edge density OR small/spread faces
        med_fw = float(np.median(face_ws)) if face_ws else 0.0
        spread_x = (max(face_xs) - min(face_xs)) if len(face_xs) >= 2 else 0.0
        dual_sided_edges = False
        if shot_grays:
            mid_g = shot_grays[len(shot_grays) // 2]
            sh_e, sw_e = mid_g.shape[:2]
            ed = cv2.Canny(mid_g[: int(sh_e * 0.70), :], 40, 120)
            e_left = float(np.mean(ed[:, int(sw_e * 0.05) : int(sw_e * 0.35)]))
            e_right = float(np.mean(ed[:, int(sw_e * 0.65) : int(sw_e * 0.95)]))
            if e_left > 4.0 and e_right > 4.0 and (min(e_left, e_right) / max(e_left, e_right)) > 0.35:
                dual_sided_edges = True
        is_wide_2shot = dual_sided_edges or (spread_x > 0.30) or (med_fw > 0.0 and med_fw < 0.095)

        if is_wide_2shot and len(shot_grays) >= 2:
            # Active Speaker Detection via frame-to-frame lip/head/hand motion energy (Left vs Right)
            sh_g, sw_g = shot_grays[0].shape[:2]
            y0, y1 = int(sh_g * 0.08), int(sh_g * 0.76)
            lx0, lx1 = int(sw_g * 0.05), int(sw_g * 0.44)
            rx0, rx1 = int(sw_g * 0.56), int(sw_g * 0.95)
            left_motion = 0.0
            right_motion = 0.0
            for k in range(1, len(shot_grays)):
                diff_g = np.abs(shot_grays[k].astype(np.float32) - shot_grays[k - 1].astype(np.float32))
                diff_g = np.where(diff_g > 8.0, diff_g, 0.0)
                left_motion += float(np.mean(diff_g[y0:y1, lx0:lx1]))
                right_motion += float(np.mean(diff_g[y0:y1, rx0:rx1]))

            # Require clear active-speaker dominance to override preferred speaker side
            if preferred_cx <= 0.50:
                active_side = "right" if right_motion > left_motion * 2.0 else "left"
            else:
                active_side = "left" if left_motion > right_motion * 2.0 else "right"

            cx = 0.24 if active_side == "left" else 0.76
            cy = preferred_cy
        elif face_xs:
            cx = float(np.median(face_xs))
            cy = float(np.median(face_ys))
            cx = max(0.22, min(0.78, cx))
            cy = max(0.36, min(0.56, cy))
        elif fg_xs:
            cx = max(0.22, min(0.78, float(np.median(fg_xs))))
            cy = preferred_cy
        else:
            empty_warnings += 1
            cx = preferred_cx
            cy = preferred_cy
            print(f"[multi_cam WARNING] Shot {s0:.2f}s-{s1:.2f}s: 0 faces detected; fallback cx={cx:.2f}")

        # Merge adjacent shots with nearly identical crop_x to keep FFmpeg filter compact
        if cx_shots and abs(cx_shots[-1][2] - cx) < 0.05:
            prev_s0, _, prev_cx = cx_shots[-1]
            cx_shots[-1] = (prev_s0, s1, (prev_cx + cx) * 0.5)
            prev_y0, _, prev_cy = cy_shots[-1]
            cy_shots[-1] = (prev_y0, s1, (prev_cy + cy) * 0.5)
        else:
            cx_shots.append((s0, s1, cx))
            cy_shots.append((s0, s1, cy))

    cap.release()
    print(
        f"[multi_cam] Locked {len(cx_shots)} camera shot(s) across {total_dur:.2f}s "
        f"(empty_warnings={empty_warnings}): "
        + ", ".join(f"{a:.1f}-{b:.1f}s@x={c:.2f}" for a, b, c in cx_shots)
    )
    return cx_shots, cy_shots


def build_zoom_and_shake_exprs(
    beats: dict,
    fallback_zoom: float,
    total_dur: float,
) -> tuple[str, str, str]:
    """Build FFmpeg expressions for zoom ramps, cosine zoom pulses, punch-ins, and shake."""
    ramps = beats.get("ramps", [])
    pulses = beats.get("zoom_pulses", [])
    impacts = beats.get("impacts", [])
    base_zoom = max(1.03, float(beats.get("base_zoom", fallback_zoom)))

    if not ramps:
        ramp_expr = f"({base_zoom:.4f})"
    else:
        ramp_parts = []
        active_parts = []
        for r in ramps:
            st = float(r["start"])
            en = float(r["end"])
            if en <= st:
                continue
            zf = float(r.get("from", base_zoom))
            zt = float(r.get("to", base_zoom))
            cond = f"gte(t\\,{st:.3f})*lt(t\\,{en:.3f})"
            active_parts.append(cond)
            ramp_parts.append(
                f"{cond}*({zf:.4f}+({zt - zf:.4f})*(t-{st:.3f})/{en - st:.3f})"
            )
        if ramp_parts:
            ramp_expr = f"if(({'+'.join(active_parts)})\\,({'+'.join(ramp_parts)})\\,{base_zoom:.4f})"
        else:
            ramp_expr = f"({base_zoom:.4f})"

    pulse_parts = []
    for p in pulses:
        in_start = float(p["in_start"])
        in_dur = max(0.05, float(p.get("in_dur", 0.30)))
        hold_dur = max(0.0, float(p.get("hold_dur", 1.20)))
        out_dur = max(0.0, float(p.get("out_dur", 0.32)))
        target_z = float(p.get("target_zoom", base_zoom + 0.22))
        dz = target_z - base_zoom
        in_end = in_start + in_dur
        out_start = in_end + hold_dur
        out_end = out_start + out_dur
        pulse_parts.append(
            f"gte(t\\,{in_start:.3f})*lt(t\\,{in_end:.3f})*({dz:.4f})*0.5*(1-cos(PI*(t-{in_start:.3f})/{in_dur:.3f}))"
        )
        if hold_dur > 0:
            hold_end = out_start if out_dur > 0 else max(out_start, total_dur + 1.0)
            pulse_parts.append(
                f"gte(t\\,{in_end:.3f})*lt(t\\,{hold_end:.3f})*({dz:.4f})"
            )
        if out_dur > 0:
            pulse_parts.append(
                f"gte(t\\,{out_start:.3f})*lt(t\\,{out_end:.3f})*({dz:.4f})*0.5*(1+cos(PI*(t-{out_start:.3f})/{out_dur:.3f}))"
            )

    boost_parts = []
    sx_parts = []
    sy_parts = []
    for imp in impacts:
        t0 = float(imp["time"])
        bdur = max(0.08, float(imp.get("duration", 0.35)))
        boost = float(imp.get("zoom_boost", 0.16))
        amp = float(imp.get("shake_px", 10.0))
        sdur = max(0.08, float(imp.get("shake_dur", 0.28)))
        boost_parts.append(
            f"between(t\\,{t0:.3f}\\,{t0 + bdur:.3f})*{boost:.4f}*exp(-5.0*(t-{t0:.3f})/{bdur:.3f})"
        )
        if amp > 0:
            sx_parts.append(
                f"between(t\\,{t0:.3f}\\,{t0 + sdur:.3f})*{amp:.2f}*exp(-9.0*(t-{t0:.3f})/{sdur:.3f})*sin(55.0*(t-{t0:.3f}))"
            )
            sy_parts.append(
                f"between(t\\,{t0:.3f}\\,{t0 + sdur:.3f})*{amp * 0.75:.2f}*exp(-9.0*(t-{t0:.3f})/{sdur:.3f})*cos(43.0*(t-{t0:.3f}))"
            )

    pulse_expr = f"+({'+'.join(pulse_parts)})" if pulse_parts else ""
    boost_expr = f"+({'+'.join(boost_parts)})" if boost_parts else ""
    zoom_expr = f"max(1.0300\\,{ramp_expr}{pulse_expr}{boost_expr})"
    sx_expr = "+".join(sx_parts) if sx_parts else "0"
    sy_expr = "+".join(sy_parts) if sy_parts else "0"
    return zoom_expr, sx_expr, sy_expr


def add_graphic_filters(
    filters: list[str],
    in_label: str,
    graphics: list[dict],
    font_esc: str,
    tmp_dir: Path,
) -> str:
    """Append minimal modern graphic card filters and return final video label."""
    cur = in_label
    for idx, g in enumerate(graphics):
        gtype = g.get("type", "stat_card")
        start = float(g.get("start", 1.0))
        end = float(g.get("end", start + 3.5))
        if end <= start:
            continue
        pos = g.get("position", "bottom_left")
        card_w = int(g.get("width", 660 if gtype != "lower_third" else 560))
        card_h = int(g.get("height", 170 if gtype == "stat_card" else 120))
        x = 90 if "left" in pos else (CANVAS_W - card_w) // 2
        y = 1360 if "bottom" in pos else 630
        if gtype == "lower_third":
            y = 1420
        enable_expr = f"between(t\\,{start:.3f}\\,{end:.3f})"
        alpha_expr = fade_alpha_expr(start, end, 0.22)

        bg_lbl = f"gbg_{idx}"
        bdr_lbl = f"gbdr_{idx}"
        filters.append(
            f"[{cur}]drawbox=x={x}:y={y}:w={card_w}:h={card_h}:"
            f"color=0x0E0E12@0.86:t=fill:enable='{enable_expr}'[{bg_lbl}]"
        )
        filters.append(
            f"[{bg_lbl}]drawbox=x={x}:y={y}:w={card_w}:h={card_h}:"
            f"color=0xFFFFFF@0.22:t=2:enable='{enable_expr}'[{bdr_lbl}]"
        )
        cur = bdr_lbl

        if gtype in ("callout", "stat_card"):
            bar_lbl = f"gbar_{idx}"
            accent = g.get("accent", "0xF59E0B")
            filters.append(
                f"[{cur}]drawbox=x={x}:y={y}:w=6:h={card_h}:"
                f"color={accent}@0.95:t=fill:enable='{enable_expr}'[{bar_lbl}]"
            )
            cur = bar_lbl

        if gtype == "stat_card":
            rows = [
                (str(g.get("eyebrow", "KEY INSIGHT")).upper(), 22, "0x9CA3AF", y + 22),
                (str(g.get("value", "")), 52, "0xFFFFFF", y + 54),
                (str(g.get("subtext", "")), 24, "0xD1D5DB", y + 120),
            ]
        elif gtype == "lower_third":
            rows = [
                (str(g.get("name", "")), 36, "0xFFFFFF", y + 22),
                (str(g.get("role", "")), 24, "0x9CA3AF", y + 70),
            ]
        else:
            rows = [
                (str(g.get("title", "")), 32, "0xFFFFFF", y + 22),
                (str(g.get("body", "")), 24, "0xD1D5DB", y + 70),
            ]

        for r_idx, (txt, fsize, color, ry) in enumerate(rows):
            if not txt.strip():
                continue
            txt_file = tmp_dir / f"g_{idx}_{r_idx}.txt"
            txt_file.write_text(txt, encoding="utf-8", newline="\n")
            next_lbl = f"gtxt_{idx}_{r_idx}"
            filters.append(
                f"[{cur}]drawtext=fontfile='{font_esc}':textfile='{escape_ff_path(txt_file)}':"
                f"expansion=none:fontsize={fsize}:fontcolor={color}:x={x + 26}:y={ry}:"
                f"alpha='{alpha_expr}':enable='{enable_expr}'[{next_lbl}]"
            )
            cur = next_lbl
    return cur


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Render a vertical CapCut-1204 style dark-cinema podcast clip via FFmpeg."
    )
    parser.add_argument(
        "--brand",
        default=None,
        help="Brand profile ID from local_brand.json (e.g., legacy or a custom red_editorial brand).",
    )
    parser.add_argument(
        "--template",
        choices=["dark_cinema", "red_editorial"],
        default=None,
        help="Visual frame template override. Defaults to the selected brand's template.",
    )
    parser.add_argument("--input", required=True, help="Source podcast video path.")
    parser.add_argument("--start", default=None, help="Clip start time (sec or HH:MM:SS).")
    parser.add_argument("--end", default=None, help="Clip end time (sec or HH:MM:SS).")
    parser.add_argument(
        "--cuts-json",
        default=None,
        help="Optional JSON list of {start, end} segments to jump-cut together.",
    )
    parser.add_argument("--hook", required=True, help="2-line header hook text.")
    parser.add_argument(
        "--hook-style",
        choices=["clean", "punch"],
        default=None,
        help="On-screen hook style: 'clean' (Medium white) or 'punch' (soft setup + SemiBold white line 2).",
    )
    parser.add_argument(
        "--hook-size",
        type=int,
        default=0,
        help="Optional hook font size override in px (0 = auto-fit from 58px down to 44px).",
    )
    parser.add_argument("--output", required=True, help="Output MP4 file path.")
    parser.add_argument("--handle", default=None, help="Header handle text.")
    parser.add_argument(
        "--no-profile",
        action="store_true",
        help="Omit avatar, handle, and verified badge (keep only 2-line hook above video).",
    )
    parser.add_argument("--avatar", default=None, help="Avatar image path.")
    parser.add_argument("--badge", default=None, help="Verified badge path.")
    parser.add_argument("--font", default=DEFAULT_FONT, help="TTF font path.")
    parser.add_argument("--broll-json", default=None, help="Optional B-roll cutaways JSON.")
    parser.add_argument("--graphics-json", default=None, help="Optional graphics JSON.")
    parser.add_argument("--beats-json", default=None, help="Optional hard-edit zoom/shake beats JSON.")
    parser.add_argument("--sfx-json", default=None, help="Optional synced SFX JSON list.")
    parser.add_argument(
        "--camera-mode",
        choices=["locked", "slow_push", "punch_cuts", "multi_cam", "track_face"],
        default="slow_push",
        help="Camera motion style. Use 'multi_cam' on multi-angle podcasts so every shot snaps cleanly onto the visible person with zero empty frames; 'punch_cuts' or 'slow_push' on single-cam studio podcasts; 'track_face' only for walking speakers.",
    )
    parser.add_argument(
        "--crop-x",
        type=float,
        default=0.50,
        help="Normalized horizontal focal point (0.0-1.0) for tripod/punch-cut framing (e.g., 0.60 for right-seated speaker).",
    )
    parser.add_argument(
        "--crop-y",
        type=float,
        default=0.48,
        help="Normalized vertical focal point (0.0-1.0).",
    )
    parser.add_argument(
        "--safe-left",
        type=float,
        default=0.0,
        help="Minimum normalized left crop boundary (0.0-0.45) to exclude source corner logos.",
    )
    parser.add_argument(
        "--safe-right",
        type=float,
        default=1.0,
        help="Maximum normalized right crop boundary (0.55-1.0) to exclude source corner logos.",
    )
    parser.add_argument(
        "--track-face",
        action="store_true",
        help="Alias for --camera-mode track_face (use only for moving/multi-cam speakers).",
    )
    parser.add_argument(
        "--music",
        default=None,
        help="Background music file. Defaults to assets/music/default_bed.mp3 unless --no-music is set.",
    )
    parser.add_argument(
        "--no-music",
        action="store_true",
        help="Disable default background music bed.",
    )
    parser.add_argument(
        "--music-lufs",
        type=float,
        default=-24.0,
        help="Target loudness of music bed in LUFS. Default: -24.0.",
    )
    parser.add_argument(
        "--music-db",
        type=float,
        default=0.0,
        help="Extra music gain trim in dB on top of --music-lufs. Default: 0.0.",
    )
    parser.add_argument("--subtitles", default=None, help="Optional .srt or .ass captions.")
    parser.add_argument(
        "--caption-blend",
        choices=["normal", "invert"],
        default="normal",
        help="Caption compositing mode. 'invert' uses RGB difference over black canvas.",
    )
    parser.add_argument(
        "--sub-fonts-dir",
        default=None,
        help="Optional directory with subtitle TTFs (auto-includes Windows User Fonts for invert).",
    )
    parser.add_argument(
        "--floating-subtitles",
        default=None,
        help="Optional .ass file for floating kinetic emphasis words (normal alpha blend).",
    )
    parser.add_argument(
        "--watermark",
        default=None,
        help="Optional campaign watermark image path (kept visible full duration).",
    )
    parser.add_argument(
        "--watermark-pos",
        choices=["top_center", "bottom_center", "center_low"],
        default="bottom_center",
        help="Non-corner watermark position inside the video window. Default: bottom_center.",
    )
    parser.add_argument(
        "--watermark-width",
        type=int,
        default=320,
        help="Watermark target width in pixels (aspect preserved). Default: 320.",
    )
    parser.add_argument(
        "--watermark-opacity",
        type=float,
        default=0.88,
        help="Watermark opacity from 0.0 to 1.0. Default: 0.88.",
    )
    parser.add_argument("--zoom", type=float, default=1.05, help="Subtle video push-in scale.")
    parser.add_argument("--verify-frames", default=None, help="Directory for QA PNG frames.")
    args = parser.parse_args()

    try:
        brand = resolve_brand(SKILL_ROOT, args.brand)
    except ValueError as exc:
        sys.exit(f"Error: {exc}")

    template = args.template or brand["template"]
    handle = (
        args.handle
        if args.handle is not None
        else (brand["handle"] if args.brand else (os.environ.get("PODCAST_CLIPPER_HANDLE") or brand["handle"]))
    )
    avatar_val = args.avatar if args.avatar is not None else (brand["avatar"] or DEFAULT_AVATAR)
    badge_val = args.badge if args.badge is not None else (brand["badge"] or DEFAULT_BADGE)
    hook_style = args.hook_style if args.hook_style is not None else brand["hook_style"]

    ffmpeg_bin = require_bin("ffmpeg")
    ffprobe_bin = require_bin("ffprobe")

    input_path = Path(args.input).expanduser().resolve()
    if not input_path.exists():
        sys.exit(f"Error: input video not found: {input_path}")
    out_path = Path(args.output).expanduser().resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)

    font_path = resolve_font(args.font)
    handle_font_path = resolve_handle_font(font_path)
    hook_lines = format_hook_lines(args.hook)
    hook_size, line_pitch, hook_y = compute_hook_layout(
        hook_lines, args.hook_size, args.no_profile
    )
    print(
        f"Brand: {brand['id']} (template={template}, handle={handle}) | "
        f"Hook font: {font_path.name} (size={hook_size}px, style={hook_style})"
    )
    avatar_path = Path(avatar_val).expanduser().resolve()
    badge_is_anchor = badge_val.strip().lower() == "crimson_anchor"
    badge_disabled = badge_val.strip().lower() == "none"
    badge_path = Path(badge_val).expanduser().resolve() if not (badge_is_anchor or badge_disabled) else None

    cuts = load_json_arg(args.cuts_json, list)
    if not cuts:
        if args.start is None or args.end is None:
            sys.exit("Error: provide either --start/--end or --cuts-json.")
        cuts = [{"start": parse_time(args.start), "end": parse_time(args.end)}]
    else:
        cuts = [{"start": parse_time(c["start"]), "end": parse_time(c["end"])} for c in cuts]

    total_dur = sum(max(0.0, c["end"] - c["start"]) for c in cuts)
    if total_dur <= 0.1:
        sys.exit("Error: total clip duration must be > 0.1 seconds.")

    # Fast input seek before -i so long 1-hour 1440p/4K files don't decode from 0s
    seek_base = max(0.0, min(c["start"] for c in cuts) - 2.0)
    seek_span = (max(c["end"] for c in cuts) + 2.0) - seek_base
    rel_cuts = [
        {"start": c["start"] - seek_base, "end": c["end"] - seek_base}
        for c in cuts
    ]

    brolls = load_json_arg(args.broll_json, list)
    graphics = load_json_arg(args.graphics_json, list)
    beats = load_json_arg(args.beats_json, dict)
    sfx_list = load_json_arg(args.sfx_json, list)
    src_has_audio = has_audio_stream(ffprobe_bin, input_path)

    camera_mode = "track_face" if args.track_face else args.camera_mode
    face_kfs: list[tuple[float, float, float]] = []
    mc_cx_shots: list[tuple[float, float, float]] = []
    mc_cy_shots: list[tuple[float, float, float]] = []
    if camera_mode == "track_face":
        print("Computing selective face-tracking keyframes...")
        face_kfs = compute_face_track(
            input_path, cuts, total_dur, beats.get("track_windows")
        )
        print(f"Tracked {len(face_kfs)} face keyframes.")
    elif camera_mode == "multi_cam":
        print("Computing shot-aware multi-cam person framing...")
        mc_cx_shots, mc_cy_shots = compute_multicam_shots(
            input_path,
            cuts,
            total_dur,
            preferred_cx=float(args.crop_x),
            preferred_cy=float(args.crop_y),
        )

    with tempfile.TemporaryDirectory(prefix="podcast_clip_") as tmp:
        tmp_dir = Path(tmp)
        hook_line_files: list[Path] = []
        for i, line_txt in enumerate(hook_lines):
            lf = tmp_dir / f"hook_line_{i}.txt"
            lf.write_text(line_txt, encoding="utf-8", newline="\n")
            hook_line_files.append(lf)
        handle_file = tmp_dir / "handle.txt"
        handle_file.write_text(handle, encoding="utf-8", newline="\n")

        extra_font_dir: Path | None = None
        if args.sub_fonts_dir:
            extra_font_dir = Path(args.sub_fonts_dir).expanduser().resolve()
        elif Path(USER_FONTS_DIR).exists():
            extra_font_dir = Path(USER_FONTS_DIR)
        sub_fonts_stage = stage_subtitle_fonts(tmp_dir, font_path, extra_font_dir)

        cmd = [
            ffmpeg_bin,
            "-y",
            "-ss",
            f"{seek_base:.3f}",
            "-t",
            f"{seek_span:.3f}",
            "-i",
            str(input_path),
        ]
        input_idx = 1

        avatar_idx = None
        if not args.no_profile and avatar_path.exists():
            cmd.extend(["-i", str(avatar_path)])
            avatar_idx = input_idx
            input_idx += 1

        badge_idx = None
        if not args.no_profile and badge_path is not None and badge_path.exists():
            cmd.extend(["-i", str(badge_path)])
            badge_idx = input_idx
            input_idx += 1

        broll_inputs: list[tuple[int, dict]] = []
        for br in brolls:
            br_path = Path(br["path"]).expanduser().resolve()
            if not br_path.exists():
                sys.exit(f"Error: B-roll file not found: {br_path}")
            br_dur = max(0.2, float(br["end"]) - float(br["start"]))
            is_img = br_path.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp"}
            if is_img:
                cmd.extend(["-loop", "1", "-t", f"{br_dur:.3f}", "-i", str(br_path)])
            else:
                cmd.extend(["-i", str(br_path)])
            broll_inputs.append((input_idx, br))
            input_idx += 1

        music_idx = None
        default_music = (
            Path(__file__).resolve().parent.parent / "assets" / "music" / "default_bed.mp3"
        )
        m_path: Path | None = None
        if not args.no_music:
            if args.music:
                m_path = Path(args.music).expanduser().resolve()
                if not m_path.exists():
                    sys.exit(f"Error: music file not found: {m_path}")
            elif default_music.exists():
                m_path = default_music
        if m_path is not None:
            print(f"Music: {m_path} (target {args.music_lufs:.1f} LUFS, trim {args.music_db:+.1f} dB)")
            cmd.extend(["-stream_loop", "-1", "-i", str(m_path)])
            music_idx = input_idx
            input_idx += 1
        else:
            print("Music: no music")

        sfx_inputs: list[tuple[int | None, dict]] = []
        for sx in sfx_list:
            stype = sx.get("type", "file")
            if stype == "file":
                s_path = Path(sx["path"]).expanduser().resolve()
                if not s_path.exists():
                    sys.exit(f"Error: SFX file not found: {s_path}")
                cmd.extend(["-i", str(s_path)])
                sfx_inputs.append((input_idx, sx))
                input_idx += 1
            else:
                sfx_inputs.append((None, sx))

        wm_idx = None
        if args.watermark:
            wm_path = Path(args.watermark).expanduser().resolve()
            if not wm_path.exists():
                sys.exit(f"Error: watermark file not found: {wm_path}")
            cmd.extend(["-i", str(wm_path)])
            wm_idx = input_idx
            input_idx += 1

        filters: list[str] = []

        # 1. Main speaker video + audio cuts with explicit split/asplit and interleaved concat
        n_cuts = len(rel_cuts)
        if n_cuts == 1:
            st, en = rel_cuts[0]["start"], rel_cuts[0]["end"]
            filters.append(
                f"[0:v]trim=start={st:.3f}:end={en:.3f},setpts=PTS-STARTPTS[v_joined]"
            )
            if src_has_audio:
                filters.append(
                    f"[0:a]atrim=start={st:.3f}:end={en:.3f},asetpts=PTS-STARTPTS[a_joined]"
                )
        else:
            v_splits = "".join(f"[vs_{i}]" for i in range(n_cuts))
            filters.append(f"[0:v]split={n_cuts}{v_splits}")
            if src_has_audio:
                a_splits = "".join(f"[as_{i}]" for i in range(n_cuts))
                filters.append(f"[0:a]asplit={n_cuts}{a_splits}")

            concat_inputs = []
            for i, c in enumerate(rel_cuts):
                st, en = c["start"], c["end"]
                filters.append(
                    f"[vs_{i}]trim=start={st:.3f}:end={en:.3f},setpts=PTS-STARTPTS[vcut_{i}]"
                )
                concat_inputs.append(f"[vcut_{i}]")
                if src_has_audio:
                    filters.append(
                        f"[as_{i}]atrim=start={st:.3f}:end={en:.3f},asetpts=PTS-STARTPTS[acut_{i}]"
                    )
                    concat_inputs.append(f"[acut_{i}]")

            if src_has_audio:
                filters.append(
                    f"{''.join(concat_inputs)}concat=n={n_cuts}:v=1:a=1[v_joined][a_joined]"
                )
            else:
                filters.append(
                    f"{''.join(concat_inputs)}concat=n={n_cuts}:v=1:a=0[v_joined]"
                )

        # Scale/crop speaker into rounded window honoring camera_mode, crop_x/y & safe logo margins
        safe_l = max(0.0, min(0.45, float(args.safe_left)))
        safe_r = max(safe_l + 0.35, min(1.0, float(args.safe_right)))
        crop_x = max(0.05, min(0.95, float(args.crop_x)))
        crop_y = max(0.05, min(0.95, float(args.crop_y)))

        if camera_mode == "track_face" and face_kfs:
            cx_expr = build_pwl_expr([(k[0], k[1]) for k in face_kfs])
            cy_expr = build_pwl_expr([(k[0], k[2]) for k in face_kfs])
        elif camera_mode == "multi_cam" and mc_cx_shots:
            cx_expr = build_step_expr(mc_cx_shots)
            cy_expr = build_step_expr(mc_cy_shots)
        else:
            cx_expr = f"{crop_x:.4f}"
            cy_expr = f"{crop_y:.4f}"

        if camera_mode == "locked":
            static_z = max(1.03, float(beats.get("base_zoom", args.zoom)))
            zoom_expr, sx_expr, sy_expr = f"({static_z:.4f})", "0", "0"
        elif beats and (beats.get("ramps") or beats.get("zoom_pulses") or beats.get("impacts")):
            zoom_expr, sx_expr, sy_expr = build_zoom_and_shake_exprs(
                beats, args.zoom, total_dur
            )
        else:
            push_span = max(0.0, (args.zoom if args.zoom > 1.03 else 1.08) - 1.03)
            zoom_expr = f"(1.0300+{push_span:.4f}*t/{total_dur:.3f})"
            sx_expr, sy_expr = "0", "0"

        filters.append(
            f"[v_joined]fps={FPS:.4f},"
            f"scale=w='trunc(iw*max({WIN_W}/iw\\,{WIN_H}/ih)*({zoom_expr})/2)*2':"
            f"h='trunc(ih*max({WIN_W}/iw\\,{WIN_H}/ih)*({zoom_expr})/2)*2':eval=frame,"
            f"crop=w={WIN_W}:h={WIN_H}:"
            f"x='clip(({cx_expr})*iw-{WIN_W // 2}+({sx_expr})\\,{safe_l:.4f}*iw\\,max({safe_l:.4f}*iw\\,{safe_r:.4f}*iw-{WIN_W}))':"
            f"y='clip(({cy_expr})*ih-{WIN_H // 2}+({sy_expr})\\,0\\,ih-{WIN_H})',"
            f"setsar=1[v_win_base]"
        )

        # 2. Layer B-roll cutaways inside the exact video window before rounding
        cur_win = "v_win_base"
        for idx, (br_idx, br) in enumerate(broll_inputs):
            br_start = float(br["start"])
            br_end = float(br["end"])
            br_dur = max(0.2, br_end - br_start)
            kb = br.get("ken_burns", True)
            scale_expr = (
                f"scale=w='trunc({WIN_W}*(1+0.07*t/{br_dur:.3f})/2)*2':"
                f"h='trunc({WIN_H}*(1+0.07*t/{br_dur:.3f})/2)*2':eval=frame,"
                if kb
                else ""
            )
            filters.append(
                f"[{br_idx}:v]trim=duration={br_dur:.3f},fps={FPS:.4f},"
                f"scale=w='iw*max({WIN_W}/iw,{WIN_H}/ih)':h='ih*max({WIN_W}/iw,{WIN_H}/ih)',"
                f"crop={WIN_W}:{WIN_H},{scale_expr}"
                f"crop={WIN_W}:{WIN_H},setsar=1,"
                f"setpts=PTS-STARTPTS+{br_start:.3f}/TB[br_{idx}]"
            )
            next_win = f"v_win_br_{idx}"
            filters.append(
                f"[{cur_win}][br_{idx}]overlay=0:0:enable='between(t\\,{br_start:.3f}\\,{br_end:.3f})':eof_action=pass[{next_win}]"
            )
            cur_win = next_win

        # 3. Single-frame rounded-rect alpha mask looped via alphamerge (fast)
        mask_expr = build_rounded_rect_mask_expr(WIN_W, WIN_H, WIN_RADIUS)
        filters.append(
            f"color=c=black:s={WIN_W}x{WIN_H}:r={FPS:.4f}:d=0.04,"
            f"format=gray,geq=lum='{mask_expr}',"
            f"loop=loop=-1:size=1:start=0,trim=duration={total_dur:.3f}[win_mask]"
        )
        filters.append(f"[{cur_win}]format=rgba[win_rgba]")
        filters.append("[win_rgba][win_mask]alphamerge[win_rounded]")

        # 4. Obsidian (#0B0B0D) or pure black canvas + rounded video window
        canvas_col = "0x0B0B0D" if template == "red_editorial" else "black"
        filters.append(
            f"color=c={canvas_col}:s={CANVAS_W}x{CANVAS_H}:r={FPS:.4f}:d={total_dur:.3f}[canvas]"
        )
        filters.append(f"[canvas][win_rounded]overlay={WIN_X}:{WIN_Y}:shortest=1[stage_vid]")
        cur_stage = "stage_vid"

        # 5. Header: circular avatar, channel handle, verified badge / crimson anchor, 2-line hook
        if avatar_idx is not None:
            av_sz = 138
            av_mask = build_circle_mask_expr(av_sz)
            av_x_bias = "0.5" if template == "red_editorial" else "0.58"
            filters.append(
                f"[{avatar_idx}:v]crop=min(iw\\,ih):min(iw\\,ih):(iw-min(iw\\,ih))*{av_x_bias}:0,"
                f"scale={av_sz}:{av_sz},format=rgba[av_rgba]"
            )
            filters.append(
                f"color=c=black:s={av_sz}x{av_sz}:r={FPS:.4f}:d=0.04,"
                f"format=gray,geq=lum='{av_mask}'[av_mask]"
            )
            filters.append(
                f"[av_rgba][av_mask]alphamerge,"
                f"loop=loop=-1:size=1:start=0,fps={FPS:.4f},trim=duration={total_dur:.3f}[av_circ]"
            )
            filters.append(f"[{cur_stage}][av_circ]overlay=88:194:shortest=1[stage_av]")
            cur_stage = "stage_av"

        font_esc = escape_ff_path(font_path)
        handle_font_esc = escape_ff_path(handle_font_path)
        if not args.no_profile:
            filters.append(
                f"[{cur_stage}]drawtext=fontfile='{handle_font_esc}':textfile='{escape_ff_path(handle_file)}':"
                f"expansion=none:fontsize=46:fontcolor=0xF2F2F2:x=246:y=240[stage_handle]"
            )
            cur_stage = "stage_handle"

        if badge_idx is not None:
            bd_sz = 42
            bd_x = 246 + int(round(max(len(handle), 4) * 26.5)) + 14
            filters.append(
                f"[{badge_idx}:v]scale={bd_sz}:{bd_sz},format=rgba,"
                f"geq=r='r(X,Y)':g='g(X,Y)':b='b(X,Y)':"
                f"a='if(gt(hypot(X-{bd_sz/2:.1f},Y-{bd_sz/2:.1f}),{bd_sz*0.36:.1f})*"
                f"gt(r(X,Y),210)*gt(g(X,Y),210)*gt(b(X,Y),210),0,255)',"
                f"loop=loop=-1:size=1:start=0,fps={FPS:.4f},trim=duration={total_dur:.3f}[bd_clean]"
            )
            filters.append(f"[{cur_stage}][bd_clean]overlay={bd_x}:242:shortest=1[stage_bd]")
            cur_stage = "stage_bd"
        elif not args.no_profile and badge_is_anchor:
            anc_x = 246 + int(round(max(len(handle), 4) * 26.5)) + 16
            anc_y = 256
            filters.append(
                f"[{cur_stage}]drawbox=x={anc_x}:y={anc_y}:w=16:h=16:color=0xE51923:t=fill,"
                f"drawbox=x={anc_x + 4}:y={anc_y + 4}:w=8:h=8:color=0x0B0B0D:t=fill[stage_anchor]"
            )
            cur_stage = "stage_anchor"

        for i, line_file in enumerate(hook_line_files):
            line_font = font_esc
            line_color = "white"
            if hook_style == "punch" and len(hook_line_files) >= 2:
                if i == 0:
                    line_color = "0xD4D4D8"
                else:
                    line_font = handle_font_esc
                    line_color = "white"
            line_lbl = f"stage_hook_{i}"
            filters.append(
                f"[{cur_stage}]drawtext=fontfile='{line_font}':textfile='{escape_ff_path(line_file)}':"
                f"expansion=none:fontsize={hook_size}:fontcolor={line_color}:x=88:y={hook_y + i * line_pitch}[{line_lbl}]"
            )
            cur_stage = line_lbl

        if template == "red_editorial":
            bar_top = hook_y + 4
            bar_bot = hook_y + (len(hook_lines) - 1) * line_pitch + hook_size - 2
            bar_h = max(32, bar_bot - bar_top)
            filters.append(
                f"[{cur_stage}]drawbox=x=64:y={bar_top}:w=6:h={bar_h}:color=0xE51923:t=fill[stage_red_frame]"
            )
            cur_stage = "stage_red_frame"

        # 6. Minimal modern graphic cards
        if graphics:
            cur_stage = add_graphic_filters(filters, cur_stage, graphics, font_esc, tmp_dir)

        # 7. Clean captions (normal or true RGB difference invert)
        sub_fonts_esc = escape_ff_path(sub_fonts_stage)
        if args.subtitles:
            sub_path = Path(args.subtitles).expanduser().resolve()
            if not sub_path.exists():
                sys.exit(f"Error: subtitle file not found: {sub_path}")
            sub_esc = escape_ff_path(sub_path)
            if args.caption_blend == "invert":
                if sub_path.suffix.lower() != ".ass":
                    sys.exit("Error: --caption-blend invert requires an .ass subtitle file.")
                filters.append(
                    f"color=c=black:s={CANVAS_W}x{CANVAS_H}:r={FPS:.4f}:d={total_dur:.3f},"
                    f"ass='{sub_esc}':fontsdir='{sub_fonts_esc}',format=gbrp[sub_inv_mask]"
                )
                filters.append(f"[{cur_stage}]format=gbrp[stage_pre_inv]")
                filters.append(
                    "[stage_pre_inv][sub_inv_mask]blend=all_mode=difference,format=rgb24[stage_sub]"
                )
            elif sub_path.suffix.lower() == ".ass":
                filters.append(
                    f"[{cur_stage}]ass='{sub_esc}':fontsdir='{sub_fonts_esc}'[stage_sub]"
                )
            else:
                filters.append(
                    f"[{cur_stage}]subtitles='{sub_esc}':fontsdir='{sub_fonts_esc}':force_style="
                    f"'FontName=TikTok Sans,FontSize=16,PrimaryColour=&H00FFFFFF,"
                    f"OutlineColour=&H00000000,BorderStyle=1,Outline=2,Shadow=0,"
                    f"Alignment=2,MarginV=360'[stage_sub]"
                )
            cur_stage = "stage_sub"

        # 7a. Floating kinetic emphasis words (rendered with normal alpha + drop shadow)
        if args.floating_subtitles:
            fsub_path = Path(args.floating_subtitles).expanduser().resolve()
            if not fsub_path.exists():
                sys.exit(f"Error: floating subtitle file not found: {fsub_path}")
            filters.append(
                f"[{cur_stage}]ass='{escape_ff_path(fsub_path)}':fontsdir='{sub_fonts_esc}'[stage_float]"
            )
            cur_stage = "stage_float"

        # 7b. Campaign watermark (visible full clip, strictly away from corners)
        if wm_idx is not None:
            wm_w = max(80, int(args.watermark_width))
            wm_op = min(1.0, max(0.05, float(args.watermark_opacity)))
            wm_y_map = {
                "top_center": 615,
                "center_low": 1260,
                "bottom_center": 1470,
            }
            wm_y = wm_y_map[args.watermark_pos]
            filters.append(
                f"[{wm_idx}:v]scale={wm_w}:-1,format=rgba,"
                f"colorchannelmixer=aa={wm_op:.2f},"
                f"loop=loop=-1:size=1:start=0,fps={FPS:.4f},trim=duration={total_dur:.3f}[wm_loop]"
            )
            filters.append(
                f"[{cur_stage}][wm_loop]overlay=(W-w)/2:{wm_y}:shortest=1[stage_wm]"
            )
            cur_stage = "stage_wm"

        filters.append(f"[{cur_stage}]format=yuv420p[v_out]")

        # 8. Audio normalization + ducked music bed + synced SFX hits/risers
        if src_has_audio:
            filters.append(
                "[a_joined]aresample=48000,aformat=channel_layouts=stereo,"
                "loudnorm=I=-14:TP=-1:LRA=11,"
                "aresample=48000,aformat=channel_layouts=stereo[a_norm]"
            )
            mix_labels: list[str] = []
            if music_idx is not None or sfx_inputs:
                if music_idx is not None:
                    filters.append("[a_norm]asplit=2[a_main][a_sc]")
                    mix_labels.append("[a_main]")
                    fade_out_st = max(0.0, total_dur - 1.2)
                    filters.append(
                        f"[{music_idx}:a]atrim=duration={total_dur:.3f},asetpts=PTS-STARTPTS,"
                        f"aresample=48000,aformat=channel_layouts=stereo,"
                        f"loudnorm=I={args.music_lufs}:TP=-6:LRA=11,"
                        f"aresample=48000,aformat=channel_layouts=stereo,"
                        f"volume={args.music_db}dB,"
                        f"afade=t=in:st=0:d=0.6,afade=t=out:st={fade_out_st:.3f}:d=1.2[m_bed]"
                    )
                    filters.append(
                        "[m_bed][a_sc]sidechaincompress=threshold=0.06:ratio=2.5:"
                        "attack=40:release=450:makeup=1[m_duck]"
                    )
                    mix_labels.append("[m_duck]")
                else:
                    mix_labels.append("[a_norm]")

                for s_i, (s_idx, sx) in enumerate(sfx_inputs):
                    t0 = max(0.0, float(sx.get("time", 0.0)))
                    delay_ms = int(round(t0 * 1000.0))
                    gain_db = float(sx.get("gain_db", -6.0))
                    stype = sx.get("type", "file")
                    lbl = f"sfx_{s_i}"
                    if stype == "bass_hit":
                        sdur = max(0.25, float(sx.get("duration", 0.65)))
                        expr = "0.85*exp(-6.5*t)*sin(2*PI*(34*t+(55/12)*(1-exp(-12*t))))"
                        filters.append(
                            f"aevalsrc=exprs='{expr}|{expr}':c=stereo:s=48000:d={sdur:.3f},"
                            f"lowpass=f=180,afade=t=in:st=0:d=0.008,"
                            f"afade=t=out:st={max(0.05, sdur - 0.12):.3f}:d=0.12,"
                            f"volume={gain_db:.1f}dB,adelay={delay_ms}|{delay_ms}[{lbl}]"
                        )
                    else:
                        t_st = max(0.0, float(sx.get("trim_start", 0.0)))
                        sdur = sx.get("duration")
                        trim_part = (
                            f"atrim=start={t_st:.3f}:end={t_st + float(sdur):.3f}"
                            if sdur
                            else f"atrim=start={t_st:.3f}"
                        )
                        fade_out = (
                            f",afade=t=out:st={max(0.05, float(sdur) - 0.05):.3f}:d=0.05"
                            if sdur
                            else ""
                        )
                        hp_val = sx.get("highpass")
                        hp_part = f",highpass=f={int(hp_val)}" if hp_val else ""
                        filters.append(
                            f"[{s_idx}:a]{trim_part},asetpts=PTS-STARTPTS,"
                            f"aresample=48000,aformat=channel_layouts=stereo,"
                            f"afade=t=in:st=0:d=0.02{fade_out}{hp_part},"
                            f"volume={gain_db:.1f}dB,adelay={delay_ms}|{delay_ms}[{lbl}]"
                        )
                    mix_labels.append(f"[{lbl}]")

                filters.append(
                    f"{''.join(mix_labels)}amix=inputs={len(mix_labels)}:duration=first:normalize=0,"
                    f"alimiter=limit=0.84,aresample=48000,aformat=channel_layouts=stereo[a_out]"
                )
            else:
                filters.append("[a_norm]anull[a_out]")
        else:
            filters.append(
                f"anullsrc=r=48000:cl=stereo:d={total_dur:.3f}[a_out]"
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
        stamps = [min(0.5, total_dur * 0.2), total_dur * 0.5, max(0.0, total_dur - 0.5)]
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

    print(f"Rendered: {out_path} ({total_dur:.2f}s)")


if __name__ == "__main__":
    main()
