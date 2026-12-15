#!/usr/bin/env python3
"""Generate sleek word-synced ASS captions (default, invert, and floating kinetic)."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

TRAILING_PUNCT_RE = re.compile(r"[,.\?!;:]+$")


def ass_ts(seconds: float) -> str:
    """Format seconds as ASS timestamp H:MM:SS.cc."""
    cs_total = max(0, int(round(seconds * 100)))
    cs = cs_total % 100
    s_total = cs_total // 100
    s = s_total % 60
    m_total = s_total // 60
    m = m_total % 60
    h = m_total // 60
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def escape_ass_text(text: str) -> str:
    """Escape characters special to ASS dialogue lines."""
    return text.replace("\\", r"\\").replace("{", r"\{").replace("}", r"\}")


def remap_words(
    whisper_data: dict,
    slice_offset: float,
    cuts: list[dict] | None,
) -> list[dict]:
    """Extract words shifted by slice_offset and remap onto concatenated cuts."""
    raw_words: list[dict] = []
    for seg in whisper_data.get("segments", []):
        for w in seg.get("words", []):
            txt = str(w.get("word", "")).strip()
            if not txt:
                continue
            st = float(w.get("start", 0.0)) + slice_offset
            en = float(w.get("end", st + 0.15)) + slice_offset
            if en <= st:
                en = st + 0.12
            raw_words.append({"start": st, "end": en, "word": txt})

    if not cuts:
        return raw_words

    remapped: list[dict] = []
    acc = 0.0
    for c in cuts:
        c_st = float(c["start"])
        c_en = float(c["end"])
        c_dur = max(0.0, c_en - c_st)
        for w in raw_words:
            mid = 0.5 * (w["start"] + w["end"])
            if c_st <= mid <= c_en:
                ns = acc + max(0.0, w["start"] - c_st)
                ne = acc + min(c_dur, w["end"] - c_st)
                if ne <= ns:
                    ne = min(acc + c_dur, ns + 0.12)
                remapped.append({"start": ns, "end": ne, "word": w["word"]})
        acc += c_dur
    return remapped


def group_chunks(words: list[dict], max_words: int) -> list[list[dict]]:
    """Group words into tight 2-4 word readable caption chunks."""
    chunks: list[list[dict]] = []
    cur: list[dict] = []
    cur_chars = 0

    for w in words:
        gap = (w["start"] - cur[-1]["end"]) if cur else 0.0
        w_len = len(w["word"])
        if cur and (
            len(cur) >= max_words
            or gap > 0.45
            or (cur_chars + 1 + w_len > 26)
        ):
            chunks.append(cur)
            cur = []
            cur_chars = 0

        cur.append(w)
        cur_chars += (1 if cur_chars else 0) + w_len
        if w["word"][-1:] in ".?!":
            chunks.append(cur)
            cur = []
            cur_chars = 0

    if cur:
        chunks.append(cur)
    return chunks


def build_ass(
    chunks: list[list[dict]],
    font_name: str,
    font_size: int,
    margin_v: int,
    highlight_color: str,
) -> str:
    """Build complete ASS v4+ script with active-word highlight events."""
    base_color = "&H00F4F4F5&"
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
            f"Style: Default,{font_name},{font_size},{base_color},{highlight_color},"
            f"&H00000000,&H90000000,0,0,0,0,100,100,0,0,1,4,3,2,90,90,{margin_v},1",
            "",
            "[Events]",
            "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
        ]
    )

    events: list[str] = []
    for c_idx, chunk in enumerate(chunks):
        next_chunk_start = (
            chunks[c_idx + 1][0]["start"] if c_idx + 1 < len(chunks) else None
        )
        for w_idx, w in enumerate(chunk):
            st = w["start"]
            if w_idx + 1 < len(chunk):
                en = max(st + 0.06, chunk[w_idx + 1]["start"])
            else:
                en = max(st + 0.12, w["end"] + 0.14)
                if next_chunk_start is not None:
                    en = min(en, next_chunk_start)
            if en <= st:
                en = st + 0.06

            parts = []
            for j, cw in enumerate(chunk):
                safe = escape_ass_text(cw["word"])
                if j == w_idx:
                    parts.append(
                        f"{{\\c{highlight_color}\\fscx105\\fscy105}}"
                        f"{safe}"
                        f"{{\\c{base_color}\\fscx100\\fscy100}}"
                    )
                else:
                    parts.append(safe)
            line_text = " ".join(parts)
            events.append(
                f"Dialogue: 0,{ass_ts(st)},{ass_ts(en)},Default,,0,0,0,,{line_text}"
            )

    return header + "\n" + "\n".join(events) + "\n"


def build_invert_ass(
    words: list[dict],
    font_name: str,
    font_size: int,
    margin_v: int,
) -> str:
    """Build 1-word-at-a-time lowercase white ASS script for RGB difference inversion."""
    cleaned: list[dict] = []
    for w in words:
        txt = TRAILING_PUNCT_RE.sub("", w["word"].strip().lower())
        if txt:
            cleaned.append({"start": w["start"], "end": w["end"], "word": txt})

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
            f"Style: Default,{font_name},{font_size},&H00FFFFFF&,&H00FFFFFF&,"
            f"&H00000000,&H00000000,0,0,0,0,100,100,-2,0,1,0,0,2,80,80,{margin_v},1",
            "",
            "[Events]",
            "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
        ]
    )

    events: list[str] = []
    for i, w in enumerate(cleaned):
        st = w["start"]
        en = max(st + 0.08, w["end"] + 0.18)
        if i + 1 < len(cleaned):
            en = min(en, max(st + 0.06, cleaned[i + 1]["start"]))
        if en <= st:
            en = st + 0.06
        safe = escape_ass_text(w["word"])
        line_text = f"{{\\fscx106\\fscy106\\t(0,75,\\fscx100\\fscy100)}}{safe}"
        events.append(
            f"Dialogue: 0,{ass_ts(st)},{ass_ts(en)},Default,,0,0,0,,{line_text}"
        )

    return header + "\n" + "\n".join(events) + "\n"


def build_floating_ass(
    entries: list[dict],
    font_name: str,
) -> str:
    """Build separate ASS script for floating kinetic emphasis words with soft drop shadow."""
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
            f"Style: Floating,{font_name},80,&H00FFFFFF&,&H00FFFFFF&,"
            f"&H00000000,&H80000000,0,0,0,0,100,100,0,0,1,0,6,5,40,40,40,1",
            "",
            "[Events]",
            "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
        ]
    )

    events: list[str] = []
    for e in entries:
        st = float(e["start"])
        en = float(e["end"])
        if en <= st:
            continue
        x = int(e.get("x", 310))
        y = int(e.get("y", 870))
        color = str(e.get("color", "&H000B9EF5&"))
        size = int(e.get("size", 78))
        safe = escape_ass_text(str(e["text"]))
        tags = (
            f"{{\\an5\\fs{size}\\c{color}\\blur3\\shad6\\fad(70,180)"
            f"\\move({x},{y + 18},{x},{y - 14})"
            f"\\fscx72\\fscy72\\t(0,100,\\fscx107\\fscy107)"
            f"\\t(100,190,\\fscx100\\fscy100)}}"
        )
        events.append(
            f"Dialogue: 0,{ass_ts(st)},{ass_ts(en)},Floating,,0,0,0,,{tags}{safe}"
        )

    return header + "\n" + "\n".join(events) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Generate word-synced ASS captions from Whisper JSON."
    )
    parser.add_argument("--whisper-json", required=True, help="Whisper JSON file path.")
    parser.add_argument(
        "--slice-offset",
        type=float,
        default=0.0,
        help="Offset (seconds) of Whisper audio slice in source media. Default: 0.0.",
    )
    parser.add_argument(
        "--cuts-json",
        default=None,
        help="Optional cuts JSON array [{start, end}] to remap timestamps.",
    )
    parser.add_argument("--output", required=True, help="Output .ass file path.")
    parser.add_argument(
        "--style",
        choices=["default", "invert"],
        default="default",
        help="Caption style preset. 'invert' outputs 1-word lowercase Poppins for RGB blend.",
    )
    parser.add_argument("--max-words", type=int, default=4, help="Max words per line.")
    parser.add_argument(
        "--font-name",
        default=None,
        help="ASS font family name. Defaults to TikTok Display Medium (or Poppins ExtraBold for invert).",
    )
    parser.add_argument(
        "--font-size",
        type=int,
        default=None,
        help="ASS font size. Defaults to 64 (or 88 for invert).",
    )
    parser.add_argument(
        "--margin-v",
        type=int,
        default=None,
        help="Vertical margin from bottom on 1920px canvas. Defaults to 610 (or 395 for invert).",
    )
    parser.add_argument(
        "--highlight-color",
        default="&H000B9EF5&",
        help="Active word ASS BGR color. Default: &H000B9EF5&.",
    )
    parser.add_argument(
        "--floating-json",
        default=None,
        help="Optional JSON list of floating kinetic emphasis words.",
    )
    parser.add_argument(
        "--floating-output",
        default=None,
        help="Output .ass path for floating kinetic emphasis words.",
    )
    parser.add_argument(
        "--floating-font-name",
        default="TikTok Display Medium",
        help="Font family name for floating kinetic words. Default: TikTok Display Medium.",
    )
    args = parser.parse_args()

    w_path = Path(args.whisper_json).expanduser().resolve()
    if not w_path.exists():
        sys.exit(f"Error: Whisper JSON not found: {w_path}")
    whisper_data = json.loads(w_path.read_text(encoding="utf-8-sig"))

    cuts = None
    if args.cuts_json:
        c_path = Path(args.cuts_json).expanduser().resolve()
        if not c_path.exists():
            sys.exit(f"Error: cuts JSON not found: {c_path}")
        cuts = json.loads(c_path.read_text(encoding="utf-8-sig"))

    words = remap_words(whisper_data, args.slice_offset, cuts)
    if not words:
        sys.exit("Error: no word timestamps found inside selected cuts.")

    if args.style == "invert":
        font_name = args.font_name or "Poppins ExtraBold"
        font_size = args.font_size if args.font_size is not None else 88
        margin_v = args.margin_v if args.margin_v is not None else 395
        ass_content = build_invert_ass(words, font_name, font_size, margin_v)
        count_msg = f"{len(words)} invert words"
    else:
        font_name = args.font_name or "TikTok Display Medium"
        font_size = args.font_size if args.font_size is not None else 64
        margin_v = args.margin_v if args.margin_v is not None else 610
        chunks = group_chunks(words, max(1, args.max_words))
        ass_content = build_ass(
            chunks,
            font_name,
            font_size,
            margin_v,
            args.highlight_color,
        )
        count_msg = f"{len(chunks)} caption chunks"

    out_path = Path(args.output).expanduser().resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(ass_content, encoding="utf-8", newline="\n")
    print(f"Wrote {count_msg} to {out_path}")

    if args.floating_json:
        f_in = Path(args.floating_json).expanduser().resolve()
        if not f_in.exists():
            sys.exit(f"Error: floating JSON not found: {f_in}")
        entries = json.loads(f_in.read_text(encoding="utf-8-sig"))
        f_out = (
            Path(args.floating_output).expanduser().resolve()
            if args.floating_output
            else out_path.with_name(f"{out_path.stem}_floating.ass")
        )
        f_out.parent.mkdir(parents=True, exist_ok=True)
        f_out.write_text(
            build_floating_ass(entries, args.floating_font_name),
            encoding="utf-8",
            newline="\n",
        )
        print(f"Wrote {len(entries)} floating words to {f_out}")


if __name__ == "__main__":
    main()
