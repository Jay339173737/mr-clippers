#!/usr/bin/env python3
"""Render fast word-synced kinetic typography & tactile analog textures onto a 1080x1920 podcast Short."""

from __future__ import annotations

import argparse
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path


def _find_py314() -> str | None:
    local = os.environ.get("LOCALAPPDATA", "")
    cand = Path(local) / "Programs" / "Python" / "Python314" / "python.exe"
    return str(cand) if cand.exists() else None


try:
    import numpy as np
    from PIL import Image, ImageDraw, ImageFilter, ImageFont
except ImportError:
    py314 = _find_py314()
    if py314 and Path(sys.executable).resolve() != Path(py314).resolve():
        sys.exit(subprocess.call([py314, *sys.argv]))
    sys.exit("Error: Pillow (PIL) and NumPy are required (run via Python 3.14).")

W = 1080
H = 1920
FPS = 30000 / 1001  # 29.97 fps matching CapCut 1204/1202
WIN_X = 50
WIN_Y = 585
WIN_W = 980
WIN_H = 1000
WIN_RADIUS = 52
SAFE_PAD_X = 72
SAFE_PAD_Y = 64
SAFE_MAX_W = WIN_W - 2 * SAFE_PAD_X  # 836px safe inner width inside 980px window

SKILL_ROOT = Path(__file__).resolve().parent.parent
TEX_DIR = SKILL_ROOT / "assets" / "textures"
LOCAL_FONTS = Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft" / "Windows" / "Fonts"

DEFAULT_SANS_MED = str(LOCAL_FONTS / "Poppins-Medium.ttf")
DEFAULT_SANS_SEMI = str(LOCAL_FONTS / "Poppins-SemiBold.ttf")
DEFAULT_SANS_BOLD = str(LOCAL_FONTS / "Poppins-ExtraBold.ttf")
DEFAULT_SCRIPT = str(SKILL_ROOT / "assets" / "fonts" / "Yellowtail-Regular.ttf")
DEFAULT_SERIF_IT = r"C:\Windows\Fonts\GARAIT.TTF"
DEFAULT_WOOSH = r"E:\Creatives\03_Asset_Library\Audio\Sound_Effects\Core_SFX\woosh_CgcHxGh.mp3"

FALLBACK_SANS = [
    str(LOCAL_FONTS / "Poppins-SemiBold.ttf"),
    str(LOCAL_FONTS / "Poppins-Bold.ttf"),
    r"C:\Windows\Fonts\segoeuib.ttf",
    r"C:\Windows\Fonts\arialbd.ttf",
]
FALLBACK_SCRIPT = [
    str(SKILL_ROOT / "assets" / "fonts" / "GreatVibes-Regular.ttf"),
    r"C:\Windows\Fonts\GARAIT.TTF",
]
FALLBACK_SERIF_IT = [
    r"C:\Windows\Fonts\georgiai.ttf",
    r"C:\Windows\Fonts\ariali.ttf",
]

WHITE = (255, 255, 255)
INK_DARK = (20, 21, 24)
INK_CONNECTOR_LIGHT = (46, 48, 54)
CRIMSON = (217, 56, 46)
GOLD = (245, 184, 46)
IVORY = (247, 244, 238)

_FONT_CACHE: dict[tuple[str, int], ImageFont.FreeTypeFont] = {}
_DUMMY_DRAW = ImageDraw.Draw(Image.new("RGBA", (8, 8)))


def get_font(path: str, size: int) -> ImageFont.FreeTypeFont:
    key = (path, int(size))
    f = _FONT_CACHE.get(key)
    if f is None:
        f = ImageFont.truetype(path, int(size))
        _FONT_CACHE[key] = f
    return f


