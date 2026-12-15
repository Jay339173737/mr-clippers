#!/usr/bin/env python3
"""Render dark-cinema editorial typography, film grade & vignette onto a clean base MP4."""

from __future__ import annotations

import argparse
import json
import math
import os
import subprocess
import sys
import tempfile
from pathlib import Path

PY314 = r"C:\Users\jayro\AppData\Local\Programs\Python\Python314\python.exe"
try:
    from PIL import Image, ImageDraw, ImageFilter, ImageFont
except ImportError:
    if Path(PY314).exists() and Path(sys.executable).resolve() != Path(PY314).resolve():
        sys.exit(subprocess.call([PY314, *sys.argv]))
    sys.exit("Error: Pillow (PIL) is required. Install Pillow or run with Python 3.14.")

W = 1080
H = 1920
FPS = 30000 / 1001  # 29.97

WIN_X = 50
WIN_Y = 585
WIN_W = 980
WIN_H = 1000
WIN_RADIUS = 52

GARA_IT = r"C:\Windows\Fonts\GARAIT.TTF"
GARA_RG = r"C:\Windows\Fonts\GARA.TTF"
FONT_DIR = Path(r"C:\Users\jayro\AppData\Local\Microsoft\Windows\Fonts")
POP_LIGHT = str(FONT_DIR / "Poppins-Light.ttf")
POP_MED = str(FONT_DIR / "Poppins-Medium.ttf")
FALLBACK_SERIF = r"C:\Windows\Fonts\georgiai.ttf"
FALLBACK_SANS = r"C:\Windows\Fonts\segoeui.ttf"


def resolve_font_path(primary: str, fallback: str) -> str:
    return primary if Path(primary).exists() else fallback


