#!/usr/bin/env python3
"""Generate deterministic tactile analog textures (cotton rag paper, 35mm grain, dust, B-roll grit/relief) for 980x1000."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path


def _find_py314() -> str | None:
    local = os.environ.get("LOCALAPPDATA", "")
    cand = Path(local) / "Programs" / "Python" / "Python314" / "python.exe"
    return str(cand) if cand.exists() else None


try:
    import numpy as np
    from PIL import Image, ImageDraw, ImageFilter
except ImportError:
    py314 = _find_py314()
    if py314 and Path(sys.executable).resolve() != Path(py314).resolve():
        sys.exit(subprocess.call([py314, *sys.argv]))
    sys.exit("Error: NumPy and Pillow (PIL) are required.")

WIN_W = 980
WIN_H = 1000
SKILL_ROOT = Path(__file__).resolve().parent.parent
TEX_DIR = SKILL_ROOT / "assets" / "textures"


def value_noise(rng: np.random.Generator, w: int, h: int, grid_w: int, grid_h: int) -> np.ndarray:
    small = rng.normal(0.0, 1.0, (grid_h, grid_w)).astype(np.float32)
    img = Image.fromarray(((small + 4.0) * 31.0).clip(0, 255).astype(np.uint8), mode="L")
    up = img.resize((w, h), Image.Resampling.BICUBIC)
    arr = (np.asarray(up, dtype=np.float32) / 31.0) - 4.0
    return arr


def build_light_editorial_paper(out_path: Path) -> None:
    """1060x1080 matte uncoated rag paper (#ECECE6) for 10fps +/-10px stepped boil."""
    rng = np.random.default_rng(101)
    w, h = 1060, 1080
    # Warm uncoated cotton rag base (#ECECE6)
    base = np.empty((h, w, 3), dtype=np.float32)
    base[:, :, 0] = 236.0
    base[:, :, 1] = 236.0
    base[:, :, 2] = 230.0

    # 3-octave pulp mottling + subtle fold shadow
    n1 = value_noise(rng, w, h, 12, 12)
    n2 = value_noise(rng, w, h, 36, 36)
    n3 = value_noise(rng, w, h, 110, 110)
    pulp = 0.55 * n1 + 0.30 * n2 + 0.15 * n3
    base += (pulp * 4.2)[:, :, None]

    # Off-axis organic paper fold ridge
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    ridge_d = (0.34 * xx + 0.94 * yy) / h - 0.58 + 0.04 * value_noise(rng, w, h, 8, 8)
    fold = np.exp(-((ridge_d * 18.0) ** 2)) * np.sign(ridge_d)
    base -= (fold * 5.0)[:, :, None]

    # Fine paper tooth grain (warmer R/G)
    tooth = rng.normal(0.0, 2.7, (h, w, 1)).astype(np.float32)
    base[:, :, 0] += tooth[:, :, 0] * 1.05
    base[:, :, 1] += tooth[:, :, 0] * 1.00
    base[:, :, 2] += tooth[:, :, 0] * 0.92

    # Soft corner vignette
    r = np.sqrt(((xx - w * 0.5) / (w * 0.58)) ** 2 + ((yy - h * 0.48) / (h * 0.58)) ** 2)
    vig = np.clip((r - 0.70) / 0.55, 0.0, 1.0) ** 1.6 * 12.0
    base -= vig[:, :, None]

    img = Image.fromarray(np.clip(base, 0, 255).astype(np.uint8), mode="RGB")
    # 1,800 subtle rag fibers
    ov = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov, "RGBA")
    for _ in range(1800):
        x0 = float(rng.uniform(0, w))
        y0 = float(rng.uniform(0, h))
        ang = float(rng.uniform(0, np.pi * 2))
        length = float(rng.uniform(6, 20))
        x1 = x0 + np.cos(ang) * length
        y1 = y0 + np.sin(ang) * length
        dark = bool(rng.integers(0, 2))
        col = (196, 191, 180, int(rng.integers(10, 22))) if dark else (248, 247, 243, int(rng.integers(10, 20)))
        d.line([(x0, y0), (x1, y1)], fill=col, width=1)
    ov = ov.filter(ImageFilter.GaussianBlur(radius=0.5))
    img_rgba = img.convert("RGBA")
    img_rgba.alpha_composite(ov)
    img_rgba.convert("RGB").save(out_path, quality=93, optimize=True)


