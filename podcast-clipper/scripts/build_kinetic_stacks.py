#!/usr/bin/env python3
"""Build zero-drop word-synced kinetic_stack JSON plans from ASS subtitles, Whisper JSON, or word transcripts."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "but", "by", "for", "from", "has",
    "have", "he", "i", "i'm", "i've", "if", "in", "is", "it", "it's", "its", "me",
    "my", "not", "of", "on", "or", "our", "she", "so", "that", "that's", "the",
    "their", "then", "they", "they've", "this", "to", "up", "we", "we'd", "what",
    "when", "with", "you", "you'll", "you're", "your",
}

ASS_TAG_RE = re.compile(r"\{[^}]*\}")
ASS_LINE_RE = re.compile(r"^Dialogue:\s*\d+,([^,]+),([^,]+),[^,]*,[^,]*,\d+,\d+,\d+,[^,]*,(.*)$")
WORD_LINE_RE = re.compile(r"([^\s()]+)\((\d+(?:\.\d+)?)-(\d+(?:\.\d+)?)\)")


def parse_ass_time(ts: str) -> float:
    parts = ts.strip().split(":")
    h = int(parts[0])
    m = int(parts[1])
    s = float(parts[2])
    return h * 3600.0 + m * 60.0 + s


def load_words_from_ass(ass_path: Path) -> list[dict]:
    words: list[dict] = []
    for raw in ass_path.read_text(encoding="utf-8-sig").splitlines():
        m = ASS_LINE_RE.match(raw.strip())
        if not m:
            continue
        st = parse_ass_time(m.group(1))
        en = parse_ass_time(m.group(2))
        txt = ASS_TAG_RE.sub("", m.group(3)).replace(r"\N", " ").strip()
        if not txt:
            continue
        words.append({"w": txt, "start": st, "end": max(en, st + 0.05)})
    return words


def load_words_from_txt(txt_path: Path) -> list[dict]:
    words: list[dict] = []
    raw = txt_path.read_text(encoding="utf-8-sig")
    for m in WORD_LINE_RE.finditer(raw):
        txt = m.group(1).strip()
        st, en = float(m.group(2)), float(m.group(3))
        if txt:
            words.append({"w": txt, "start": st, "end": max(en, st + 0.05)})
    return words


def remap_time(t_src: float, cuts: list[dict]) -> float | None:
    acc = 0.0
    for c in cuts:
        st, en = float(c["start"]), float(c["end"])
        if st - 0.04 <= t_src <= en + 0.04:
            return max(0.0, acc + clamp_f(t_src - st, 0.0, en - st))
        acc += max(0.0, en - st)
    return None


def clamp_f(v: float, lo: float, hi: float) -> float:
    return lo if v < lo else (hi if v > hi else v)


def load_words_from_whisper(json_path: Path, cuts_path: Path | None, slice_offset: float) -> list[dict]:
    data = json.loads(json_path.read_text(encoding="utf-8-sig"))
    cuts = json.loads(cuts_path.read_text(encoding="utf-8-sig")) if cuts_path else None
    raw_words: list[dict] = []
    for seg in data.get("segments", []):
        for w in seg.get("words", []):
            txt = str(w.get("word", "")).strip()
            if not txt:
                continue
            st = float(w["start"]) + slice_offset
            en = max(float(w["end"]) + slice_offset, st + 0.05)
            raw_words.append({"w": txt, "st": st, "en": en})

    if not cuts:
        return [{"w": w["w"], "start": w["st"], "end": w["en"]} for w in raw_words]

    # Iterate cut-by-cut in cuts.json story order so rearranged non-linear edits sync cleanly.
    words: list[dict] = []
    used: set[int] = set()
    acc = 0.0
    for c in cuts:
        c_st, c_en = float(c["start"]), float(c["end"])
        c_dur = max(0.0, c_en - c_st)
        for idx, w in enumerate(raw_words):
            if idx in used:
                continue
            mid = 0.5 * (w["st"] + w["en"])
            if (c_st - 0.02) <= mid <= (c_en + 0.02):
                used.add(idx)
                rm_st = acc + clamp_f(w["st"] - c_st, 0.0, c_dur)
                rm_en = acc + clamp_f(w["en"] - c_st, 0.0, c_dur)
                words.append({"w": w["w"], "start": rm_st, "end": max(rm_en, rm_st + 0.05)})
        acc += c_dur
    return words


def enforce_monotonic(words: list[dict]) -> list[dict]:
    prev_at = -1.0
    out: list[dict] = []
    for w in words:
        at = float(w["start"])
        if prev_at >= 0.0 and at < prev_at + 0.04:
            at = round(prev_at + 0.04, 3)
        prev_at = at
        out.append({**w, "at": round(at, 3)})
    return out


def parse_plates_arg(spec: str | None) -> list[dict]:
    if not spec:
        return []
    out = []
    for part in spec.split(","):
        part = part.strip()
        if not part or ":" not in part:
            continue
        span, kind = part.split(":", 1)
        st_s, en_s = span.split("-", 1)
        out.append({"start": float(st_s), "end": float(en_s), "plate": kind.strip()})
    return out


def parse_heroes_arg(spec: str | None) -> dict[str, str]:
    if not spec:
        return {}
    out: dict[str, str] = {}
    for item in spec.split(","):
        item = item.strip()
        if ":" not in item:
            continue
        word, style = item.split(":", 1)
        st_norm = style.strip().lower()
        # No yellow/gold in subtitles — map any legacy gold tokens to crimson red
        if st_norm == "gold":
            st_norm = "red"
        elif st_norm in ("gold_script", "script"):
            st_norm = "red_script"
        out[word.strip().lower().strip(".,!?")] = st_norm
    return out


def build_lockups(
    words: list[dict],
    plates: list[dict],
    brolls: list[dict],
    heroes: dict[str, str],
) -> tuple[list[dict], list[float]]:
    boundaries = sorted({
        *(p["start"] for p in plates),
        *(p["end"] for p in plates),
        *(b["start"] for b in brolls),
        *(b["end"] for b in brolls),
    })

    def get_plate(t_mid: float) -> str | None:
        for p in plates:
            if p["start"] <= t_mid < p["end"]:
                return p["plate"]
        return None

    def crosses_boundary(t0: float, t1: float) -> bool:
        return any(t0 < b <= t1 for b in boundaries)

    groups: list[list[dict]] = []
    cur: list[dict] = []
    for w in words:
        if not cur:
            cur.append(w)
            continue
        prev = cur[-1]
        gap = w["at"] - prev["end"]
        span = w["at"] - cur[0]["at"]
        ended_punct = prev["w"][-1] in ".?!,"
        if (
            crosses_boundary(prev["at"] + 0.01, w["at"] + 0.01)
            or gap >= 0.36
            or (len(cur) >= 5 and ended_punct)
            or (len(cur) >= 6)
            or (span >= 1.85 and len(cur) >= 3)
        ):
            groups.append(cur)
            cur = [w]
        else:
            cur.append(w)
    if cur:
        groups.append(cur)

    lockups: list[dict] = []
    sub_breaths: list[float] = []

    for gi, grp in enumerate(groups):
        g_start = round(max(0.0, grp[0]["at"] - 0.02), 3)
        next_at = groups[gi + 1][0]["at"] - 0.02 if gi + 1 < len(groups) else grp[-1]["end"] + 0.35
        g_end = round(min(next_at, grp[-1]["end"] + 0.35), 3)
        # Snap clean onto plate boundaries if applicable
        mid_t = 0.5 * (g_start + g_end)
        plate = get_plate(mid_t)
        if plate:
            for p in plates:
                if p["start"] <= mid_t < p["end"]:
                    g_start = max(g_start, round(p["start"], 3))
                    g_end = min(round(p["end"], 3), max(g_end, g_start + 0.3))

        # Assign styles: hero override -> long emphasized noun/verb -> small connector
        tokens: list[dict] = []
        has_hero = False
        for wi, w in enumerate(grp):
            clean = w["w"].lower().strip(".,!?")
            if clean in heroes:
                st_tok = heroes[clean]
                has_hero = True
            elif clean in STOPWORDS or len(clean) <= 2:
                st_tok = "small"
            elif (w["end"] - w["start"] >= 0.42 or w["w"][-1] in ".?!") and not has_hero and wi == len(grp) - 1:
                st_tok = "hero"
                has_hero = True
            else:
                st_tok = "sans" if len(grp) <= 3 else "small"
            tokens.append({"w": w["w"], "at": w["at"], "style": st_tok})

        # Ensure at least one hero/bold word per 3+ word staircase
        if len(tokens) >= 3 and not any(t["style"] in ("hero", "red", "gold", "gold_script", "bold") for t in tokens):
            longest_idx = max(range(len(grp)), key=lambda idx: grp[idx]["end"] - grp[idx]["start"])
            tokens[longest_idx]["style"] = "hero"

        # Split into 2 balanced centered rows when group has 4+ words (or 3 words with long characters)
        total_chars = sum(len(t["w"]) for t in tokens)
        if len(tokens) >= 4 or (len(tokens) == 3 and total_chars >= 18):
            split_i = max(1, len(tokens) // 2)
            rows = [
                {"align": "center", "words": tokens[:split_i]},
                {"align": "center", "words": tokens[split_i:]},
            ]
        else:
            rows = [{"align": "center", "words": tokens}]

        lk = {
            "start": g_start,
            "end": max(round(g_start + 0.25, 3), g_end),
            "layout": "paper_plate" if plate else "kinetic_stack",
            "plate": plate,
            "anim_dur": 0.12,
            "row_gap": 4,
            "rows": rows,
        }
        if plate:
            sub_breaths.append(round(g_start + 0.05, 3))
        lockups.append(lk)

    return lockups, sorted(set(sub_breaths))[:4]


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Generate zero-drop word-synced kinetic_stack JSON from subtitles or Whisper transcripts."
    )
    src_grp = parser.add_mutually_exclusive_group(required=True)
    src_grp.add_argument("--ass", help="Input .ass word subtitle file.")
    src_grp.add_argument("--whisper-json", help="Input Whisper word-timestamp JSON.")
    src_grp.add_argument("--words-txt", help="Input text file with word(start-end) tokens.")
    parser.add_argument("--cuts-json", default=None, help="Optional cuts JSON for --whisper-json remapping.")
    parser.add_argument("--slice-offset", type=float, default=0.0, help="Audio slice offset for --whisper-json.")
    parser.add_argument("--broll-json", default=None, help="Optional B-roll JSON to align cuts and add textured windows.")
    parser.add_argument("--plates", default=None, help="Optional plate windows, e.g. '8.40-10.35:offwhite_paper,18.25-20.55:offwhite_paper'.")
    parser.add_argument("--heroes", default=None, help="Optional word style map, e.g. 'algorithms:red,jackpot:gold'.")
    parser.add_argument("--output", required=True, help="Output stacks JSON path.")
    args = parser.parse_args()

    if args.ass:
        raw_words = load_words_from_ass(Path(args.ass).expanduser().resolve())
    elif args.whisper_json:
        cuts_p = Path(args.cuts_json).expanduser().resolve() if args.cuts_json else None
        raw_words = load_words_from_whisper(Path(args.whisper_json).expanduser().resolve(), cuts_p, args.slice_offset)
    else:
        raw_words = load_words_from_txt(Path(args.words_txt).expanduser().resolve())

    if not raw_words:
        sys.exit("Error: zero words parsed from input.")

    words = enforce_monotonic(raw_words)
    plates = parse_plates_arg(args.plates)
    brolls_raw = json.loads(Path(args.broll_json).expanduser().resolve().read_text(encoding="utf-8-sig")) if args.broll_json else []
    heroes = parse_heroes_arg(args.heroes)

    lockups, sub_breaths = build_lockups(words, plates, brolls_raw, heroes)
    out_words = sum(
        len(r["words"]) if isinstance(r, dict) else len(r)
        for lk in lockups
        for r in lk.get("rows", [])
    )
    assert out_words == len(words), f"Dropped words! {out_words} != {len(words)}"

    broll_windows = [
        {
            "start": float(b["start"]),
            "end": float(b["end"]),
            "texture": "paper_grit",
            "fps_jitter": 10,
            "opacity": 0.18,
            "hold_fps": 15,
            "dust": True,
        }
        for b in brolls_raw
    ]

    payload = {
        "sub_breaths": sub_breaths,
        "broll_windows": broll_windows,
        "lockups": lockups,
    }
    out_path = Path(args.output).expanduser().resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(f"Synced {out_words}/{len(words)} words across {len(lockups)} lockups (0 dropped): {out_path}")


if __name__ == "__main__":
    main()
