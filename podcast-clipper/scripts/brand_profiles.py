#!/usr/bin/env python3
"""Load and resolve gitignored multi-brand profiles for youtube-podcast-clipper."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def load_brand_config(skill_root: Path) -> dict[str, Any]:
    """Read local_brand.json from skill_root safely, returning {} if absent or invalid."""
    cfg_path = skill_root / "local_brand.json"
    if not cfg_path.exists():
        return {}
    try:
        data = json.loads(cfg_path.read_text(encoding="utf-8-sig"))
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def _normalize_entry(brand_id: str, raw: dict[str, Any], skill_root: Path) -> dict[str, Any]:
    """Normalize a raw brand profile dict and resolve relative asset paths."""
    avatar = str(raw.get("avatar") or "").strip()
    badge = str(raw.get("badge") or "").strip()
    if avatar:
        ap = Path(avatar)
        if not ap.is_absolute():
            avatar = str((skill_root / ap).resolve())
    if badge and badge.lower() not in {"none", "crimson_anchor", "gold_bar", "x_verified_blue", "bw_verified"}:
        bp = Path(badge)
        if not bp.is_absolute():
            badge = str((skill_root / bp).resolve())

    return {
        "id": brand_id,
        "name": str(raw.get("name") or brand_id),
        "display_name": str(raw.get("display_name") or raw.get("handle") or brand_id),
        "handle": str(raw.get("handle") or "@YourChannel"),
        "template": str(raw.get("template") or "dark_cinema"),
        "avatar": avatar,
        "badge": badge,
        "canvas_color": str(raw.get("canvas_color") or "#000000"),
        "accent_color": str(raw.get("accent_color") or "#F5B82E"),
        "hashtag_color": str(raw.get("hashtag_color") or "#72AEDB"),
        "caption_accent_color": str(raw.get("caption_accent_color") or "#FFE81F"),
        "hook_style": str(raw.get("hook_style") or "clean"),
        "caption_style": str(raw.get("caption_style") or "default"),
        "thumbnail_grade": str(raw.get("thumbnail_grade") or "bw_emerald_red"),
        "output_subdir": str(raw.get("output_subdir") or ""),
    }


def list_brands(skill_root: Path) -> list[dict[str, Any]]:
    """Return normalized metadata for all configured brands in local_brand.json."""
    cfg = load_brand_config(skill_root)
    brands_map = cfg.get("brands")
    if isinstance(brands_map, dict) and brands_map:
        out: list[dict[str, Any]] = []
        for key, val in brands_map.items():
            if isinstance(val, dict):
                entry = _normalize_entry(str(key), val, skill_root)
                out.append(
                    {
                        "id": entry["id"],
                        "name": entry["name"],
                        "handle": entry["handle"],
                        "template": entry["template"],
                        "thumbnail_grade": entry["thumbnail_grade"],
                        "output_subdir": entry["output_subdir"],
                    }
                )
        if out:
            return out

    fallback_handle = str(cfg.get("handle") or "@YourChannel")
    return [
        {
            "id": "legacy",
            "name": "Default Brand",
            "handle": fallback_handle,
            "template": "dark_cinema",
            "thumbnail_grade": "bw_emerald_red",
            "output_subdir": "",
        }
    ]


def resolve_brand(skill_root: Path, brand_id: str | None = None) -> dict[str, Any]:
    """Resolve a brand profile by key, name, or handle; defaults cleanly to legacy."""
    cfg = load_brand_config(skill_root)
    brands_map = cfg.get("brands")

    if isinstance(brands_map, dict) and brands_map:
        if brand_id:
            needle = brand_id.strip().lower()
            needle_clean = needle.lstrip("@")
            for key, val in brands_map.items():
                if not isinstance(val, dict):
                    continue
                key_l = str(key).strip().lower()
                name_l = str(val.get("name") or "").strip().lower()
                handle_l = str(val.get("handle") or "").strip().lower().lstrip("@")
                if needle == key_l or needle == name_l or needle_clean == handle_l:
                    return _normalize_entry(str(key), val, skill_root)
            available = ", ".join(str(k) for k in brands_map.keys())
            raise ValueError(f"Unknown brand '{brand_id}'. Available brands: {available}")

        if "legacy" in brands_map and isinstance(brands_map["legacy"], dict):
            return _normalize_entry("legacy", brands_map["legacy"], skill_root)
        first_key = next(iter(brands_map))
        first_val = brands_map[first_key]
        if isinstance(first_val, dict):
            return _normalize_entry(str(first_key), first_val, skill_root)

    return _normalize_entry(
        "legacy",
        {
            "name": "Default Brand",
            "handle": str(cfg.get("handle") or "@YourChannel"),
            "avatar": str(cfg.get("avatar") or ""),
            "badge": str(cfg.get("badge") or ""),
            "template": "dark_cinema",
            "hook_style": "clean",
            "thumbnail_grade": "bw_emerald_red",
        },
        skill_root,
    )
