#!/usr/bin/env python3
"""Generate clean cinematic ASS dialogue captions (HxCecxSQvIY Movie Shorts format)."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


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
) -> tuple[list[dict], float]:
    """Extract Whisper words, remap onto cuts, and return (words, total_duration)."""
    raw_words: list[dict] = []
    max_end = 0.0
    for seg in whisper_data.get("segments", []):
        max_end = max(max_end, float(seg.get("end", 0.0)))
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
            max_end = max(max_end, en)
            raw_words.append({"start": st, "end": en, "word": txt})

    if not cuts:
        return raw_words, max_end

    remapped: list[dict] = []
    acc = 0.0
    for c in cuts:
        c_st = float(c["start"])
        c_en = min(max_end, float(c["end"])) if float(c["end"]) > 1e8 else float(c["end"])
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
    return remapped, acc


def group_chunks(words: list[dict], max_words: int, max_chars: int) -> list[list[dict]]:
    """Group dialogue words into tight 1-3 word single-line beats (HxCecxSQvIY style)."""
    chunks: list[list[dict]] = []
    cur: list[dict] = []
    cur_chars = 0

    for w in words:
        gap = (w["start"] - cur[-1]["end"]) if cur else 0.0
        w_len = len(w["word"])
        if cur and (
            len(cur) >= max_words
            or gap > 0.40
            or (cur_chars + 1 + w_len > max_chars)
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
    alignment: int,
    margin_v: int,
    highlight_color: str,
    highlight_words: bool,
    outline: int,
    cutoff_time: float | None,
) -> str:
    """Build ASS v4+ script with bold white dialogue captions."""
    base_color = "&H00FFFFFF&"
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
            f"&H00000000,&HB0000000,-1,0,0,0,100,100,0,0,1,{outline},4,{alignment},65,65,{margin_v},1",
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
        if not highlight_words:
            st = chunk[0]["start"]
            if cutoff_time is not None and st >= cutoff_time:
                continue
            en = max(st + 0.18, chunk[-1]["end"] + 0.12)
            if next_chunk_start is not None:
                en = min(en, next_chunk_start)
            if cutoff_time is not None:
                en = min(en, cutoff_time)
            if en <= st:
                continue
            line_text = " ".join(escape_ass_text(cw["word"]) for cw in chunk)
            events.append(
                f"Dialogue: 0,{ass_ts(st)},{ass_ts(en)},Default,,0,0,0,,{line_text}"
            )
            continue

        for w_idx, w in enumerate(chunk):
            st = w["start"]
            if cutoff_time is not None and st >= cutoff_time:
                continue
            if w_idx + 1 < len(chunk):
                en = max(st + 0.06, chunk[w_idx + 1]["start"])
            else:
                en = max(st + 0.14, w["end"] + 0.12)
                if next_chunk_start is not None:
                    en = min(en, next_chunk_start)
            if cutoff_time is not None:
                en = min(en, cutoff_time)
            if en <= st:
                continue

            parts = []
            for j, cw in enumerate(chunk):
                safe = escape_ass_text(cw["word"])
                if j == w_idx:
                    parts.append(
                        f"{{\\c{highlight_color}\\fscx103\\fscy103}}"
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
        description="Generate HxCecxSQvIY-style mixed-case white ASS captions for Movie Shorts."
    )
    parser.add_argument("--whisper-json", required=True, help="Whisper JSON path.")
    parser.add_argument("--output", required=True, help="Output .ass file path.")
    parser.add_argument(
        "--cuts-json",
        default=None,
        help="Optional cuts JSON [{start, end}] to remap timestamps.",
    )
    parser.add_argument("--start", type=float, default=None, help="Optional slice start (sec).")
    parser.add_argument("--end", type=float, default=None, help="Optional slice end (sec).")
    parser.add_argument(
        "--framing",
        choices=["square_letterbox", "widescreen", "fill"],
        default="square_letterbox",
        help="Framing preset for default MarginV placement. Default: square_letterbox.",
    )
    parser.add_argument("--max-words", type=int, default=3, help="Max words per chunk. Default: 3.")
    parser.add_argument("--max-chars", type=int, default=18, help="Max chars per chunk. Default: 18.")
    parser.add_argument("--uppercase", action="store_true", help="Render dialogue in UPPERCASE.")
    parser.add_argument(
        "--highlight-words",
        action="store_true",
        help="Enable active-word color highlight (off by default to match HxCecxSQvIY).",
    )
    parser.add_argument(
        "--mute-last",
        type=float,
        default=0.0,
        help="Clear captions during the last N seconds (e.g. 2.5 when using --ending-text).",
    )
    parser.add_argument(
        "--clip-duration",
        type=float,
        default=None,
        help="Optional full clip duration (sec) used with --mute-last when --end is omitted.",
    )
    parser.add_argument(
        "--font-name",
        default="Poppins ExtraBold",
        help="ASS font family name. Default: Poppins ExtraBold.",
    )
    parser.add_argument("--font-size", type=int, default=74, help="ASS font size. Default: 74.")
    parser.add_argument(
        "--position",
        choices=["middle", "lower"],
        default="middle",
        help="Caption vertical position: middle (dead-center, default) or lower.",
    )
    parser.add_argument(
        "--margin-v",
        type=int,
        default=None,
        help="Vertical margin on 1920px canvas. Auto-set by --position/--framing if omitted.",
    )
    parser.add_argument(
        "--highlight-color",
        default="&H001E45E8&",
        help="Active word ASS BGR color when --highlight-words is set. Default: #E8451E.",
    )
    parser.add_argument("--outline", type=int, default=6, help="ASS outline thickness. Default: 6.")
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
    elif args.start is not None or args.end is not None:
        st = float(args.start or 0.0)
        en = float(args.end) if args.end is not None else 1e9
        cuts = [{"start": st, "end": en}]

    alignment = 5 if args.position == "middle" else 2
    margin_v = args.margin_v
    if margin_v is None:
        if args.position == "middle":
            margin_v = 0
        elif args.framing == "square_letterbox":
            margin_v = 560
        elif args.framing == "widescreen":
            margin_v = 540
        else:
            margin_v = 640

    words, total_dur = remap_words(whisper_data, cuts, args.uppercase)
    ref_dur = float(args.clip_duration) if args.clip_duration else total_dur
    cutoff_time = max(0.0, ref_dur - args.mute_last) if args.mute_last > 0 else None
    chunks = group_chunks(words, max(1, args.max_words), max(10, args.max_chars))
    ass_content = build_ass(
        chunks=chunks,
        font_name=args.font_name,
        font_size=args.font_size,
        alignment=alignment,
        margin_v=margin_v,
        highlight_color=args.highlight_color,
        highlight_words=args.highlight_words,
        outline=args.outline,
        cutoff_time=cutoff_time,
    )

    out_path = Path(args.output).expanduser().resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(ass_content, encoding="utf-8", newline="\n")
    print(f"Wrote {len(chunks)} caption chunks ({len(words)} words) to {out_path}")


if __name__ == "__main__":
    main()
