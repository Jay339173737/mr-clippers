#!/usr/bin/env python3
"""
Detect curse words from word-timed Whisper JSON (or explicit intervals),
overlay a clean 1000 Hz censor beep timed precisely over each curse word,
and output a censored MP4 + censored word-timestamps JSON / SRT for synced subtitles.

Usage:
  # 1. Detect only (inspect candidates before rendering):
  python censor_profanity.py --whisper-json words.json --detect-only

  # 2. Censor audio + export censored Whisper JSON & SRT:
  python censor_profanity.py --input clip.mp4 --whisper-json words.json `
    --output clip_censored.mp4 --out-json words_censored.json --out-srt clip_censored.srt

  # 3. Use manually verified intervals JSON ([{"start": 3.12, "end": 3.48, "word": "f***"}]):
  python censor_profanity.py --input clip.mp4 --intervals-json intervals.json `
    --output clip_censored.mp4
"""
from __future__ import annotations

import argparse
import json
import math
import re
import subprocess
import sys
import tempfile
import wave
from pathlib import Path
from typing import Any

# Whole-word curse / explicit profanity stems & exact forms.
# Intentionally avoids substring matching so normal sound-alike words
# (e.g., "class", "assess", "shift", "hello", "country") are never flagged.
EXACT_CURSE_WORDS: set[str] = {
    "fuck", "fucked", "fucker", "fuckers", "fucking", "fuckin", "fucks", "motherfucker", "motherfucking", "motherfuckers",
    "shit", "shits", "shitted", "shitting", "shitty", "bullshit", "horseshit", "dipshit", "apeshit",
    "bitch", "bitches", "bitching", "bitched", "bitchy",
    "asshole", "assholes", "dumbass", "jackass", "smartass", "badass",
    "bastard", "bastards",
    "dick", "dicks", "dickhead", "dickheads",
    "cock", "cocks", "cocksucker", "cocksuckers",
    "pussy", "pussies",
    "cunt", "cunts",
    "whore", "whores",
    "slut", "sluts", "slutty",
    "piss", "pissed", "pissing", "pisses",
    "damn", "damned", "dammit", "goddamn", "goddammit",
    "crap", "crappy",
    "nigga", "niggas", "nigger", "niggers",
    "fag", "fags", "faggot", "faggots",
    "retard", "retarded", "retards",
}

# Partially masked/censored tokens Whisper or transcripts sometimes emit (e.g., "f**k", "sh*t", "f---")
PARTIAL_CURSE_REGEXES: list[re.Pattern[str]] = [
    re.compile(r"^f[\*u\-_]+c?k(?:ing|er|ed|s)?$", re.IGNORECASE),
    re.compile(r"^s[\*h\-_]+t(?:ty|s|ting)?$", re.IGNORECASE),
    re.compile(r"^b[\*i\-_]+t?ch(?:es|ing)?$", re.IGNORECASE),
    re.compile(r"^a[\*s\-_]+hole?s?$", re.IGNORECASE),
    re.compile(r"^c[\*u\-_]+nt?s?$", re.IGNORECASE),
]


def _clean_token(raw: str) -> str:
    return re.sub(r"^[^\w\*]+|[^\w\*]+$", "", raw.strip().lower())


def is_curse_word(raw_word: str) -> bool:
    """Return True if raw_word is an explicit or partially spoken/masked curse word."""
    cleaned = _clean_token(raw_word)
    if not cleaned:
        return False
    if cleaned in EXACT_CURSE_WORDS:
        return True
    return any(rx.match(cleaned) for rx in PARTIAL_CURSE_REGEXES)


def load_words_from_whisper(whisper_json: Path) -> list[dict[str, Any]]:
    data = json.loads(whisper_json.read_text(encoding="utf-8"))
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        if "words" in data and isinstance(data["words"], list):
            return data["words"]
        words: list[dict[str, Any]] = []
        for seg in data.get("segments", []):
            for w in seg.get("words", []):
                words.append(w)
        if words:
            return words
    raise ValueError(f"Unsupported whisper JSON structure in {whisper_json}")


def detect_curse_intervals(
    words: list[dict[str, Any]],
    pad_sec: float = 0.025,
    merge_gap_sec: float = 0.08,
) -> list[dict[str, Any]]:
    """Find curse-word intervals with tight padding and merge adjacent curse words."""
    hits: list[dict[str, Any]] = []
    for idx, w in enumerate(words):
        tok = str(w.get("word", ""))
        if is_curse_word(tok):
            start = max(0.0, float(w["start"]) - pad_sec)
            end = max(start + 0.08, float(w["end"]) + pad_sec)
            hits.append({
                "index": idx,
                "word": tok.strip(),
                "start": round(start, 3),
                "end": round(end, 3),
            })

    if not hits:
        return []

    merged: list[dict[str, Any]] = [
        {
            "start": hits[0]["start"],
            "end": hits[0]["end"],
            "words": [hits[0]["word"]],
            "indices": [hits[0]["index"]],
        }
    ]
    for h in hits[1:]:
        prev = merged[-1]
        if h["start"] <= prev["end"] + merge_gap_sec:
            prev["end"] = max(prev["end"], h["end"])
            prev["words"].append(h["word"])
            prev["indices"].append(h["index"])
        else:
            merged.append({
                "start": h["start"],
                "end": h["end"],
                "words": [h["word"]],
                "indices": [h["index"]],
            })
    return merged