def build_dark_charcoal_paper(out_path: Path) -> None:
    """1060x1080 matte charcoal card stock (#0D0E12) with dampened weave & mineral flecks."""
    rng = np.random.default_rng(202)
    w, h = 1060, 1080
    base = np.empty((h, w, 3), dtype=np.float32)
    base[:, :, 0] = 14.0
    base[:, :, 1] = 15.0
    base[:, :, 2] = 20.0

    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    weave = (np.sin(xx * np.pi / 2.2) * 0.5 + np.sin(yy * np.pi / 2.2) * 0.5) * 1.4
    pulp = 0.6 * value_noise(rng, w, h, 24, 24) + 0.4 * value_noise(rng, w, h, 84, 84)
    grain = rng.normal(0.0, 2.8, (h, w)).astype(np.float32)
    r = np.sqrt(((xx - w * 0.5) / (w * 0.55)) ** 2 + ((yy - h * 0.44) / (h * 0.55)) ** 2)
    center_lift = np.clip(1.0 - r, 0.0, 1.0) ** 1.8 * 6.0

    delta = weave + pulp * 2.5 + grain + center_lift
    base += delta[:, :, None]
    img = Image.fromarray(np.clip(base, 6, 48).astype(np.uint8), mode="RGB")

    ov = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov, "RGBA")
    for _ in range(900):
        px = float(rng.uniform(0, w))
        py = float(rng.uniform(0, h))
        sz = float(rng.uniform(0.7, 1.7))
        a = int(rng.integers(8, 20))
        d.ellipse((px - sz, py - sz, px + sz, py + sz), fill=(42, 45, 54, a))
    img_rgba = img.convert("RGBA")
    img_rgba.alpha_composite(ov)
    img_rgba.convert("RGB").save(out_path, quality=92, optimize=True)