def clamp(v: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return lo if v < lo else (hi if v > hi else v)


def ease_out_cubic(u: float) -> float:
    u = clamp(u)
    return 1.0 - (1.0 - u) ** 3


def resolve_font(primary: str, fallbacks: list[str]) -> str:
    for cand in [primary, *fallbacks]:
        if cand and Path(cand).exists():
            return cand
    sys.exit(f"Error: font file not found (tried {primary}).")


def parse_hex_color(hex_str: str) -> tuple[int, int, int]:
    h = str(hex_str).strip().lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    if len(h) != 6:
        return CRIMSON
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


def escape_ff_path(path: Path) -> str:
    return str(path).replace("\\", "/").replace(":", "\\:")


def build_rounded_rect_mask_expr(w: int, h: int, r: int) -> str:
    """Return FFmpeg geq lum expression for clean rounded rectangle corners."""
    return (
        f"if(gt(abs(X-{w / 2:.1f}),{w / 2 - r:.1f})*"
        f"gt(abs(Y-{h / 2:.1f}),{h / 2 - r:.1f}),"
        f"if(lte(hypot(abs(X-{w / 2:.1f})-{w / 2 - r:.1f},"
        f"abs(Y-{h / 2:.1f})-{h / 2 - r:.1f}),{r:.1f}),255,0),255)"
    )


def watermark_xy_expr(pos: str, wm_w: int, wm_h: int) -> tuple[str, str]:
    if pos == "top_center":
        return f"({W}-{wm_w})/2", "612"
    if pos == "bottom_right":
        return f"{W}-{wm_w}-195", f"{WIN_Y + WIN_H - wm_h - 40}"
    if pos == "upper_center":
        return f"({W}-{wm_w})/2", f"{WIN_Y + 95}"
    return f"{WIN_X + WIN_W - wm_w - 42}", f"{WIN_Y + 42}"


def watermark_win_xy(pos: str, wm_w: int, wm_h: int) -> tuple[int, int]:
    """Return (x, y) inside the 980x1000 window matching watermark_xy_expr."""
    if pos == "top_center":
        return (WIN_W - wm_w) // 2, 27
    if pos == "upper_center":
        return (WIN_W - wm_w) // 2, 95
    if pos == "bottom_right":
        return WIN_W - wm_w - 145, WIN_H - wm_h - 40
    return WIN_W - wm_w - 42, 42


def load_watermark_rgba(path: Path, target_w: int, opacity: float) -> Image.Image:
    """Load watermark PNG as RGBA resized to target_w with scaled alpha."""
    im = Image.open(path).convert("RGBA")
    w_orig, h_orig = im.size
    tw = max(80, min(600, int(target_w)))
    th = max(1, int(round(h_orig * tw / max(1, w_orig))))
    im = im.resize((tw, th), Image.Resampling.LANCZOS)
    op = clamp(opacity, 0.05, 1.0)
    if op < 0.999:
        r, g, b, a = im.split()
        a = a.point(lambda p, o=op: int(round(p * o)))
        im = Image.merge("RGBA", (r, g, b, a))
    return im


# ---------------------------------------------------------------------------
# Analog Texture Pool & Vectorized Compositors
# ---------------------------------------------------------------------------

class TexturePool:
    def __init__(self, tex_dir: Path) -> None:
        req = tex_dir / "paper_editorial_light.jpg"
        if not req.exists():
            gen_script = Path(__file__).resolve().parent / "generate_textures.py"
            if gen_script.exists():
                print("Generating procedural textures into assets/textures/ ...")
                subprocess.check_call([sys.executable, str(gen_script)])

        self.light_paper = np.asarray(Image.open(tex_dir / "paper_editorial_light.jpg").convert("RGB"), dtype=np.float32) / 255.0
        self.dark_paper = np.asarray(Image.open(tex_dir / "paper_charcoal_dark.jpg").convert("RGB"), dtype=np.float32) / 255.0
        self.grain_frames = [
            np.asarray(Image.open(tex_dir / f"film_grain_35mm_{i:02d}.jpg").convert("RGB"), dtype=np.float32) / 255.0
            for i in range(1, 7)
        ]
        self.dust_frames = [
            np.asarray(Image.open(tex_dir / f"film_dust_scratches_{i:02d}.png").convert("RGB"), dtype=np.float32) / 255.0
            for i in range(1, 7)
        ]
        self.grit_frames = [
            np.asarray(Image.open(tex_dir / f"broll_paper_grit_{i:02d}.jpg").convert("RGB"), dtype=np.float32) / 255.0
            for i in range(1, 5)
        ]
        self.relief_frames = [
            np.asarray(Image.open(tex_dir / f"broll_paper_relief_{i:02d}.jpg").convert("RGB"), dtype=np.float32) / 255.0
            for i in range(1, 5)
        ]

        # Vectorized A-roll perimeter vignette alpha mask (WIN_H, WIN_W, 1)
        yy, xx = np.mgrid[0:WIN_H, 0:WIN_W].astype(np.float32)
        dx = (xx - WIN_W * 0.50) / (WIN_W * 0.55)
        dy = (yy - WIN_H * 0.45) / (WIN_H * 0.56)
        r = np.sqrt(dx * dx + dy * dy)
        edge = np.clip((r - 0.64) / 0.58, 0.0, 1.0)
        self.vig_darkness = np.clip((edge ** 1.8) * 0.24, 0.0, 0.36)[:, :, None]

        # Deterministic stepped ±10px jitter offsets for 10fps paper boil
        self.boil_offsets = [(0, 0), (12, 8), (4, 18), (18, 12), (8, 4), (16, 16)]

    def render_paper_frame(self, kind: str, t: float, fps_jitter: float = 10.0) -> Image.Image:
        idx = int(t * max(1.0, fps_jitter)) % len(self.boil_offsets)
        ox, oy = self.boil_offsets[idx]
        src = self.light_paper if kind == "offwhite_paper" else self.dark_paper
        # Stepped crop from 1060x1080 -> 980x1000
        base = src[oy + 30 : oy + 30 + WIN_H, ox + 30 : ox + 30 + WIN_W]
        g_idx = int(t * 12.0) % len(self.grain_frames)
        grain = self.grain_frames[g_idx]
        a = 0.08 if kind == "offwhite_paper" else 0.11
        blended = blend_soft_light(base, grain, a)
        if kind != "offwhite_paper":
            d_idx = int(t * 10.0) % len(self.dust_frames)
            blended = blend_screen(blended, self.dust_frames[d_idx], 0.14)
        return Image.fromarray(np.clip(blended * 255.0, 0, 255).astype(np.uint8), mode="RGB")

    def apply_aroll_analog(self, win_rgb: Image.Image, t: float, use_vig: bool = True) -> Image.Image:
        arr = np.asarray(win_rgb, dtype=np.float32) / 255.0
        if use_vig:
            arr = arr * (1.0 - self.vig_darkness) + (4.0 / 255.0) * self.vig_darkness
        g_idx = int(t * 12.0) % len(self.grain_frames)
        d_idx = int(t * 10.0) % len(self.dust_frames)
        arr = blend_soft_light(arr, self.grain_frames[g_idx], 0.14)
        arr = blend_screen(arr, self.dust_frames[d_idx], 0.10)
        return Image.fromarray(np.clip(arr * 255.0, 0, 255).astype(np.uint8), mode="RGB")

    def apply_broll_analog(self, win_rgb: Image.Image, t: float, bw: dict) -> Image.Image:
        arr = np.asarray(win_rgb, dtype=np.float32) / 255.0
        # Matte editorial color/black-toe lift so textures remain tactile in dark areas
        lift = float(bw.get("black_lift", 14.0)) / 255.0
        arr = np.maximum(arr, lift)
        arr = arr * (1.0 - self.vig_darkness * 1.15) + (8.0 / 255.0) * (self.vig_darkness * 1.15)

        fps_j = float(bw.get("fps_jitter", 10.0))
        tex_name = str(bw.get("texture", "paper_grit")).lower()
        opacity = float(bw.get("opacity", 0.18))
        mode = str(bw.get("blend", "multiply" if tex_name == "paper_grit" else "soft_light")).lower()

        if tex_name in ("paper_relief", "relief"):
            t_idx = int(t * fps_j) % len(self.relief_frames)
            tex = self.relief_frames[t_idx]
            arr = blend_soft_light(arr, tex, opacity)
            # Also kiss highlights with light paper grit so speculars feel matte
            g2_idx = int(t * fps_j) % len(self.grit_frames)
            arr = blend_multiply(arr, self.grit_frames[g2_idx], opacity * 0.55)
        else:
            t_idx = int(t * fps_j) % len(self.grit_frames)
            tex = self.grit_frames[t_idx]
            arr = blend_soft_light(arr, tex, opacity) if mode == "soft_light" else blend_multiply(arr, tex, opacity)

        g_idx = int(t * 12.0) % len(self.grain_frames)
        arr = blend_soft_light(arr, self.grain_frames[g_idx], float(bw.get("grain_opacity", 0.22)))
        if bw.get("dust", True):
            d_idx = int(t * 10.0) % len(self.dust_frames)
            arr = blend_screen(arr, self.dust_frames[d_idx], float(bw.get("dust_opacity", 0.26)))
        return Image.fromarray(np.clip(arr * 255.0, 0, 255).astype(np.uint8), mode="RGB")


def blend_multiply(b: np.ndarray, t: np.ndarray, a: float) -> np.ndarray:
    return b * (1.0 - a + a * t)


def blend_screen(b: np.ndarray, t: np.ndarray, a: float) -> np.ndarray:
    return 1.0 - (1.0 - b) * (1.0 - a * t)


def blend_soft_light(b: np.ndarray, t: np.ndarray, a: float) -> np.ndarray:
    sl = (1.0 - 2.0 * t) * b * b + 2.0 * t * b
    return b * (1.0 - a) + a * sl


# ---------------------------------------------------------------------------
# Sprite Measurement & Pre-Compiled Word/Lockup Engine
# ---------------------------------------------------------------------------

def measure_tracked(text: str, font: ImageFont.FreeTypeFont, tracking: float) -> tuple[int, int, int, int]:
    """Return tight ink bounds (w, h, ox, oy) and baseline metrics at given font."""
    if not text:
        return 1, 1, 0, 0
    min_x, min_y = 10**9, 10**9
    max_x, max_y = -(10**9), -(10**9)
    cx = 0.0
    for idx, ch in enumerate(text):
        bx = _DUMMY_DRAW.textbbox((0, 0), ch, font=font)
        min_x = min(min_x, int(round(cx + bx[0])))
        min_y = min(min_y, bx[1])
        max_x = max(max_x, int(round(cx + bx[2])))
        max_y = max(max_y, bx[3])
        adv = _DUMMY_DRAW.textlength(ch, font=font)
        if idx < len(text) - 1:
            adv += tracking
        cx += adv
    return max(1, max_x - min_x), max(1, max_y - min_y), min_x, min_y


def draw_tracked_onto(
    layer: Image.Image,
    x: float,
    y: float,
    text: str,
    font: ImageFont.FreeTypeFont,
    fill: tuple[int, int, int, int],
    tracking: float,
) -> None:
    d = ImageDraw.Draw(layer, "RGBA")
    cx = x
    for idx, ch in enumerate(text):
        d.text((cx, y), ch, font=font, fill=fill)
        adv = _DUMMY_DRAW.textlength(ch, font=font)
        if idx < len(text) - 1:
            adv += tracking
        cx += adv


def build_base_word_sprite(
    text: str,
    font_path: str,
    size_px: int,
    color_rgb: tuple[int, int, int],
    tracking_px: float,
    is_script: bool = False,
) -> tuple[Image.Image, int, int, int, int]:
    """Render 2x-supersampled crisp steady-state word sprite -> (sprite_1x, pad_1x, ink_w, ink_h, baseline_above_bottom)."""
    S = 2
    eff_size = max(12, int(round(size_px * S)))
    eff_track = 0.0 if is_script else tracking_px * S
    font = get_font(font_path, eff_size)

    if is_script:
        bx = _DUMMY_DRAW.textbbox((0, 0), text, font=font)
        tw, th = max(2, bx[2] - bx[0]), max(2, bx[3] - bx[1])
        ox, oy = bx[0], bx[1]
    else:
        tw, th, ox, oy = measure_tracked(text, font, eff_track)

    ascent, _ = font.getmetrics()
    # Baseline distance from top of tight ink bbox = ascent - oy
    baseline_from_top_1x = max(1, (ascent - oy) // S)

    pad = 64 if is_script else 28
    cw = tw + pad * 2
    ch = th + pad * 2
    canvas = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
    rgba = (*color_rgb, 255)
    if is_script:
        ImageDraw.Draw(canvas, "RGBA").text((pad - ox, pad - oy), text, font=font, fill=rgba)
    else:
        draw_tracked_onto(canvas, pad - ox, pad - oy, text, font, rgba, eff_track)

    sp1x = canvas.resize((max(2, cw // S), max(2, ch // S)), Image.Resampling.LANCZOS)
    return sp1x, pad // S, max(1, tw // S), max(1, th // S), baseline_from_top_1x


@dataclass
class CompiledWord:
    text: str
    at: float
    x: int              # top-left of ink in 980x1000 window
    y: int
    pad: int            # sprite margin around ink
    ink_w: int
    ink_h: int
    sp_base: Image.Image
    bloom: bool = False
    is_script: bool = False


@dataclass
class CompiledLockup:
    start: float
    end: float
    plate: str | None
    fps_jitter: float
    anim_dur: float
    blur_bg_at: float | None
    words: list[CompiledWord]
    bbox: tuple[int, int, int, int]      # union sprite bbox clamped to 980x1000
    shadow_strength: float               # 0.0 on offwhite_paper, 0.48 on dark/video
    cache: dict[tuple[int, ...], tuple[Image.Image, int, int]] = field(default_factory=dict)


def resolve_token_style(
    style_name: str,
    plate: str | None,
    fonts: dict[str, str],
    accent_rgb: tuple[int, int, int],
    w_dict: dict | None = None,
) -> tuple[str, int, tuple[int, int, int], float, bool]:
    st_low = style_name.lower()
    on_light = plate == "offwhite_paper"

    if st_low == "small":
        fp, sz, tr, is_scr = fonts["sans_med"], 40, -0.8, False
        col = INK_CONNECTOR_LIGHT if on_light else IVORY
    elif st_low in ("sans", "medium"):
        fp, sz, tr, is_scr = fonts["sans_semi"], 52, -1.3, False
        col = INK_DARK if on_light else WHITE
    elif st_low in ("bold", "heavy"):
        fp, sz, tr, is_scr = fonts["sans_bold"], 96, -2.2, False
        col = INK_DARK if on_light else WHITE
    elif st_low == "hero":
        fp, sz, tr, is_scr = fonts["sans_bold"], 112, -2.6, False
        col = INK_DARK if on_light else WHITE
    elif st_low in ("red", "gold", "accent"):
        fp, sz, tr, is_scr = fonts["sans_bold"], 108, -2.4, False
        col = CRIMSON
    elif st_low in ("red_script", "gold_script", "script"):
        fp, sz, tr, is_scr = fonts["script"], 106, 0.0, True
        col = CRIMSON
    elif st_low in ("italic", "serif_italic"):
        fp, sz, tr, is_scr = fonts["serif_it"], 82, 0.0, False
        col = INK_DARK if on_light else IVORY
    else:
        fp, sz, tr, is_scr = fonts["sans_semi"], 54, -1.3, False
        col = INK_DARK if on_light else WHITE

    if w_dict:
        if w_dict.get("size") is not None:
            sz = int(w_dict["size"])
        if w_dict.get("color"):
            col = parse_hex_color(str(w_dict["color"]))
        if w_dict.get("tracking") is not None:
            tr = float(w_dict["tracking"])
    return fp, sz, col, tr, is_scr


def _measure_word_width(txt: str, fp: str, sz: int, tr: float, is_scr: bool) -> int:
    font_2x = get_font(fp, max(24, sz * 2))
    if is_scr:
        bx = _DUMMY_DRAW.textbbox((0, 0), txt, font=font_2x)
        return max(2, (bx[2] - bx[0]) // 2)
    tw2, _, _, _ = measure_tracked(txt, font_2x, tr * 2)
    return max(2, tw2 // 2)


def _balanced_wrap_row(
    w_entries: list[tuple[dict, str, str, int, tuple[int, int, int], float, bool, int]],
    max_w: int,
    word_gap: int,
) -> list[list[tuple[dict, str, str, int, tuple[int, int, int], float, bool, int]]]:
    """Split an overflowing row into balanced sub-rows that each fit within max_w."""
    if len(w_entries) <= 1:
        return [w_entries]
    total_w = sum(e[7] for e in w_entries) + word_gap * (len(w_entries) - 1)
    if total_w <= max_w:
        return [w_entries]

    # Try an even 2-way split first if both halves fit cleanly (most visually balanced)
    best_split = None
    best_diff = 10**9
    for idx in range(1, len(w_entries)):
        left = w_entries[:idx]
        right = w_entries[idx:]
        lw = sum(e[7] for e in left) + word_gap * (len(left) - 1)
        rw = sum(e[7] for e in right) + word_gap * (len(right) - 1)
        if lw <= max_w and rw <= max_w:
            diff = abs(lw - rw)
            if diff < best_diff:
                best_diff = diff
                best_split = [left, right]
    if best_split is not None:
        return best_split

    # Otherwise greedy wrap into as many rows as needed
    sub_rows: list[list[tuple]] = []
    cur: list[tuple] = []
    cur_w = 0
    for e in w_entries:
        iw = e[7]
        if cur and (cur_w + word_gap + iw > max_w):
            sub_rows.append(cur)
            cur = [e]
            cur_w = iw
        else:
            cur.append(e)
            cur_w += (word_gap if len(cur) > 1 else 0) + iw
    if cur:
        sub_rows.append(cur)
    return sub_rows


def compile_kinetic_rows(
    lockup: dict,
    plate: str | None,
    fonts: dict[str, str],
    accent_rgb: tuple[int, int, int],
    default_anchor_y: int,
) -> list[CompiledWord]:
    st = float(lockup["start"])
    base_cx = WIN_W // 2 + int(lockup.get("offset_x", 0))
    cy = int(lockup.get("anchor_y", 495 if plate else default_anchor_y))
    word_gap = int(lockup.get("word_gap", 14))
    row_gap = int(lockup.get("row_gap", 4))
    max_safe_w = min(SAFE_MAX_W, int(lockup.get("max_width", SAFE_MAX_W)))

    rows_spec = lockup.get("rows")
    if rows_spec is None:
        flat_words = [
            (item if isinstance(item, dict) else {"w": str(item), "at": st})
            for item in lockup.get("words", [])
        ]
        rows_spec = [{"align": "center", "words": flat_words}] if flat_words else []

    compiled_words: list[CompiledWord] = []
    measured_rows: list[tuple[str, int, int, int, int, int, list[tuple[CompiledWord, int]]]] = []
    max_row_width = 0

    for r_spec in rows_spec:
        if isinstance(r_spec, dict):
            align = str(r_spec.get("align", "center")).lower()
            dx = int(r_spec.get("dx", 0))
            dy = int(r_spec.get("dy", 0))
            w_list = list(r_spec.get("words", []))
        else:
            align, dx, dy = "center", 0, 0
            w_list = list(r_spec)

        # Resolve styles, clamp any single word wider than max_safe_w, and separate explicit pos scatter words
        row_entries: list[tuple[dict, str, str, int, tuple[int, int, int], float, bool, int]] = []
        for wd in w_list:
            txt = str(wd.get("w") or wd.get("text") or "").strip()
            if not txt:
                continue
            fp, sz, col, tr, is_scr = resolve_token_style(str(wd.get("style", "sans")), plate, fonts, accent_rgb, wd)
            iw = _measure_word_width(txt, fp, sz, tr, is_scr)
            if iw > max_safe_w:
                scale = (max_safe_w - 8) / max(1, iw)
                sz = max(36, int(math.floor(sz * scale)))
                tr = tr * scale
                iw = _measure_word_width(txt, fp, sz, tr, is_scr)

            if wd.get("pos"):
                sp, pad, iw_sp, ih_sp, _ = build_base_word_sprite(txt, fp, sz, col, tr, is_script=is_scr)
                px = int(clamp(int(wd["pos"][0]), SAFE_PAD_X + iw_sp // 2, WIN_W - SAFE_PAD_X - iw_sp // 2))
                py = int(clamp(int(wd["pos"][1]), SAFE_PAD_Y + ih_sp // 2, WIN_H - SAFE_PAD_Y - ih_sp // 2))
                compiled_words.append(
                    CompiledWord(
                        text=txt, at=float(wd.get("at", st)),
                        x=px - iw_sp // 2, y=py - ih_sp // 2, pad=pad, ink_w=iw_sp, ink_h=ih_sp,
                        sp_base=sp, bloom=bool(wd.get("bloom", False)), is_script=is_scr,
                    )
                )
            else:
                row_entries.append((wd, txt, fp, sz, col, tr, is_scr, iw))

        if not row_entries:
            continue

        # Automatically wrap any row exceeding max_safe_w into balanced centered sub-rows
        wrapped_groups = _balanced_wrap_row(row_entries, max_safe_w, word_gap)
        was_wrapped = len(wrapped_groups) > 1

        for sub_entries in wrapped_groups:
            # Final safety scale if a sub-row still exceeds max_safe_w
            sub_w = sum(e[7] for e in sub_entries) + word_gap * (len(sub_entries) - 1)
            row_scale = min(1.0, (max_safe_w - 6) / max(1, sub_w)) if sub_w > max_safe_w else 1.0

            r_items: list[tuple[CompiledWord, int]] = []
            for wd, txt, fp, sz, col, tr, is_scr, _ in sub_entries:
                eff_sz = max(34, int(math.floor(sz * row_scale)))
                eff_tr = tr * row_scale
                sp, pad, iw_sp, ih_sp, base_top = build_base_word_sprite(txt, fp, eff_sz, col, eff_tr, is_script=is_scr)
                cw_obj = CompiledWord(
                    text=txt, at=float(wd.get("at", st)),
                    x=0, y=0, pad=pad, ink_w=iw_sp, ink_h=ih_sp,
                    sp_base=sp, bloom=bool(wd.get("bloom", False)), is_script=is_scr,
                )
                r_items.append((cw_obj, base_top))

            row_w = sum(it[0].ink_w for it in r_items) + word_gap * (len(r_items) - 1)
            max_row_width = max(max_row_width, row_w)
            row_base_top = max(it[1] for it in r_items)
            row_below = max(it[0].ink_h - it[1] for it in r_items)
            row_h = row_base_top + row_below
            eff_align = "center" if was_wrapped else align
            measured_rows.append((eff_align, dx, dy, row_w, row_h, row_base_top, r_items))

    # Place centered block vertically around cy, clamped strictly inside safe frame margins
    if measured_rows:
        block_w = min(max_safe_w, max(max_row_width, int(lockup.get("block_width", max_row_width))))
        block_x0 = int(clamp(base_cx - block_w // 2, SAFE_PAD_X, WIN_W - SAFE_PAD_X - block_w))
        tot_h = sum(mr[4] for mr in measured_rows) + row_gap * (len(measured_rows) - 1)
        cur_y = int(clamp(cy - tot_h // 2, SAFE_PAD_Y, max(SAFE_PAD_Y, WIN_H - SAFE_PAD_Y - tot_h)))

        for align, dx, dy, row_w, row_h, row_base_top, r_items in measured_rows:
            if align == "left":
                rx = block_x0 + dx
            elif align == "right":
                rx = block_x0 + block_w - row_w + dx
            else:
                rx = base_cx - row_w // 2 + dx

            # Strict horizontal safe-area clamp so no word ever touches or exits the frame edges
            rx = int(clamp(rx, SAFE_PAD_X, max(SAFE_PAD_X, WIN_W - SAFE_PAD_X - row_w)))

            cur_x = rx
            for cw_obj, b_top in r_items:
                cw_obj.x = cur_x
                cw_obj.y = int(clamp(cur_y + (row_base_top - b_top) + dy, SAFE_PAD_Y, max(SAFE_PAD_Y, WIN_H - SAFE_PAD_Y - cw_obj.ink_h)))
                compiled_words.append(cw_obj)
                cur_x += cw_obj.ink_w + word_gap
            cur_y += row_h + row_gap

    # Ensure scatter/non-script draw order cleanly puts non-bloom & sans before bloom/hero
    compiled_words.sort(key=lambda w: (1 if (w.is_script or w.bloom) else 0))
    return compiled_words


def parse_legacy_el(val: str | dict | None, default_at: float) -> tuple[str, float] | None:
    if val is None:
        return None
    if isinstance(val, dict):
        txt = str(val.get("text", "")).strip()
        return (txt, float(val.get("at", default_at))) if txt else None
    txt = str(val).strip()
    return (txt, default_at) if txt else None


def compile_legacy_lockup(
    lockup: dict,
    plate: str | None,
    fonts: dict[str, str],
    accent_rgb: tuple[int, int, int],
    default_anchor_y: int,
) -> list[CompiledWord]:
    """Compile simple / tier3 / bento_left / bento_script into exact CompiledWords cleanly."""
    st = float(lockup["start"])
    layout = str(lockup.get("layout", "simple")).lower()
    base_cx = WIN_W // 2 + int(lockup.get("offset_x", 0))
    cy = int(lockup.get("anchor_y", 495 if plate else default_anchor_y))
    on_light = plate == "offwhite_paper"
    sans_col = INK_DARK if on_light else WHITE
    scr_col = CRIMSON if on_light else accent_rgb
    words: list[CompiledWord] = []

    if layout == "simple":
        sans_sz = int(lockup.get("size", 52))
        track = float(lockup.get("tracking", -1.4))
        raw_lines = lockup.get("lines")
        if raw_lines is None:
            raw_lines = [ln for ln in str(lockup.get("text", "")).splitlines() if ln.strip()]
        parsed = [p for p in (parse_legacy_el(x, st) for x in raw_lines) if p is not None]
        if not parsed:
            return words
        built = [(*build_base_word_sprite(txt, fonts["sans_semi"], sans_sz, sans_col, track, False), txt, at_t) for txt, at_t in parsed]
        line_gap = int(round(sans_sz * 0.22))
        tot_h = sum(b[3] for b in built) + line_gap * (len(built) - 1)
        cur_y = cy - tot_h // 2
        for sp, pad, iw, ih, _, txt, at_t in built:
            words.append(CompiledWord(txt, at_t, base_cx - iw // 2, cur_y, pad, iw, ih, sp))
            cur_y += ih + line_gap

    elif layout == "tier3":
        sans_sz = int(lockup.get("sans_size", 42))
        script_sz = int(lockup.get("hero_size", 116))
        track = float(lockup.get("tracking", -1.2))
        blocks = []
        for kind, key in [("sans", "top"), ("script", "hero"), ("sans", "bottom")]:
            el = parse_legacy_el(lockup.get(key), st)
            if not el:
                continue
            is_s = kind == "script"
            sp, pad, iw, ih, _ = build_base_word_sprite(
                el[0], fonts["script"] if is_s else fonts["sans_semi"],
                script_sz if is_s else sans_sz,
                scr_col if is_s else sans_col,
                0.0 if is_s else track, is_s,
            )
            blocks.append((is_s, el[0], el[1], sp, pad, iw, ih))
        gap = int(lockup.get("gap", -4))
        tot_h = sum(b[6] for b in blocks) + gap * max(0, len(blocks) - 1)
        cur_y = cy - tot_h // 2
        for pass_s in (False, True):
            ry = cur_y
            for is_s, txt, at_t, sp, pad, iw, ih in blocks:
                if is_s == pass_s:
                    words.append(CompiledWord(txt, at_t, base_cx - iw // 2, ry, pad, iw, ih, sp, is_script=is_s))
                ry += ih + gap

    elif layout in ("bento_left", "bento_script"):
        is_scr_top = layout == "bento_script"
        top_sz = int(lockup.get("top_size" if is_scr_top else "left_size", 108 if is_scr_top else 112))
        sm_sz = int(lockup.get("right_size", 38))
        bot_sz = int(lockup.get("hero_size", 114))
        track = float(lockup.get("tracking", -1.2))
        top_el = parse_legacy_el(lockup.get("top_hero" if is_scr_top else "left"), st)
        r_els = [p for p in (parse_legacy_el(x, st) for x in lockup.get("right_lines", [])) if p is not None]
        bot_el = parse_legacy_el(lockup.get("bottom_hero") or (None if is_scr_top else lockup.get("hero")), st)

        top_b = build_base_word_sprite(
            top_el[0], fonts["script"] if is_scr_top else fonts["sans_semi"], top_sz,
            scr_col if is_scr_top else sans_col, 0.0 if is_scr_top else track, is_scr_top
        ) if top_el else None
        r_b = [(*build_base_word_sprite(rt, fonts["sans_semi"], sm_sz, sans_col, track, False), rt, rat) for rt, rat in r_els]
        bot_b = build_base_word_sprite(bot_el[0], fonts["script"], bot_sz, scr_col, 0.0, True) if bot_el else None

        lw, lh = (top_b[2], top_b[3]) if top_b else (0, 0)
        r_gap, col_gap = 6, (12 if is_scr_top else 18)
        r_w = max((m[2] for m in r_b), default=0)
        r_h = sum(m[3] for m in r_b) + r_gap * max(0, len(r_b) - 1)
        top_w = lw + (col_gap if (lw and r_w) else 0) + r_w
        top_h = max(lh, r_h)
        bh = bot_b[3] if bot_b else 0
        v_gap = int(lockup.get("gap", -14 if is_scr_top else -8))
        tot_h = top_h + (v_gap + bh if bh else 0)
        top_y = cy - tot_h // 2
        top_x0 = base_cx - top_w // 2

        cur_ry = top_y + (top_h - r_h) // 2 + (6 if is_scr_top else 0)
        for sp, pad, iw, ih, _, rt, rat in r_b:
            words.append(CompiledWord(rt, rat, top_x0 + lw + col_gap, cur_ry, pad, iw, ih, sp))
            cur_ry += ih + r_gap
        if top_b and top_el:
            sp, pad, iw, ih, _ = top_b
            words.append(CompiledWord(top_el[0], top_el[1], top_x0, top_y + (top_h - lh) // 2, pad, iw, ih, sp, is_script=is_scr_top))
        if bot_b and bot_el:
            sp, pad, iw, ih, _ = bot_b
            words.append(CompiledWord(bot_el[0], bot_el[1], base_cx - iw // 2, top_y + top_h + v_gap, pad, iw, ih, sp, is_script=True))

    return words


def compile_all_lockups(
    lockups_raw: list[dict],
    fonts: dict[str, str],
    accent_rgb: tuple[int, int, int],
    default_anchor_y: int,
) -> list[CompiledLockup]:
    compiled: list[CompiledLockup] = []
    for lk in lockups_raw:
        layout = str(lk.get("layout", "simple")).lower()
        plate = lk.get("plate")
        if layout == "paper_plate" and not plate:
            plate = "offwhite_paper"
        fps_jitter = float(lk.get("fps_jitter", 10.0))
        anim_dur = float(lk.get("anim_dur", 0.12 if layout in ("kinetic_stack", "paper_plate") else 0.09))
        blur_bg_at = float(lk["blur_bg_at"]) if lk.get("blur_bg_at") is not None else None

        if layout in ("kinetic_stack", "paper_plate"):
            words = compile_kinetic_rows(lk, plate, fonts, accent_rgb, default_anchor_y)
        else:
            words = compile_legacy_lockup(lk, plate, fonts, accent_rgb, default_anchor_y)

        if words:
            bx0 = max(0, min(w.x - w.pad - 18 for w in words))
            by0 = max(0, min(w.y - w.pad - 18 for w in words))
            bx1 = min(WIN_W, max(w.x + w.sp_base.width - w.pad + 18 for w in words))
            by1 = min(WIN_H, max(w.y + w.sp_base.height - w.pad + 22 for w in words))
        else:
            bx0, by0, bx1, by1 = 0, 0, 2, 2

        sh_strength = 0.0 if plate == "offwhite_paper" else (0.34 if plate == "dark_paper" else 0.48)
        compiled.append(
            CompiledLockup(
                start=float(lk["start"]),
                end=float(lk["end"]),
                plate=plate,
                fps_jitter=fps_jitter,
                anim_dur=max(0.03, anim_dur),
                blur_bg_at=blur_bg_at,
                words=words,
                bbox=(bx0, by0, max(bx0 + 2, bx1), max(by0 + 2, by1)),
                shadow_strength=sh_strength,
            )
        )
    return compiled


# ---------------------------------------------------------------------------
# Fast Cached Per-Frame Overlay Renderer (Optical Blur-Deblur + Tight Shadow)
# ---------------------------------------------------------------------------

def render_word_entering(w: CompiledWord, u: float) -> tuple[Image.Image, int, int]:
    """Liquid-sharp optical blur-deblur (8px -> 0px) + opacity + subtle 3px vertical settle."""
    e = ease_out_cubic(u)
    alpha_u = clamp(u * 1.15)
    blur_r = (1.0 - e) * 8.0
    dy = int(round((1.0 - e) * 3.0))

    sp = w.sp_base
    if alpha_u < 0.99:
        r, g, b, a = sp.split()
        a = a.point(lambda p, f=alpha_u: int(p * f))
        sp = Image.merge("RGBA", (r, g, b, a))

    extra = 0
    if blur_r > 0.35:
        extra = min(20, int(math.ceil(blur_r * 2.2)))
        expanded = Image.new("RGBA", (sp.width + extra * 2, sp.height + extra * 2), (0, 0, 0, 0))
        expanded.paste(sp, (extra, extra))
        sp = expanded.filter(ImageFilter.GaussianBlur(radius=blur_r))

    return sp, (w.x - w.pad - extra), (w.y - w.pad + dy - extra)


def render_word_blurred_bg(w: CompiledWord, blur_u: float) -> tuple[Image.Image, int, int]:
    """Soft depth-blur decay (alpha 100% -> 22%, blur 0px -> 9px) when bloom hero activates."""
    e = ease_out_cubic(blur_u)
    alpha_u = 1.0 - 0.78 * e
    blur_r = 9.0 * e
    sp = w.sp_base
    r, g, b, a = sp.split()
    a = a.point(lambda p, f=alpha_u: int(p * f))
    sp = Image.merge("RGBA", (r, g, b, a))
    extra = min(20, int(math.ceil(blur_r * 2.2)))
    if extra > 0:
        expanded = Image.new("RGBA", (sp.width + extra * 2, sp.height + extra * 2), (0, 0, 0, 0))
        expanded.paste(sp, (extra, extra))
        sp = expanded.filter(ImageFilter.GaussianBlur(radius=blur_r))
    return sp, (w.x - w.pad - extra), (w.y - w.pad - extra)


def render_compiled_lockup(lk: CompiledLockup, t: float) -> tuple[Image.Image, int, int] | None:
    if not lk.words:
        return None
    bx0, by0, bx1, by1 = lk.bbox
    bw, bh = bx1 - bx0, by1 - by0
    any_animating = False
    state_key: list[int] = []

    blur_active = lk.blur_bg_at is not None and t >= lk.blur_bg_at
    blur_u = clamp((t - lk.blur_bg_at) / 0.14) if blur_active else 0.0
    if blur_active and blur_u < 1.0:
        any_animating = True

    for w in lk.words:
        if t < w.at:
            state_key.append(0)
        else:
            u = (t - w.at) / lk.anim_dur
            if u < 1.0:
                any_animating = True
                state_key.append(1)
            elif blur_active and not w.bloom:
                state_key.append(3)
            else:
                state_key.append(2)

    key_tuple = tuple(state_key)
    if not any_animating and key_tuple in lk.cache:
        return lk.cache[key_tuple]

    tight = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
    any_drawn = False
    for w, st_code in zip(lk.words, state_key):
        if st_code == 0:
            continue
        any_drawn = True
        if st_code == 1:
            sp, sx, sy = render_word_entering(w, (t - w.at) / lk.anim_dur)
        elif st_code == 3:
            sp, sx, sy = render_word_blurred_bg(w, blur_u)
        else:
            sp, sx, sy = w.sp_base, (w.x - w.pad), (w.y - w.pad)
        tight.alpha_composite(sp, (sx - bx0, sy - by0))

    if not any_drawn:
        return None

    if lk.shadow_strength > 0.01:
        a_ch = tight.getchannel("A")
        sh_a = a_ch.point(lambda p, s=lk.shadow_strength: int(p * s)).filter(ImageFilter.GaussianBlur(radius=8))
        sh_layer = Image.new("RGBA", (bw, bh), (0, 0, 0, 255))
        sh_layer.putalpha(sh_a)
        combined = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
        combined.alpha_composite(sh_layer, (0, 3))
        combined.alpha_composite(tight)
        res = (combined, bx0, by0)
    else:
        res = (tight, bx0, by0)

    if not any_animating:
        lk.cache[key_tuple] = res
    return res


# ---------------------------------------------------------------------------
# Audio Filter Builder (52 Hz Sub-Breaths + Optional Transition Whooshes)
# ---------------------------------------------------------------------------

def build_audio_filter(
    sub_breaths: list[float],
    whooshes: list[dict],
    no_subs: bool,
) -> tuple[list[str], str]:
    extra_inputs: list[str] = []
    # 0: base_mp4, 1: rawvideo_pipe (980x1000)
    next_idx = 2
    filters: list[str] = []
    mix_labels = ["[0:a]"]

    if not no_subs and sub_breaths:
        for idx, t0 in enumerate(sub_breaths):
            ms = max(0, int(round(float(t0) * 1000)))
            filters.append(
                f"sine=frequency=52:duration=0.45:sample_rate=48000,"
                f"aformat=channel_layouts=stereo,"
                f"afade=t=in:st=0:d=0.06,afade=t=out:st=0.20:d=0.25,"
                f"volume=-18.5dB,adelay={ms}|{ms}[sub_{idx}]"
            )
            mix_labels.append(f"[sub_{idx}]")

    valid_w = [w for w in whooshes if Path(str(w.get("path", DEFAULT_WOOSH))).exists()]
    if valid_w:
        # Group by file path so each whoosh file is only opened once
        by_path: dict[str, list[dict]] = {}
        for w in valid_w:
            p = str(w.get("path", DEFAULT_WOOSH))
            by_path.setdefault(p, []).append(w)
        w_cnt = 0
        for p, items in by_path.items():
            extra_inputs.extend(["-i", p])
            in_i = next_idx
            next_idx += 1
            if len(items) > 1:
                splits = "".join(f"[ws_{w_cnt + k}]" for k in range(len(items)))
                filters.append(f"[{in_i}:a]asplit={len(items)}{splits}")
            for k, item in enumerate(items):
                lbl_in = f"[ws_{w_cnt + k}]" if len(items) > 1 else f"[{in_i}:a]"
                ms = max(0, int(round(float(item["at"]) * 1000)))
                db = float(item.get("db", -12.0))
                filters.append(
                    f"{lbl_in}atrim=start=0:end=0.32,asetpts=PTS-STARTPTS,"
                    f"aresample=48000,aformat=channel_layouts=stereo,"
                    f"highpass=f=180,afade=t=in:st=0:d=0.02,afade=t=out:st=0.22:d=0.10,"
                    f"volume={db:.1f}dB,adelay={ms}|{ms}[sfx_w_{w_cnt + k}]"
                )
                mix_labels.append(f"[sfx_w_{w_cnt + k}]")
            w_cnt += len(items)

    if len(mix_labels) == 1:
        filters.append("[0:a]aresample=48000,aformat=channel_layouts=stereo[a_out]")
    else:
        filters.append(
            f"{''.join(mix_labels)}amix=inputs={len(mix_labels)}:duration=first:normalize=0,"
            f"alimiter=limit=0.82,volume=-0.4dB,aresample=48000,aformat=channel_layouts=stereo[a_out]"
        )
    return extra_inputs, ";\n".join(filters)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Render fast word-synced kinetic typography & tactile analog textures onto a podcast Short."
    )
    parser.add_argument("--input", required=True, help="Clean captionless base MP4 from render_podcast_clip.py.")
    parser.add_argument("--stacks-json", required=True, help="JSON spec of kinetic lockups, broll_windows & audio.")
    parser.add_argument("--output", required=True, help="Final output MP4 path.")
    parser.add_argument("--broll-json", default=None, help="Optional B-roll JSON to auto-wrap in analog grit textures.")
    parser.add_argument("--sans-font", default=DEFAULT_SANS_SEMI, help="Primary geometric sans TTF path.")
    parser.add_argument("--script-font", default=DEFAULT_SCRIPT, help="Accent brush-script TTF path.")
    parser.add_argument("--accent-color", default="#D9382E", help="Default crimson red hex color. Default: #D9382E.")
    parser.add_argument("--anchor-y", type=int, default=675, help="Vertical center inside 980x1000 window.")
    parser.add_argument("--no-grade", action="store_true", help="Disable subtle film grade & edge vignette.")
    parser.add_argument("--no-texture", action="store_true", help="Disable 35mm film grain/dust on A-roll.")
    parser.add_argument("--no-sub-breaths", action="store_true", help="Disable optional 52 Hz sub-breaths.")
    parser.add_argument("--watermark", default=None, help="Optional watermark PNG composited above paper plates.")
    parser.add_argument(
        "--watermark-dark",
        default=None,
        help="Optional dark watermark PNG auto-swapped onto offwhite_paper plates so campaign logos stay visible.",
    )
    parser.add_argument(
        "--watermark-pos",
        choices=["top_right", "top_center", "upper_center", "bottom_right"],
        default="top_center",
    )
    parser.add_argument("--watermark-width", type=int, default=235)
    parser.add_argument("--watermark-opacity", type=float, default=0.96)
    args = parser.parse_args()

    base_mp4 = Path(args.input).expanduser().resolve()
    if not base_mp4.exists():
        sys.exit(f"Error: input MP4 not found: {base_mp4}")
    spec_path = Path(args.stacks_json).expanduser().resolve()
    if not spec_path.exists():
        sys.exit(f"Error: stacks JSON not found: {spec_path}")

    raw_spec = json.loads(spec_path.read_text(encoding="utf-8-sig"))
    if isinstance(raw_spec, list):
        lockups_raw = raw_spec
        sub_breaths: list[float] = []
        whooshes: list[dict] = []
        broll_windows: list[dict] = []
    else:
        lockups_raw = list(raw_spec.get("lockups", []))
        sub_breaths = [float(x) for x in raw_spec.get("sub_breaths", [])]
        whooshes = list(raw_spec.get("whooshes", []))
        broll_windows = list(raw_spec.get("broll_windows", []))

    if args.broll_json and not broll_windows:
        bp = Path(args.broll_json).expanduser().resolve()
        if bp.exists():
            for br in json.loads(bp.read_text(encoding="utf-8-sig")):
                broll_windows.append({
                    "start": float(br["start"]),
                    "end": float(br["end"]),
                    "texture": "paper_grit",
                    "fps_jitter": 10,
                    "opacity": 0.18,
                    "hold_fps": 15,
                    "dust": True,
                })

    fonts = {
        "sans_med": resolve_font(DEFAULT_SANS_MED, FALLBACK_SANS),
        "sans_semi": resolve_font(args.sans_font, FALLBACK_SANS),
        "sans_bold": resolve_font(DEFAULT_SANS_BOLD, FALLBACK_SANS),
        "script": resolve_font(args.script_font, FALLBACK_SCRIPT),
        "serif_it": resolve_font(DEFAULT_SERIF_IT, FALLBACK_SERIF_IT),
    }
    accent_rgb = parse_hex_color(args.accent_color)
    out_mp4 = Path(args.output).expanduser().resolve()
    out_mp4.parent.mkdir(parents=True, exist_ok=True)

    textures = TexturePool(TEX_DIR)
    compiled_lockups = compile_all_lockups(lockups_raw, fonts, accent_rgb, args.anchor_y)

    wm_light: Image.Image | None = None
    wm_dark: Image.Image | None = None
    wm_win_x, wm_win_y = 0, 0
    dual_watermark = False
    if args.watermark and args.watermark_dark:
        wm_l_path = Path(args.watermark).expanduser().resolve()
        wm_d_path = Path(args.watermark_dark).expanduser().resolve()
        if wm_l_path.exists() and wm_d_path.exists():
            wm_light = load_watermark_rgba(wm_l_path, args.watermark_width, args.watermark_opacity)
            wm_dark = load_watermark_rgba(wm_d_path, args.watermark_width, args.watermark_opacity)
            wm_win_x, wm_win_y = watermark_win_xy(args.watermark_pos, wm_light.width, wm_light.height)
            dual_watermark = True

    # Probe duration for 1-frame mask & shortest alignment
    dur_str = subprocess.check_output(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(base_mp4)],
        text=True,
    ).strip()
    total_dur = float(dur_str)

    with tempfile.TemporaryDirectory(prefix="text_stack_") as tmp:
        tmp_dir = Path(tmp)
        audio_extra_in, audio_fc = build_audio_filter(sub_breaths, whooshes, args.no_sub_breaths)

        # Overlay 980x1000 Python window onto 1080x1920 base_mp4 with rounded mask in C
        mask_expr = build_rounded_rect_mask_expr(WIN_W, WIN_H, WIN_RADIUS)
        v_filters = [
            f"color=c=black:s={WIN_W}x{WIN_H}:r={FPS:.4f}:d=0.04,"
            f"format=gray,geq=lum='{mask_expr}',"
            f"loop=loop=-1:size=1:start=0,trim=duration={total_dur + 0.1:.3f}[win_mask]",
            f"[1:v]format=rgba[py_rgba]",
            f"[py_rgba][win_mask]alphamerge,fps={FPS:.4f}[win_rounded]",
            f"[0:v][win_rounded]overlay={WIN_X}:{WIN_Y}:shortest=1[v_main]",
        ]
        wm_extra_in: list[str] = []
        v_out_label = "[v_main]"
        if args.watermark and not dual_watermark:
            wm_path = Path(args.watermark).expanduser().resolve()
            if wm_path.exists():
                wm_idx = 2 + len(audio_extra_in) // 2
                wm_extra_in = ["-i", str(wm_path)]
                wm_w = max(80, min(600, int(args.watermark_width)))
                wm_h = max(40, int(round(wm_w * 0.45)))
                wx, wy = watermark_xy_expr(args.watermark_pos, wm_w, wm_h)
                v_filters.append(
                    f"[{wm_idx}:v]scale={wm_w}:-1:flags=lanczos,format=rgba,"
                    f"colorchannelmixer=aa={args.watermark_opacity:.2f},"
                    f"loop=loop=-1:size=1:start=0,fps={FPS:.4f},trim=duration={total_dur:.3f}[wm_loop]"
                )
                v_filters.append(f"[v_main][wm_loop]overlay={wx}:{wy}:shortest=1[v_final]")
                v_out_label = "[v_final]"

        full_fc = ";\n".join(v_filters) + ";\n" + audio_fc
        fc_file = tmp_dir / "filtergraph.txt"
        fc_file.write_text(full_fc, encoding="utf-8")

        # Window-only decode (980x1000): 2.12x faster pipe vs full 1080x1920!
        if args.no_grade:
            dec_fc = f"[0:v]crop={WIN_W}:{WIN_H}:{WIN_X}:{WIN_Y},format=rgb24[v_dec]"
        else:
            dec_fc = (
                f"[0:v]crop={WIN_W}:{WIN_H}:{WIN_X}:{WIN_Y},"
                f"eq=saturation=0.80:contrast=1.06:brightness=-0.015:gamma=0.97,"
                f"format=rgb24[v_dec]"
            )
        dec_cmd = [
            "ffmpeg", "-v", "error", "-i", str(base_mp4),
            "-filter_complex", dec_fc, "-map", "[v_dec]",
            "-f", "rawvideo", "-pix_fmt", "rgb24", "-",
        ]
        enc_cmd = [
            "ffmpeg", "-y", "-v", "error",
            "-i", str(base_mp4),
            "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{WIN_W}x{WIN_H}", "-r", f"{FPS:.4f}", "-i", "-",
            *audio_extra_in,
            *wm_extra_in,
            "-/filter_complex", str(fc_file),
            "-map", v_out_label, "-map", "[a_out]",
            "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2",
            "-movflags", "+faststart", "-shortest", str(out_mp4),
        ]

        dec = subprocess.Popen(dec_cmd, stdout=subprocess.PIPE)
        enc = subprocess.Popen(enc_cmd, stdin=subprocess.PIPE)
        frame_bytes = WIN_W * WIN_H * 3
        frame_idx = 0
        hold_cache: dict[int, tuple[int, Image.Image]] = {}

        try:
            assert dec.stdout is not None and enc.stdin is not None
            while True:
                buf = dec.stdout.read(frame_bytes)
                if len(buf) < frame_bytes:
                    break
                t = frame_idx / FPS
                raw_win = Image.frombytes("RGB", (WIN_W, WIN_H), buf)

                active_lk: CompiledLockup | None = None
                for lk in compiled_lockups:
                    if lk.start <= t < lk.end:
                        active_lk = lk
                        break

                if active_lk is not None and active_lk.plate in ("offwhite_paper", "dark_paper"):
                    win_out = textures.render_paper_frame(active_lk.plate, t, active_lk.fps_jitter)
                else:
                    active_bw_idx = None
                    active_bw = None
                    for bi, bw in enumerate(broll_windows):
                        if float(bw["start"]) <= t < float(bw["end"]):
                            active_bw_idx = bi
                            active_bw = bw
                            break

                    if active_bw is not None:
                        h_fps = active_bw.get("hold_fps")
                        if h_fps and float(h_fps) > 0:
                            bucket = int((t - float(active_bw["start"])) * float(h_fps))
                            cached_b = hold_cache.get(active_bw_idx)
                            if cached_b is not None and cached_b[0] == bucket:
                                src_win = cached_b[1]
                            else:
                                src_win = raw_win
                                hold_cache[active_bw_idx] = (bucket, raw_win)
                        else:
                            src_win = raw_win
                        win_out = textures.apply_broll_analog(src_win, t, active_bw)
                    elif args.no_texture:
                        win_out = raw_win
                    else:
                        win_out = textures.apply_aroll_analog(raw_win, t, use_vig=(not args.no_grade))

                if active_lk is not None:
                    ov = render_compiled_lockup(active_lk, t)
                    if ov is not None:
                        ov_rgba, ox, oy = ov
                        win_out.paste(ov_rgba, (ox, oy), ov_rgba)

                if dual_watermark and wm_light is not None and wm_dark is not None:
                    wm_img = (
                        wm_dark
                        if (active_lk is not None and active_lk.plate == "offwhite_paper")
                        else wm_light
                    )
                    win_out.paste(wm_img, (wm_win_x, wm_win_y), wm_img)

                enc.stdin.write(win_out.tobytes())
                frame_idx += 1
        finally:
            if dec.stdout:
                dec.stdout.close()
            if enc.stdin:
                enc.stdin.close()
            dec.wait()
            enc.wait()

        if dec.returncode != 0 or enc.returncode != 0:
            sys.exit(f"Pipeline failed: dec={dec.returncode}, enc={enc.returncode}")

    print(f"Rendered kinetic text-stack clip ({frame_idx} frames): {out_mp4}")


if __name__ == "__main__":
    main()
