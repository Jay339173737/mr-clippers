#!/usr/bin/env python3
"""Generate 1080x1920 vertical 'Topic + Face' podcast thumbnails from real or portrait frames."""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
import textwrap
from pathlib import Path

from brand_profiles import resolve_brand

SKILL_ROOT = Path(__file__).resolve().parent.parent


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

CANVAS_W = 1080
CANVAS_H = 1920
_LOCAL_APPDATA = Path(os.environ.get("LOCALAPPDATA", r"C:\Users\jayro\AppData\Local"))
DEFAULT_FONT = str(_LOCAL_APPDATA / "Microsoft" / "Windows" / "Fonts" / "Poppins-ExtraBold.ttf")
FALLBACK_FONTS = [
    str(Path(__file__).resolve().parent.parent / "assets" / "fonts" / "TikTokSans-SemiBold.ttf"),
    r"C:\Windows\Fonts\segoeuib.ttf",
    r"C:\Windows\Fonts\arialbd.ttf",
]


def clamp(v: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return lo if v < lo else (hi if v > hi else v)


def resolve_font(font_arg: str) -> Path:
    """Return requested font or a verified bold fallback."""
    candidates = [Path(font_arg)] + [Path(f) for f in FALLBACK_FONTS]
    for cand in candidates:
        if cand.exists():
            return cand
    sys.exit("Error: no usable TTF font found.")


def format_topic(raw_topic: str, keep_case: bool) -> list[str]:
    """Split topic into 1-2 crisp lines."""
    text = raw_topic.replace("\\n", "\n").strip()
    if not keep_case:
        text = text.lower()
    if "\n" in text:
        lines = [ln.strip() for ln in text.splitlines() if ln.strip()][:2]
    else:
        wrapped = textwrap.wrap(text, width=14)
        lines = wrapped[:2] if len(wrapped) <= 2 else [wrapped[0], " ".join(wrapped[1:])]
    if not lines:
        sys.exit("Error: --topic cannot be empty.")
    return lines


def pick_fontsize(lines: list[str]) -> int:
    """Choose bold headline font size fitting safely within x=112..985."""
    longest = max(len(ln) for ln in lines)
    if longest <= 10:
        return 138
    if longest <= 13:
        return 124
    if longest <= 16:
        return 110
    return 96


def compose_base_canvas(
    img: Image.Image, crop_x: float, frame_height: int
) -> tuple[Image.Image, int]:
    """Place landscape 16:9 frame into lower portrait canvas or cover-crop portrait input.

    Returns (RGB 1080x1920 image, top_y_of_frame).
    """
    iw, ih = img.size
    if iw > ih:
        fh = max(900, min(CANVAS_H, int(frame_height)))
        scaled_w = max(CANVAS_W, int(round(iw * (fh / ih))))
        resized = img.resize((scaled_w, fh), Image.Resampling.LANCZOS)
        cx = clamp(crop_x, 0.0, 1.0) * scaled_w
        x0 = int(round(max(0.0, min(float(scaled_w - CANVAS_W), cx - CANVAS_W / 2.0))))
        cropped = resized.crop((x0, 0, x0 + CANVAS_W, fh))
        canvas = Image.new("RGB", (CANVAS_W, CANVAS_H), (0, 0, 0))
        top_y = CANVAS_H - fh
        canvas.paste(cropped, (0, top_y))
        return canvas, top_y

    scale = max(CANVAS_W / iw, CANVAS_H / ih)
    sw = max(CANVAS_W, int(round(iw * scale)))
    sh = max(CANVAS_H, int(round(ih * scale)))
    resized = img.resize((sw, sh), Image.Resampling.LANCZOS)
    cx = clamp(crop_x, 0.0, 1.0) * sw
    x0 = int(round(max(0.0, min(float(sw - CANVAS_W), cx - CANVAS_W / 2.0))))
    y0 = max(0, (sh - CANVAS_H) // 2)
    return resized.crop((x0, y0, x0 + CANVAS_W, y0 + CANVAS_H)), 0


def apply_bw_emerald_red_grade(canvas: Image.Image, frame_top_y: int) -> Image.Image:
    """Apply crisp Leica monochrome + deep emerald glow + vertical neon red right rim light."""
    gray = canvas.convert("L").filter(ImageFilter.UnsharpMask(radius=1.6, percent=55, threshold=3))
    luma = np.asarray(gray, dtype=np.float32) / 255.0

    # Smooth editorial S-curve keeping facial midtones and catchlights crisp
    xp = np.array([0.0, 0.16, 0.48, 0.80, 1.0], dtype=np.float32)
    fp = np.array([0.0, 0.06, 0.46, 0.90, 1.0], dtype=np.float32)
    toned = np.interp(luma, xp, fp)
    rgb = np.repeat(toned[:, :, None], 3, axis=2)

    yy, xx = np.mgrid[0:CANVAS_H, 0:CANVAS_W].astype(np.float32)
    glow_top = max(float(frame_top_y) + 40.0, 620.0)
    y_gate = np.clip((yy - glow_top) / 220.0, 0.0, 1.0)

    # 1. Deep emerald-teal atmospheric glow behind speaker (keeps face/hair clean B&W)
    d_em = np.sqrt(((xx - 120.0) / 500.0) ** 2 + ((yy - 1180.0) / 460.0) ** 2)
    em_radial = np.clip(1.0 - d_em, 0.0, 1.0) ** 1.75
    em_mask = em_radial * y_gate * (1.0 - 0.72 * toned) * 0.65
    em_col = np.array([6.0 / 255.0, 128.0 / 255.0, 96.0 / 255.0], dtype=np.float32)
    rgb = 1.0 - (1.0 - rgb) * (1.0 - em_mask[:, :, None] * em_col[None, None, :])

    # 2. Vertical neon red studio tube on far right edge + crimson spill
    tube_vert = np.clip((yy - 660.0) / 140.0, 0.0, 1.0) * np.clip((1880.0 - yy) / 120.0, 0.0, 1.0)
    spill = np.exp(-((CANVAS_W - 1.0 - xx) / 95.0) ** 2) * tube_vert * 0.48
    core_wide = np.exp(-((CANVAS_W - 1.0 - xx) / 20.0) ** 2) * tube_vert * 0.92
    core_hot = np.exp(-((CANVAS_W - 1.0 - xx) / 6.5) ** 2) * tube_vert * 0.95

    red_spill_col = np.array([239.0 / 255.0, 48.0 / 255.0, 48.0 / 255.0], dtype=np.float32)
    red_core_col = np.array([1.0, 210.0 / 255.0, 210.0 / 255.0], dtype=np.float32)
    rgb = 1.0 - (1.0 - rgb) * (1.0 - (spill[:, :, None] + core_wide[:, :, None] * 0.65) * red_spill_col)
    rgb = np.clip(rgb + core_hot[:, :, None] * red_core_col * 0.78, 0.0, 1.0)

    # 3. Subtle bottom/left edge vignette for depth
    vx = (xx - CANVAS_W * 0.52) / (CANVAS_W * 0.56)
    vy = (yy - CANVAS_H * 0.58) / (CANVAS_H * 0.52)
    vr = np.sqrt(vx * vx + vy * vy)
    vig = 1.0 - np.clip((vr - 0.72) / 0.55, 0.0, 1.0) ** 1.8 * 0.28
    rgb = np.clip(rgb * vig[:, :, None], 0.0, 1.0)

    return Image.fromarray((rgb * 255.0).round().astype(np.uint8), "RGB")


def apply_bw_crimson_editorial_grade(canvas: Image.Image, frame_top_y: int) -> Image.Image:
    """Apply high-contrast Leica monochrome + deep crimson glow + crimson right rim light."""
    gray = canvas.convert("L").filter(ImageFilter.UnsharpMask(radius=1.6, percent=55, threshold=3))
    luma = np.asarray(gray, dtype=np.float32) / 255.0

    xp = np.array([0.0, 0.16, 0.48, 0.80, 1.0], dtype=np.float32)
    fp = np.array([0.0, 0.06, 0.46, 0.90, 1.0], dtype=np.float32)
    toned = np.interp(luma, xp, fp)
    rgb = np.repeat(toned[:, :, None], 3, axis=2)

    yy, xx = np.mgrid[0:CANVAS_H, 0:CANVAS_W].astype(np.float32)
    glow_top = max(float(frame_top_y) + 40.0, 620.0)
    y_gate = np.clip((yy - glow_top) / 220.0, 0.0, 1.0)

    # 1. Deep studio crimson atmospheric glow behind speaker
    d_cr = np.sqrt(((xx - 120.0) / 500.0) ** 2 + ((yy - 1180.0) / 460.0) ** 2)
    cr_radial = np.clip(1.0 - d_cr, 0.0, 1.0) ** 1.75
    cr_mask = cr_radial * y_gate * (1.0 - 0.72 * toned) * 0.72
    cr_col = np.array([153.0 / 255.0, 15.0 / 255.0, 23.0 / 255.0], dtype=np.float32)
    rgb = 1.0 - (1.0 - rgb) * (1.0 - cr_mask[:, :, None] * cr_col[None, None, :])

    # 2. Vertical vibrant crimson studio rim light on right edge
    tube_vert = np.clip((yy - 660.0) / 140.0, 0.0, 1.0) * np.clip((1880.0 - yy) / 120.0, 0.0, 1.0)
    spill = np.exp(-((CANVAS_W - 1.0 - xx) / 95.0) ** 2) * tube_vert * 0.52
    core_wide = np.exp(-((CANVAS_W - 1.0 - xx) / 20.0) ** 2) * tube_vert * 0.92
    core_hot = np.exp(-((CANVAS_W - 1.0 - xx) / 6.5) ** 2) * tube_vert * 0.95

    red_spill_col = np.array([229.0 / 255.0, 25.0 / 255.0, 35.0 / 255.0], dtype=np.float32)
    red_core_col = np.array([1.0, 200.0 / 255.0, 204.0 / 255.0], dtype=np.float32)
    rgb = 1.0 - (1.0 - rgb) * (1.0 - (spill[:, :, None] + core_wide[:, :, None] * 0.65) * red_spill_col)
    rgb = np.clip(rgb + core_hot[:, :, None] * red_core_col * 0.76, 0.0, 1.0)

    # 3. Subtle bottom/left edge vignette for depth
    vx = (xx - CANVAS_W * 0.52) / (CANVAS_W * 0.56)
    vy = (yy - CANVAS_H * 0.58) / (CANVAS_H * 0.52)
    vr = np.sqrt(vx * vx + vy * vy)
    vig = 1.0 - np.clip((vr - 0.72) / 0.55, 0.0, 1.0) ** 1.8 * 0.28
    rgb = np.clip(rgb * vig[:, :, None], 0.0, 1.0)

    return Image.fromarray((rgb * 255.0).round().astype(np.uint8), "RGB")


def apply_color_moody_grade(canvas: Image.Image) -> Image.Image:
    """Apply moody editorial contrast preserving real studio colors."""
    arr = np.asarray(canvas, dtype=np.float32) / 255.0
    arr = np.clip((arr - 0.5) * 1.12 + 0.485, 0.0, 1.0)
    return Image.fromarray((arr * 255.0).round().astype(np.uint8), "RGB")


def apply_top_black_fade(
    canvas: Image.Image, frame_top_y: int, top_fade_end: int
) -> Image.Image:
    """Smoothstep fade to pure #000000 across top region so no seam shows at frame_top_y."""
    arr = np.asarray(canvas, dtype=np.float32)
    fade_end = max(frame_top_y + 180, int(top_fade_end))
    fade_start = max(frame_top_y, min(540 if frame_top_y == 0 else frame_top_y, fade_end - 260))
    if frame_top_y == 0:
        fade_start = min(460, max(0, fade_end - 260))

    yy = np.arange(CANVAS_H, dtype=np.float32)[:, None]
    u = np.clip((yy - float(fade_start)) / max(1.0, float(fade_end - fade_start)), 0.0, 1.0)
    keep = (3.0 * u * u - 2.0 * u * u * u)[:, :, None]
    out = np.clip(arr * keep, 0.0, 255.0).astype(np.uint8)
    return Image.fromarray(out, "RGB")


def draw_topic_headline(
    canvas: Image.Image,
    lines: list[str],
    font_path: Path,
    fsize: int,
    text_y: int,
    blend: str,
) -> Image.Image:
    """Draw 1-2 lines of bold topic text using RGB difference invert or soft-shadow white."""
    font = ImageFont.truetype(str(font_path), int(fsize))
    line_step = int(round(fsize * 1.12))

    if blend == "invert":
        mask = Image.new("RGB", (CANVAS_W, CANVAS_H), (0, 0, 0))
        mdraw = ImageDraw.Draw(mask)
        for idx, line in enumerate(lines):
            mdraw.text((112, int(text_y) + idx * line_step), line, font=font, fill=(255, 255, 255))
        bg_arr = np.asarray(canvas, dtype=np.int16)
        mk_arr = np.asarray(mask, dtype=np.int16)
        diff = np.abs(bg_arr - mk_arr).clip(0, 255).astype(np.uint8)
        return Image.fromarray(diff, "RGB")

    rgba = canvas.convert("RGBA")
    overlay = Image.new("RGBA", (CANVAS_W, CANVAS_H), (0, 0, 0, 0))
    odraw = ImageDraw.Draw(overlay)
    for idx, line in enumerate(lines):
        ly = int(text_y) + idx * line_step
        odraw.text((112, ly + 4), line, font=font, fill=(0, 0, 0, 95))
    overlay = overlay.filter(ImageFilter.GaussianBlur(radius=4))
    tdraw = ImageDraw.Draw(overlay)
    for idx, line in enumerate(lines):
        ly = int(text_y) + idx * line_step
        tdraw.text((112, ly), line, font=font, fill=(255, 255, 255, 244))
    return Image.alpha_composite(rgba, overlay).convert("RGB")


def draw_crimson_editorial_overlay(
    canvas: Image.Image,
    lines: list[str],
    font_path: Path,
    fsize: int,
    text_y: int,
) -> Image.Image:
    """Draw crimson corner crop marks, accent bar, and white/crimson 2-line layout headline."""
    font = ImageFont.truetype(str(font_path), int(fsize))
    line_step = int(round(fsize * 1.12))

    rgba = canvas.convert("RGBA")
    overlay = Image.new("RGBA", (CANVAS_W, CANVAS_H), (0, 0, 0, 0))
    odraw = ImageDraw.Draw(overlay)

    # Soft drop shadow behind headline
    for idx, line in enumerate(lines):
        ly = int(text_y) + idx * line_step
        odraw.text((112, ly + 5), line, font=font, fill=(0, 0, 0, 130))
    overlay = overlay.filter(ImageFilter.GaussianBlur(radius=4))

    tdraw = ImageDraw.Draw(overlay)
    crimson = (229, 25, 35, 255)
    crisp_white = (245, 245, 247, 255)

    # Four crimson artboard crop-mark corner brackets (6px thick, 48px arms)
    t = 6
    arm = 48
    # Top-left (48, 48)
    tdraw.rectangle([48, 48, 48 + arm, 48 + t], fill=crimson)
    tdraw.rectangle([48, 48, 48 + t, 48 + arm], fill=crimson)
    # Top-right (1032, 48)
    tdraw.rectangle([1032 - arm, 48, 1032, 48 + t], fill=crimson)
    tdraw.rectangle([1032 - t, 48, 1032, 48 + arm], fill=crimson)
    # Bottom-left (48, 1872)
    tdraw.rectangle([48, 1872 - t, 48 + arm, 1872], fill=crimson)
    tdraw.rectangle([48, 1872 - arm, 48 + t, 1872], fill=crimson)
    # Bottom-right (1032, 1872)
    tdraw.rectangle([1032 - arm, 1872 - t, 1032, 1872], fill=crimson)
    tdraw.rectangle([1032 - t, 1872 - arm, 1032, 1872], fill=crimson)

    # Crimson editorial accent bar above headline
    bar_y = max(72, int(text_y) - 26)
    tdraw.rectangle([112, bar_y, 112 + 88, bar_y + 6], fill=crimson)

    # Line 1 in crisp white, Line 2 in vibrant crimson
    for idx, line in enumerate(lines):
        ly = int(text_y) + idx * line_step
        col = crisp_white if idx == 0 else crimson
        tdraw.text((112, ly), line, font=font, fill=col)

    return Image.alpha_composite(rgba, overlay).convert("RGB")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Render a 1080x1920 Topic + Face vertical podcast thumbnail."
    )
    parser.add_argument(
        "--brand",
        default=None,
        help="Brand profile ID from local_brand.json (sets default thumbnail grade).",
    )
    parser.add_argument("--portrait", required=True, help="Input frame or portrait image path.")
    parser.add_argument("--topic", required=True, help="1-2 line topic text (use \\n for break).")
    parser.add_argument("--output", required=True, help="Output PNG/JPG thumbnail path.")
    parser.add_argument("--font", default=DEFAULT_FONT, help="Headline TTF font path.")
    parser.add_argument(
        "--keep-case",
        action="store_true",
        help="Preserve original casing instead of auto-lowercasing topic text.",
    )
    parser.add_argument(
        "--grade-bw",
        action="store_true",
        help="Apply offline high-contrast B&W + emerald/red rim grade (alias for --grade-mode bw_emerald_red).",
    )
    parser.add_argument(
        "--grade-mode",
        choices=["none", "bw_emerald_red", "bw_crimson_editorial", "color_moody"],
        default=None,
        help="Thumbnail color grade preset. Defaults to the selected brand's thumbnail_grade or 'none'.",
    )
    parser.add_argument(
        "--crop-x",
        type=float,
        default=0.50,
        help="Normalized horizontal focal center (0.0-1.0) for 16:9 frames. Default: 0.50.",
    )
    parser.add_argument(
        "--frame-height",
        type=int,
        default=1340,
        help="Scaled height when placing 16:9 frame into lower 1080x1920 area. Default: 1340.",
    )
    parser.add_argument(
        "--text-y",
        type=int,
        default=490,
        help="Top Y coordinate of line 1 on 1080x1920 canvas. Default: 490.",
    )
    parser.add_argument(
        "--top-fade-end",
        type=int,
        default=840,
        help="Bottom Y coordinate where top pure-black fade reaches 0 alpha. Default: 840.",
    )
    parser.add_argument(
        "--blend",
        choices=["invert", "normal"],
        default="invert",
        help="Headline blend mode. 'invert' applies RGB difference blend over portrait. Default: invert.",
    )
    args = parser.parse_args()

    portrait_path = Path(args.portrait).expanduser().resolve()
    if not portrait_path.exists():
        sys.exit(f"Error: portrait image not found: {portrait_path}")

    out_path = Path(args.output).expanduser().resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    font_path = resolve_font(args.font)

    lines = format_topic(args.topic, args.keep_case)
    fsize = pick_fontsize(lines)

    src_img = Image.open(portrait_path).convert("RGB")
    canvas, frame_top_y = compose_base_canvas(src_img, args.crop_x, args.frame_height)

    if args.grade_bw:
        grade_mode = "bw_emerald_red"
    elif args.grade_mode is not None:
        grade_mode = args.grade_mode
    elif args.brand:
        try:
            brand = resolve_brand(SKILL_ROOT, args.brand)
        except ValueError as exc:
            sys.exit(f"Error: {exc}")
        grade_mode = brand["thumbnail_grade"]
    else:
        grade_mode = "none"

    if grade_mode == "bw_emerald_red":
        canvas = apply_bw_emerald_red_grade(canvas, frame_top_y)
    elif grade_mode == "bw_crimson_editorial":
        canvas = apply_bw_crimson_editorial_grade(canvas, frame_top_y)
    elif grade_mode == "color_moody":
        canvas = apply_color_moody_grade(canvas)

    canvas = apply_top_black_fade(canvas, frame_top_y, args.top_fade_end)
    if grade_mode == "bw_crimson_editorial":
        canvas = draw_crimson_editorial_overlay(canvas, lines, font_path, fsize, args.text_y)
    else:
        canvas = draw_topic_headline(canvas, lines, font_path, fsize, args.text_y, args.blend)
    canvas.save(out_path, quality=95)
    print(f"Rendered thumbnail: {out_path} ({CANVAS_W}x{CANVAS_H}, grade={grade_mode})")


if __name__ == "__main__":
    main()