def build_film_grain_pack(tex_dir: Path) -> None:
    """6 frames of neutral 128-centered clumped 35mm emulsion grain (980x1000)."""
    for idx in range(6):
        rng = np.random.default_rng(300 + idx)
        fine = rng.normal(0.0, 12.0, (WIN_H, WIN_W)).astype(np.float32)
        clump_small = rng.normal(0.0, 16.0, (WIN_H // 2, WIN_W // 2)).astype(np.float32)
        clump_img = Image.fromarray(np.clip(clump_small + 128.0, 0, 255).astype(np.uint8), mode="L")
        clump = np.asarray(clump_img.resize((WIN_W, WIN_H), Image.Resampling.BICUBIC), dtype=np.float32) - 128.0
        luma = 0.70 * fine + 0.30 * clump

        # 85% monochrome + 15% subtle organic chroma clouding
        c_r = rng.normal(0.0, 4.5, (WIN_H // 2, WIN_W // 2)).astype(np.float32)
        c_b = rng.normal(0.0, 4.5, (WIN_H // 2, WIN_W // 2)).astype(np.float32)
        c_r_up = np.asarray(Image.fromarray(np.clip(c_r + 128, 0, 255).astype(np.uint8), mode="L").resize((WIN_W, WIN_H), Image.Resampling.BILINEAR), dtype=np.float32) - 128.0
        c_b_up = np.asarray(Image.fromarray(np.clip(c_b + 128, 0, 255).astype(np.uint8), mode="L").resize((WIN_W, WIN_H), Image.Resampling.BILINEAR), dtype=np.float32) - 128.0

        arr = np.empty((WIN_H, WIN_W, 3), dtype=np.float32)
        arr[:, :, 0] = 128.0 + luma + c_r_up * 0.45
        arr[:, :, 1] = 128.0 + luma
        arr[:, :, 2] = 128.0 + luma + c_b_up * 0.45

        img = Image.fromarray(np.clip(arr, 32, 224).astype(np.uint8), mode="RGB")
        img = img.filter(ImageFilter.GaussianBlur(radius=0.45))
        img.save(tex_dir / f"film_grain_35mm_{idx + 1:02d}.jpg", quality=90, optimize=True)


def build_film_dust_pack(tex_dir: Path) -> None:
    """6 frames of sparse perimeter-biased 35mm dust specks, hairs, and faint edge emulsion lines on black."""
    for idx in range(6):
        rng = np.random.default_rng(400 + idx)
        img = Image.new("RGB", (WIN_W, WIN_H), (0, 0, 0))
        d = ImageDraw.Draw(img)

        # 18-24 micro-dust motes weighted toward frame perimeter (keep center face clear)
        n_dust = int(rng.integers(18, 25))
        for k in range(n_dust):
            if k < int(n_dust * 0.72):
                ang = float(rng.uniform(0, 2 * np.pi))
                rad = float(rng.uniform(0.48, 0.96))
                x = WIN_W * 0.5 + np.cos(ang) * WIN_W * 0.48 * rad
                y = WIN_H * 0.5 + np.sin(ang) * WIN_H * 0.48 * rad
            else:
                x = float(rng.uniform(40, WIN_W - 40))
                y = float(rng.uniform(40, WIN_H - 40))
            lum = int(rng.integers(75, 195))
            sz = float(rng.uniform(0.6, 1.8))
            col = (lum, int(lum * 0.98), int(lum * 0.93))
            d.ellipse((x - sz, y - sz, x + sz, y + sz), fill=col)

        # 1-2 delicate edge-biased film hairs
        for _ in range(int(rng.integers(1, 3))):
            edge_left = bool(rng.integers(0, 2))
            hx = float(rng.uniform(25, 220) if edge_left else rng.uniform(WIN_W - 220, WIN_W - 25))
            hy = float(rng.uniform(80, WIN_H - 80))
            pts = [(hx, hy)]
            ang = float(rng.uniform(0, 2 * np.pi))
            for _ in range(int(rng.integers(4, 8))):
                ang += float(rng.uniform(-0.65, 0.65))
                hx += np.cos(ang) * float(rng.uniform(2.5, 4.5))
                hy += np.sin(ang) * float(rng.uniform(2.5, 4.5))
                pts.append((hx, hy))
            lum = int(rng.integers(65, 130))
            d.line(pts, fill=(lum, lum, int(lum * 0.94)), width=1)

        # Occasional broken vertical emulsion scratch strictly near outer left/right edges
        if idx in (1, 4):
            sx = float(rng.uniform(35, 175) if idx == 1 else rng.uniform(WIN_W - 175, WIN_W - 35))
            sy0 = float(rng.uniform(120, 420))
            sy1 = sy0 + float(rng.uniform(90, 175))
            lum = int(rng.integers(55, 95))
            for seg_y in np.arange(sy0, sy1, 24.0):
                if rng.random() > 0.25:
                    d.line([(sx, seg_y), (sx + float(rng.uniform(-0.5, 0.5)), min(sy1, seg_y + 18.0))], fill=(lum, lum, lum), width=1)

        img = img.filter(ImageFilter.GaussianBlur(radius=0.45))
        img.save(tex_dir / f"film_dust_scratches_{idx + 1:02d}.png", optimize=True)


def build_broll_paper_wraps(tex_dir: Path) -> None:
    """4 frames each of crumpled paper grit (multiply) & 128-centered paper relief (soft_light)."""
    yy, xx = np.mgrid[0:WIN_H, 0:WIN_W].astype(np.float32)
    # 45-degree faint editorial halftone dot pattern
    u45 = (xx + yy) * 0.7071
    v45 = (xx - yy) * 0.7071
    halftone = (np.sin(u45 * 2 * np.pi / 4.8) * np.sin(v45 * 2 * np.pi / 4.8)) * 4.5

    for idx in range(4):
        rng = np.random.default_rng(500 + idx)
        # Warped coordinates for organic Voronoi creases
        wx = xx + value_noise(rng, WIN_W, WIN_H, 16, 16) * 26.0
        wy = yy + value_noise(rng, WIN_W, WIN_H, 16, 16) * 26.0
        seeds_x = rng.uniform(0, WIN_W, 24).astype(np.float32)
        seeds_y = rng.uniform(0, WIN_H, 24).astype(np.float32)

        # Subsampled 1/4-res Voronoi distance-difference ridge map -> crisp bicubic upsample (fast!)
        sw, sh = WIN_W // 4, WIN_H // 4
        swx = wx[::4, ::4]
        swy = wy[::4, ::4]
        d1 = np.full((sh, sw), 1e9, dtype=np.float32)
        d2 = np.full((sh, sw), 1e9, dtype=np.float32)
        for sx, sy in zip(seeds_x, seeds_y):
            dist = np.sqrt((swx - sx) ** 2 + (swy - sy) ** 2)
            mask1 = dist < d1
            d2 = np.where(mask1, d1, np.minimum(d2, dist))
            d1 = np.where(mask1, dist, d1)
        ridge_sm = np.exp(-((d2 - d1) / 11.0))  # 1 at crease edge, 0 inside facet
        ridge = np.asarray(
            Image.fromarray(np.clip(ridge_sm * 255.0, 0, 255).astype(np.uint8), mode="L").resize((WIN_W, WIN_H), Image.Resampling.BICUBIC),
            dtype=np.float32,
        ) / 255.0

        tooth = rng.normal(0.0, 6.5, (WIN_H, WIN_W)).astype(np.float32)
        pulp = value_noise(rng, WIN_W, WIN_H, 32, 32) * 8.0

        # 1) Grit for multiply blend (180..252 range, warm paper tint)
        grit_l = np.clip(242.0 - ridge * 46.0 + tooth + pulp + halftone, 175, 254)
        grit = np.stack([grit_l, grit_l * 0.992, grit_l * 0.968], axis=-1)
        Image.fromarray(np.clip(grit, 0, 255).astype(np.uint8), mode="RGB").save(
            tex_dir / f"broll_paper_grit_{idx + 1:02d}.jpg", quality=90, optimize=True
        )

        # 2) Relief for 128-centered soft_light blend over dark B-roll (92..164 range)
        relief_l = np.clip(128.0 + (ridge - 0.30) * 34.0 + tooth * 0.9 + pulp + halftone * 1.1, 86, 170)
        relief = np.stack([relief_l, relief_l, relief_l * 0.99], axis=-1)
        Image.fromarray(np.clip(relief, 0, 255).astype(np.uint8), mode="RGB").save(
            tex_dir / f"broll_paper_relief_{idx + 1:02d}.jpg", quality=90, optimize=True
        )


def generate_all(tex_dir: Path = TEX_DIR) -> Path:
    tex_dir.mkdir(parents=True, exist_ok=True)
    build_light_editorial_paper(tex_dir / "paper_editorial_light.jpg")
    build_dark_charcoal_paper(tex_dir / "paper_charcoal_dark.jpg")
    build_film_grain_pack(tex_dir)
    build_film_dust_pack(tex_dir)
    build_broll_paper_wraps(tex_dir)
    return tex_dir


if __name__ == "__main__":
    out = generate_all()
    files = sorted(out.iterdir())
    tot_kb = sum(f.stat().st_size for f in files if f.is_file()) / 1024.0
    print(f"Generated {len(files)} textures in {out} ({tot_kb:.1f} KB total)")