def censor_word_list(
    words: list[dict[str, Any]],
    sub_style: str = "stars",
) -> list[dict[str, Any]]:
    """Return a copy of words with curse words replaced by **** or [BEEP], preserving punctuation."""
    replacement = "****" if sub_style == "stars" else "[BEEP]"
    out: list[dict[str, Any]] = []
    for w in words:
        item = dict(w)
        raw = str(item.get("word", ""))
        if is_curse_word(raw):
            m = re.match(r"^([^\w\*]*)(.*?)([^\w\*]*)$", raw.strip())
            if m:
                lead, _, trail = m.groups()
                item["word"] = f"{lead}{replacement}{trail}"
            else:
                item["word"] = replacement
            item["censored"] = True
        out.append(item)
    return out


def _fmt_srt_ts(sec: float) -> str:
    ms_total = max(0, int(round(sec * 1000)))
    h = ms_total // 3_600_000
    m = (ms_total % 3_600_000) // 60_000
    s = (ms_total % 60_000) // 1000
    ms = ms_total % 1000
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def write_censored_srt(words: list[dict[str, Any]], out_srt: Path, max_words: int = 6) -> None:
    lines: list[str] = []
    buf: list[dict[str, Any]] = []
    idx = 1

    def flush() -> None:
        nonlocal idx, buf
        if not buf:
            return
        start = float(buf[0]["start"])
        end = float(buf[-1]["end"])
        text = " ".join(str(w["word"]).strip() for w in buf).strip()
        lines.append(f"{idx}\n{_fmt_srt_ts(start)} --> {_fmt_srt_ts(end)}\n{text}\n")
        idx += 1
        buf = []

    for w in words:
        tok = str(w.get("word", "")).strip()
        if not tok:
            continue
        if buf and (len(buf) >= max_words or float(w["start"]) - float(buf[-1]["end"]) > 0.45):
            flush()
        buf.append(w)
        if tok.endswith((".", "!", "?")):
            flush()
    flush()
    out_srt.write_text("\n".join(lines), encoding="utf-8")


def probe_duration_and_audio(video_path: Path) -> tuple[float, int]:
    cmd = [
        "ffprobe", "-v", "error", "-show_entries", "format=duration",
        "-show_entries", "stream=sample_rate,codec_type", "-of", "json", str(video_path),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, check=True)
    info = json.loads(res.stdout)
    duration = float(info["format"]["duration"])
    sr = 48000
    for st in info.get("streams", []):
        if st.get("codec_type") == "audio" and st.get("sample_rate"):
            sr = int(st["sample_rate"])
            break
    return duration, sr


