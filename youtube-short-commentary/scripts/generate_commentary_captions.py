#!/usr/bin/env python3
"""Generate kinetic word-synced ASS captions (curiosity 1-word italic default or classic)."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

PRESETS = {
    "curiosity": {
        "max_words": 1,
        "font_name": "Poppins ExtraBold",
        "font_size": 68,
        "margin_v": 620,
        "highlight_color": "&H00FFFFFF&",
        "outline": 4,
        "shadow": 2,
        "italic": True,
        "active_scale": 100,
    },
    "classic": {
        "max_words": 3,
        "font_name": "Poppins ExtraBold",
        "font_size": 84,
        "margin_v": 800,
        "highlight_color": "&H0000E6FF&",
        "outline": 6,
        "shadow": 4,
        "italic": False,
        "active_scale": 104,
    },
}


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
    cuts: list[dict] | None,
    uppercase: bool,
) -> list[dict]:
    """Extract Whisper words and remap timestamps onto concatenated cuts."""
    raw_words: list[dict] = []
    for seg in whisper_data.get("segments", []):
        for w in seg.get("words", []):
            txt = str(w.get("word", "")).strip()
            if not txt:
                continue
            if uppercase:
                txt = txt.upper()
            st = float(w.get("start", 0.0))
            en = float(w.get("end", st + 0.15))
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
    """Group words into 1-word (curiosity) or 2-3 word (classic) caption chunks."""
    if max_words == 1:
        return [[w] for w in words]

    chunks: list[list[dict]] = []
    cur: list[dict] = []
    cur_chars = 0

    for w in words:
        gap = (w["start"] - cur[-1]["end"]) if cur else 0.0
        w_len = len(w["word"])
        if cur and (
            len(cur) >= max_words
            or gap > 0.35
            or (cur_chars + 1 + w_len > 18)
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
    outline: int,
    shadow: int,
    italic: bool,
    active_scale: int,
) -> str:
    """Build ASS v4+ script with bold/italic styling and active-word highlight."""
    base_color = "&H00FFFFFF&"
    italic_flag = -1 if italic else 0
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
            f"&H00000000,&HB0000000,-1,{italic_flag},0,0,100,100,0,0,1,{outline},{shadow},2,70,70,{margin_v},1",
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
                en = max(st + 0.12, w["end"] + 0.10)
                if next_chunk_start is not None:
                    en = min(en, next_chunk_start)
            if en <= st:
                en = st + 0.06

            parts = []
            for j, cw in enumerate(chunk):
                safe = escape_ass_text(cw["word"])
                if j == w_idx and (highlight_color != base_color or active_scale != 100):
                    parts.append(
                        f"{{\\c{highlight_color}\\fscx{active_scale}\\fscy{active_scale}}}"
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


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Generate kinetic word-synced ASS captions for YouTube Shorts commentary."
    )
    parser.add_argument("--whisper-json", required=True, help="Whisper JSON path.")
    parser.add_argument("--output", required=True, help="Output .ass file path.")
    parser.add_argument(
        "--preset",
        choices=["curiosity", "classic"],
        default="curiosity",
        help="Caption style preset: curiosity (1-word italic lower-center, 32M style) or classic (2-3 word yellow highlight). Default: curiosity.",
    )
    parser.add_argument(
        "--cuts-json",
        default=None,
        help="Optional voiceover cuts JSON [{start, end}] to remap timestamps.",
    )
    parser.add_argument("--max-words", type=int, default=None, help="Override max words per chunk.")
    parser.add_argument(
        "--uppercase", action="store_true", help="Render captions in UPPERCASE."
    )
    parser.add_argument(
        "--italic",
        action="store_true",
        default=None,
        help="Force italic captions.",
    )
    parser.add_argument("--no-italic", action="store_true", help="Disable italic captions.")
    parser.add_argument("--font-name", default=None, help="Override ASS font family name.")
    parser.add_argument("--font-size", type=int, default=None, help="Override ASS font size.")
    parser.add_argument(
        "--margin-v",
        type=int,
        default=None,
        help="Override vertical margin from bottom on 1920px canvas.",
    )
    parser.add_argument(
        "--highlight-color",
        default=None,
        help="Override active word ASS BGR color (e.g. &H0000E6FF&).",
    )
    parser.add_argument("--outline", type=int, default=None, help="Override ASS outline thickness.")
    args = parser.parse_args()

    p = PRESETS[args.preset]
    max_words = args.max_words if args.max_words is not None else p["max_words"]
    font_name = args.font_name if args.font_name is not None else p["font_name"]
    font_size = args.font_size if args.font_size is not None else p["font_size"]
    margin_v = args.margin_v if args.margin_v is not None else p["margin_v"]
    highlight_color = args.highlight_color if args.highlight_color is not None else p["highlight_color"]
    outline = args.outline if args.outline is not None else p["outline"]
    shadow = p["shadow"]
    active_scale = p["active_scale"]
    if args.no_italic:
        italic = False
    elif args.italic is True:
        italic = True
    else:
        italic = p["italic"]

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

    words = remap_words(whisper_data, cuts, args.uppercase)
    if not words:
        sys.exit("Error: no word timestamps found inside selected cuts.")
    chunks = group_chunks(words, max(1, max_words))
    ass_content = build_ass(
        chunks,
        font_name,
        font_size,
        margin_v,
        highlight_color,
        outline,
        shadow,
        italic,
        active_scale,
    )

    out_path = Path(args.output).expanduser().resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(ass_content, encoding="utf-8", newline="\n")
    print(f"Wrote {len(chunks)} caption chunks ({args.preset}) to {out_path}")


if __name__ == "__main__":
    main()