def clamp(v: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return max(lo, min(hi, v))


def ease_out_expo(u: float) -> float:
    u = clamp(u)
    return 1.0 if u >= 1.0 else 1.0 - (2.0 ** (-10.0 * u))


def ease_in_quad(u: float) -> float:
    u = clamp(u)
    return u * u


def parse_rgb(val, default: tuple[int, int, int]) -> tuple[int, int, int]:
    if isinstance(val, (list, tuple)) and len(val) == 3:
        return (int(val[0]), int(val[1]), int(val[2]))
    if isinstance(val, str) and val.startswith("#") and len(val) == 7:
        return (int(val[1:3], 16), int(val[3:5], 16), int(val[5:7], 16))
    return default


def build_window_vignette(strength: float = 1.0) -> Image.Image:
    """Precompute a soft editorial perimeter vignette keeping center, logo, and captions clean."""
    vig = Image.new("RGBA", (WIN_W, WIN_H), (0, 0, 0, 0))
    if strength <= 0.01:
        return vig
    px = vig.load()
    cx, cy = WIN_W * 0.52, WIN_H * 0.48
    max_a = int(round(165 * clamp(strength, 0.0, 1.4)))
    for y in range(WIN_H):
        dy = (y - cy) / (WIN_H * 0.54)
        for x in range(WIN_W):
            dx = (x - cx) / (WIN_W * 0.52)
            r = math.sqrt(dx * dx + dy * dy)
            edge = clamp((r - 0.62) / 0.58)
            a = min(max_a, int(round((edge ** 1.8) * 155.0 * strength)))
            px[x, y] = (4, 5, 8, a)
    return vig


def build_rounded_window_mask() -> Image.Image:
    """Anti-aliased mask matching render_podcast_clip.py WIN_RADIUS=52."""
    scale = 2
    m = Image.new("L", (WIN_W * scale, WIN_H * scale), 0)
    d = ImageDraw.Draw(m)
    d.rounded_rectangle(
        (0, 0, WIN_W * scale - 1, WIN_H * scale - 1),
        radius=WIN_RADIUS * scale,
        fill=255,
    )
    return m.resize((WIN_W, WIN_H), Image.Resampling.LANCZOS)


def measure_tracked(font: ImageFont.FreeTypeFont, text: str, tracking: int) -> tuple[int, int]:
    if tracking == 0:
        b = font.getbbox(text)
        return max(1, b[2] - b[0]), max(1, b[3] - b[1])
    w = sum(int(font.getlength(ch)) + tracking for ch in text)
    b = font.getbbox("Ag")
    return max(1, w), max(1, b[3] - b[1])


def draw_cinematic_text(
    canvas: Image.Image,
    text: str,
    x: int,
    y: int,
    font: ImageFont.FreeTypeFont,
    color_rgb: tuple[int, int, int],
    t: float,
    t_in: float,
    t_out: float,
    in_dur: float = 0.45,
    out_dur: float = 0.40,
    tracking: int = 0,
    align: str = "left",
    max_blur: float = 9.0,
) -> None:
    """Render typography with optical camera-focus reveal (blur->sharp) and subtle vertical settle."""
    if not text or t < t_in or t > t_out:
        return

    if t < t_in + in_dur:
        u = ease_out_expo((t - t_in) / max(0.05, in_dur))
        alpha = clamp((t - t_in) / max(0.04, in_dur * 0.7))
        blur_r = (1.0 - u) * max_blur
        dy = int(round((1.0 - u) * 10))
    elif t > t_out - out_dur:
        u = ease_in_quad((t - (t_out - out_dur)) / max(0.05, out_dur))
        alpha = 1.0 - u
        blur_r = u * (max_blur * 0.65)
        dy = int(round(-u * 6))
    else:
        alpha = 1.0
        blur_r = 0.0
        dy = 0

    if alpha <= 0.01:
        return

    pad = 24
    tw, th = measure_tracked(font, text, tracking)
    lw, lh = tw + pad * 2, th + pad * 2
    layer = Image.new("RGBA", (lw, lh), (0, 0, 0, 0))
    ld = ImageDraw.Draw(layer)

    sh_col = (0, 0, 0, int(145 * alpha))
    tx_col = (color_rgb[0], color_rgb[1], color_rgb[2], int(245 * alpha))
    b0 = font.getbbox("Ag" if tracking else text)
    oy = pad - b0[1]

    if tracking == 0:
        ld.text((pad, oy + 2), text, font=font, fill=sh_col)
        ld.text((pad, oy), text, font=font, fill=tx_col)
    else:
        cx = pad
        for ch in text:
            ld.text((cx, oy + 2), ch, font=font, fill=sh_col)
            ld.text((cx, oy), ch, font=font, fill=tx_col)
            cx += int(font.getlength(ch)) + tracking

    if blur_r > 0.35:
        layer = layer.filter(ImageFilter.GaussianBlur(radius=blur_r))

    draw_x = (x - tw // 2 - pad) if align == "center" else (x - pad)
    canvas.alpha_composite(layer, (draw_x, y + dy - pad))


def draw_hairline(
    canvas: Image.Image,
    x: int,
    y: int,
    target_w: int,
    t: float,
    t_in: float,
    t_out: float,
    color_rgb: tuple[int, int, int] = (242, 239, 233),
    center: bool = False,
) -> None:
    """Draw a delicate 1px horizontal editorial rule extending smoothly."""
    if t < t_in or t > t_out:
        return
    if t < t_in + 0.40:
        u = ease_out_expo((t - t_in) / 0.40)
        a = clamp((t - t_in) / 0.25)
    elif t > t_out - 0.35:
        u = 1.0
        a = 1.0 - ease_in_quad((t - (t_out - 0.35)) / 0.35)
    else:
        u = 1.0
        a = 1.0

    w_now = int(round(target_w * u))
    if w_now < 2 or a <= 0.01:
        return
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    od = ImageDraw.Draw(ov)
    x0 = (x - w_now // 2) if center else x
    x1 = x0 + w_now
    od.line([(x0, y), (x1, y)], fill=(color_rgb[0], color_rgb[1], color_rgb[2], int(155 * a)), width=1)
    canvas.alpha_composite(ov)


class FontBank:
    """Cache Pillow font instances by (path, size)."""

    def __init__(self) -> None:
        self._cache: dict[tuple[str, int], ImageFont.FreeTypeFont] = {}
        self.gara_it = resolve_font_path(GARA_IT, FALLBACK_SERIF)
        self.gara_rg = resolve_font_path(GARA_RG, FALLBACK_SERIF)
        self.pop_l = resolve_font_path(POP_LIGHT, FALLBACK_SANS)
        self.pop_m = resolve_font_path(POP_MED, FALLBACK_SANS)

    def get(self, kind: str, size: int) -> ImageFont.FreeTypeFont:
        path = {
            "gara_it": self.gara_it,
            "gara_rg": self.gara_rg,
            "pop_l": self.pop_l,
            "pop_m": self.pop_m,
        }.get(kind, self.gara_it)
        key = (path, size)
        if key not in self._cache:
            self._cache[key] = ImageFont.truetype(path, size)
        return self._cache[key]


def apply_editorial_frame(
    frame_rgb: Image.Image,
    t: float,
    spec: dict,
    fonts: FontBank,
    vignette: Image.Image,
    win_mask: Image.Image,
) -> Image.Image:
    """Composite vignette, optional moment dims, and editorial typography onto one frame."""
    canvas = frame_rgb.convert("RGBA")

    win_patch = canvas.crop((WIN_X, WIN_Y, WIN_X + WIN_W, WIN_Y + WIN_H))
    win_vig = Image.alpha_composite(win_patch, vignette)

    for d in spec.get("dims", []):
        ds = float(d["start"])
        de = float(d["end"])
        if ds <= t <= de and de > ds:
            dim_u = math.sin(math.pi * clamp((t - ds) / (de - ds)))
            max_a = int(d.get("alpha", 44))
            win_vig = Image.alpha_composite(
                win_vig,
                Image.new("RGBA", (WIN_W, WIN_H), (0, 0, 0, int(max_a * dim_u))),
            )

    canvas.paste(win_vig, (WIN_X, WIN_Y), win_mask)

    ivory = (247, 244, 238)
    muted = (176, 181, 190)

    for item in spec.get("items", []):
        itype = item.get("type", "pillar")
        t_in = float(item["start"])
        t_out = float(item["end"])
        if t < t_in or t > t_out:
            continue

        col = parse_rgb(item.get("color"), ivory)
        sub_col = parse_rgb(item.get("sub_color"), muted)
        x = int(item.get("x", 96))
        y = int(item.get("y", 800))

        if itype == "credit":
            draw_hairline(canvas, x, y, int(item.get("line_w", 68)), t, t_in, t_out, color_rgb=col)
            draw_cinematic_text(
                canvas, str(item.get("title", "")), x, y + 16,
                fonts.get("pop_m", int(item.get("size", 15))), col,
                t, t_in + 0.04, t_out, tracking=int(item.get("tracking", 4)), max_blur=6.0,
            )
            sub = str(item.get("subtitle", ""))
            if sub:
                draw_cinematic_text(
                    canvas, sub, x, y + 42,
                    fonts.get("pop_l", int(item.get("sub_size", 13))), sub_col,
                    t, t_in + 0.12, t_out, tracking=int(item.get("sub_tracking", 5)), max_blur=6.0,
                )
        elif itype == "pillar":
            eyebrow = str(item.get("eyebrow", ""))
            ey_offset = 0
            if eyebrow:
                draw_cinematic_text(
                    canvas, eyebrow, x, y,
                    fonts.get("pop_l", int(item.get("eyebrow_size", 13))), sub_col,
                    t, t_in, t_out, tracking=5, max_blur=5.0,
                )
                ey_offset = 24
            draw_hairline(
                canvas, x, y + ey_offset, int(item.get("line_w", 52)),
                t, t_in + 0.02, t_out, color_rgb=col,
            )
            draw_cinematic_text(
                canvas, str(item.get("text", "")), x, y + ey_offset + 12,
                fonts.get("gara_it", int(item.get("size", 60))), col,
                t, t_in + 0.06, t_out,
                align=str(item.get("align", "left")), max_blur=10.0,
            )
        elif itype == "accent":
            draw_cinematic_text(
                canvas, str(item.get("text", "")), x, y,
                fonts.get("gara_it", int(item.get("size", 66))), col,
                t, t_in, t_out,
                in_dur=0.36, out_dur=0.34,
                align=str(item.get("align", "center")), max_blur=11.0,
            )
        elif itype == "closing":
            cx = int(item.get("x", W // 2))
            draw_hairline(
                canvas, cx, y, int(item.get("line_w", 460)),
                t, t_in, t_out, color_rgb=col, center=True,
            )
            draw_cinematic_text(
                canvas, str(item.get("text", "")), cx, y + 17,
                fonts.get("pop_l", int(item.get("size", 15))), col,
                t, t_in + 0.07, t_out,
                tracking=int(item.get("tracking", 3)), align="center", max_blur=7.0,
            )

    return canvas.convert("RGB")


def build_cinema_audio_filter(sub_breaths: list[float]) -> str:
    """Mix ultra-subtle 52 Hz low-end cinema sub-breaths with base audio."""
    if not sub_breaths:
        return "[0:a]aresample=48000,aformat=channel_layouts=stereo[a_out]"
    filters: list[str] = []
    mix_labels = ["[0:a]"]
    for i, t0 in enumerate(sub_breaths):
        ms = max(0, int(round(float(t0) * 1000)))
        expr = "0.70*exp(-6.5*t)*sin(2*PI*52*t)"
        lbl = f"sub_{i}"
        filters.append(
            f"aevalsrc=exprs='{expr}|{expr}':c=stereo:s=48000:d=0.45,"
            f"lowpass=f=120,afade=t=in:st=0:d=0.04,afade=t=out:st=0.25:d=0.20,"
            f"volume=-17dB,adelay={ms}|{ms}[{lbl}]"
        )
        mix_labels.append(f"[{lbl}]")
    filters.append(
        f"{''.join(mix_labels)}amix=inputs={len(mix_labels)}:duration=first:normalize=0,"
        f"alimiter=limit=0.84,aresample=48000,aformat=channel_layouts=stereo[a_out]"
    )
    return ";\n".join(filters)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Composite dark-cinema editorial typography & film grade onto a clean base clip."
    )
    parser.add_argument("--input", required=True, help="Clean base MP4 rendered by render_podcast_clip.py.")
    parser.add_argument("--editorial-json", required=True, help="Editorial spec JSON path.")
    parser.add_argument("--output", required=True, help="Output MP4 path.")
    args = parser.parse_args()

    base_mp4 = Path(args.input).expanduser().resolve()
    if not base_mp4.exists():
        sys.exit(f"Error: input MP4 not found: {base_mp4}")
    spec_path = Path(args.editorial_json).expanduser().resolve()
    if not spec_path.exists():
        sys.exit(f"Error: editorial JSON not found: {spec_path}")
    spec = json.loads(spec_path.read_text(encoding="utf-8-sig"))

    out_mp4 = Path(args.output).expanduser().resolve()
    out_mp4.parent.mkdir(parents=True, exist_ok=True)

    grade = spec.get("grade", {})
    sat = float(grade.get("saturation", 0.74))
    con = float(grade.get("contrast", 1.08))
    bri = float(grade.get("brightness", -0.025))
    gam = float(grade.get("gamma", 0.96))
    grain = int(grade.get("grain", 3))
    vig_strength = float(spec.get("vignette_strength", 1.0))

    fonts = FontBank()
    vignette = build_window_vignette(vig_strength)
    win_mask = build_rounded_window_mask()

    with tempfile.TemporaryDirectory(prefix="cine_ed_") as tmp:
        tmp_dir = Path(tmp)
        sfx_script = tmp_dir / "audio.txt"
        sfx_script.write_text(build_cinema_audio_filter(spec.get("sub_breaths", [])), encoding="utf-8")

        noise_part = f",noise=alls={grain}:allf=t" if grain > 0 else ""
        dec_fc = (
            f"[0:v]crop={WIN_W}:{WIN_H}:{WIN_X}:{WIN_Y},"
            f"eq=saturation={sat:.3f}:contrast={con:.3f}:brightness={bri:.4f}:gamma={gam:.3f}"
            f"{noise_part}[graded];"
            f"[0:v][graded]overlay={WIN_X}:{WIN_Y},format=rgb24[v_dec]"
        )
        dec_cmd = [
            "ffmpeg", "-v", "error", "-i", str(base_mp4),
            "-filter_complex", dec_fc, "-map", "[v_dec]",
            "-f", "rawvideo", "-pix_fmt", "rgb24", "-",
        ]
        enc_cmd = [
            "ffmpeg", "-y", "-v", "error",
            "-i", str(base_mp4),
            "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", f"{FPS:.4f}", "-i", "-",
            "-/filter_complex", str(sfx_script),
            "-map", "1:v", "-map", "[a_out]",
            "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2",
            "-movflags", "+faststart", "-shortest", str(out_mp4),
        ]

        dec = subprocess.Popen(dec_cmd, stdout=subprocess.PIPE)
        enc = subprocess.Popen(enc_cmd, stdin=subprocess.PIPE)
        frame_bytes = W * H * 3
        frame_idx = 0

        try:
            assert dec.stdout is not None and enc.stdin is not None
            while True:
                buf = dec.stdout.read(frame_bytes)
                if len(buf) < frame_bytes:
                    break
                t = frame_idx / FPS
                img = Image.frombytes("RGB", (W, H), buf)
                out_img = apply_editorial_frame(img, t, spec, fonts, vignette, win_mask)
                enc.stdin.write(out_img.tobytes())
                frame_idx += 1
        finally:
            if dec.stdout:
                dec.stdout.close()
            if enc.stdin:
                enc.stdin.close()
            dec.wait()
            enc.wait()

        if dec.returncode != 0 or enc.returncode != 0:
            sys.exit(f"FFmpeg pipeline failed: dec={dec.returncode}, enc={enc.returncode}")

    print(f"Rendered cinematic editorial clip ({frame_idx} frames): {out_mp4}")


if __name__ == "__main__":
    main()