def synthesize_beep_track(
    wav_path: Path,
    duration_sec: float,
    sample_rate: int,
    intervals: list[dict[str, Any]],
    freq_hz: float = 1000.0,
    beep_dbfs: float = -16.0,
    fade_ms: float = 8.0,
) -> None:
    """Generate a full-length mono WAV containing clean fade-smoothed censor beeps only at intervals."""
    total_samples = int(math.ceil(duration_sec * sample_rate))
    amp = 32767.0 * (10.0 ** (beep_dbfs / 20.0))
    fade_samples = max(1, int(round((fade_ms / 1000.0) * sample_rate)))

    buf = bytearray(total_samples * 2)
    two_pi_f = 2.0 * math.pi * freq_hz

    for iv in intervals:
        s_idx = max(0, int(round(float(iv["start"]) * sample_rate)))
        e_idx = min(total_samples, int(round(float(iv["end"]) * sample_rate)))
        span = e_idx - s_idx
        if span <= 0:
            continue
        f_len = min(fade_samples, span // 2)
        for i in range(s_idx, e_idx):
            rel = i - s_idx
            env = 1.0
            if f_len > 0:
                if rel < f_len:
                    env = rel / f_len
                elif (e_idx - 1 - i) < f_len:
                    env = (e_idx - 1 - i) / f_len
            val = int(round(amp * env * math.sin(two_pi_f * (i / sample_rate))))
            val = max(-32767, min(32767, val))
            buf[i * 2 : i * 2 + 2] = val.to_bytes(2, byteorder="little", signed=True)

    with wave.open(str(wav_path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(bytes(buf))


def apply_censor_beeps(
    input_video: Path,
    output_video: Path,
    intervals: list[dict[str, Any]],
    freq_hz: float = 1000.0,
    beep_dbfs: float = -16.0,
    fade_ms: float = 8.0,
) -> None:
    """Mute original audio strictly during curse intervals and mix in clean censor beeps."""
    if not intervals:
        subprocess.run(
            ["ffmpeg", "-y", "-i", str(input_video), "-c", "copy", str(output_video)],
            check=True,
        )
        return

    duration, sr = probe_duration_and_audio(input_video)

    with tempfile.TemporaryDirectory(prefix="censor_beep_") as tmp:
        beep_wav = Path(tmp) / "beeps.wav"
        synthesize_beep_track(
            wav_path=beep_wav,
            duration_sec=duration,
            sample_rate=sr,
            intervals=intervals,
            freq_hz=freq_hz,
            beep_dbfs=beep_dbfs,
            fade_ms=fade_ms,
        )

        # Mute original audio strictly within each curse-word window
        mute_expr = "+".join(
            f"between(t,{float(iv['start']):.3f},{float(iv['end']):.3f})" for iv in intervals
        )
        filter_complex = (
            f"[0:a]volume=enable='{mute_expr}':volume=0[clean_a];"
            f"[1:a]aformat=channel_layouts=stereo,aresample={sr}[beep_a];"
            f"[clean_a][beep_a]amix=inputs=2:duration=first:normalize=0[out_a]"
        )

        cmd = [
            "ffmpeg", "-y",
            "-i", str(input_video),
            "-i", str(beep_wav),
            "-filter_complex", filter_complex,
            "-map", "0:v:0",
            "-map", "[out_a]",
            "-c:v", "copy",
            "-c:a", "aac", "-b:a", "192k", "-ar", str(sr),
            str(output_video),
        ]
        subprocess.run(cmd, check=True)


def main() -> int:
    parser = argparse.ArgumentParser(description="Censor curse words with precise beep SFX and synced subtitles.")
    parser.add_argument("--input", type=Path, help="Input video MP4 path")
    parser.add_argument("--whisper-json", type=Path, help="Word-timed Whisper JSON")
    parser.add_argument("--intervals-json", type=Path, help="Manual intervals JSON ([{start, end, word}])")
    parser.add_argument("--output", type=Path, help="Output censored MP4 path")
    parser.add_argument("--out-json", type=Path, help="Optional censored word-timestamps JSON output")
    parser.add_argument("--out-srt", type=Path, help="Optional censored SRT subtitle output")
    parser.add_argument("--sub-style", choices=["stars", "beep"], default="stars", help="Subtitle mask style: **** or [BEEP]")
    parser.add_argument("--beep-freq", type=float, default=1000.0, help="Beep frequency in Hz (default: 1000)")
    parser.add_argument("--beep-db", type=float, default=-16.0, help="Beep level in dBFS (default: -16.0)")
    parser.add_argument("--pad-ms", type=float, default=25.0, help="Tight padding in ms around curse word (default: 25)")
    parser.add_argument("--fade-ms", type=float, default=8.0, help="Beep fade in/out in ms (default: 8)")
    parser.add_argument("--detect-only", action="store_true", help="Print detected curse intervals and exit")
    args = parser.parse_args()

    words: list[dict[str, Any]] = []
    intervals: list[dict[str, Any]] = []

    if args.whisper_json:
        words = load_words_from_whisper(args.whisper_json)
        intervals = detect_curse_intervals(words, pad_sec=args.pad_ms / 1000.0)
    if args.intervals_json:
        intervals = json.loads(args.intervals_json.read_text(encoding="utf-8"))

    if args.detect_only:
        print(json.dumps({"count": len(intervals), "intervals": intervals}, indent=2))
        return 0

    if words:
        censored_words = censor_word_list(words, sub_style=args.sub_style)
        if args.out_json:
            args.out_json.parent.mkdir(parents=True, exist_ok=True)
            args.out_json.write_text(json.dumps({"words": censored_words}, indent=2), encoding="utf-8")
        if args.out_srt:
            args.out_srt.parent.mkdir(parents=True, exist_ok=True)
            write_censored_srt(censored_words, args.out_srt)

    if args.input and args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        apply_censor_beeps(
            input_video=args.input,
            output_video=args.output,
            intervals=intervals,
            freq_hz=args.beep_freq,
            beep_dbfs=args.beep_db,
            fade_ms=args.fade_ms,
        )
        print(f"Censored {len(intervals)} curse interval(s) -> {args.output}")
    elif not args.out_json and not args.out_srt:
        parser.error("Provide --detect-only, --input/--output, or --out-json/--out-srt.")

    return 0


if __name__ == "__main__":
    sys.exit(main())
