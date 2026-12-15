#!/usr/bin/env python3
"""Transcribe voiceover audio, compute silence-trimmed cuts, and emit post-cut timeline."""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path


def require_bin(name: str) -> str:
    """Return full binary path or exit."""
    path = shutil.which(name)
    if not path:
        sys.exit(f"Error: required tool '{name}' was not found on PATH.")
    return path


def probe_duration(ffprobe_bin: str, media_path: Path) -> float:
    """Return media duration in seconds via ffprobe."""
    cmd = [
        ffprobe_bin,
        "-v",
        "error",
        "-show_entries",
        "format=duration",
        "-of",
        "json",
        str(media_path),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, check=True)
    data = json.loads(res.stdout)
    return float(data.get("format", {}).get("duration", 0.0))


def extract_wav_and_silences(
    ffmpeg_bin: str,
    media_path: Path,
    wav_path: Path,
    silence_db: float,
    silence_dur: float,
) -> list[dict]:
    """Extract 16kHz mono WAV and detect silence intervals."""
    cmd = [
        ffmpeg_bin,
        "-y",
        "-i",
        str(media_path),
        "-vn",
        "-ac",
        "1",
        "-ar",
        "16000",
        "-c:a",
        "pcm_s16le",
        "-af",
        f"silencedetect=noise={silence_db}dB:d={silence_dur}",
        str(wav_path),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, check=True)
    silences: list[dict] = []
    pending_start: float | None = None
    for line in res.stderr.splitlines():
        m_start = re.search(r"silence_start:\s*([0-9.]+)", line)
        if m_start:
            pending_start = float(m_start.group(1))
            continue
        m_end = re.search(
            r"silence_end:\s*([0-9.]+)\s*\|\s*silence_duration:\s*([0-9.]+)", line
        )
        if m_end:
            end_t = float(m_end.group(1))
            dur = float(m_end.group(2))
            start_t = pending_start if pending_start is not None else max(0.0, end_t - dur)
            silences.append(
                {
                    "start": round(start_t, 3),
                    "end": round(end_t, 3),
                    "duration": round(dur, 3),
                }
            )
            pending_start = None
    if pending_start is not None:
        silences.append({"start": round(pending_start, 3), "end": None, "duration": None})
    return silences


def compute_suggested_cuts(
    duration: float,
    silences: list[dict],
    pad: float,
    no_trim: bool,
) -> list[dict]:
    """Invert silence intervals into tight padded speech cuts."""
    if duration <= 0.0:
        return []
    if no_trim or not silences:
        return [{"start": 0.0, "end": round(duration, 3)}]

    norm_silences: list[tuple[float, float]] = []
    for s in silences:
        st = max(0.0, float(s["start"]))
        en = duration if s["end"] is None else min(duration, float(s["end"]))
        if en > st:
            norm_silences.append((st, en))
    norm_silences.sort()

    speech: list[tuple[float, float]] = []
    cursor = 0.0
    for s_st, s_en in norm_silences:
        if s_st > cursor:
            speech.append((cursor, s_st))
        cursor = max(cursor, s_en)
    if cursor < duration:
        speech.append((cursor, duration))

    if not speech:
        return [{"start": 0.0, "end": round(duration, 3)}]

    padded: list[list[float]] = []
    for st, en in speech:
        if (en - st) < 0.12:
            continue
        pst = max(0.0, st - pad)
        pen = min(duration, en + pad)
        if padded and pst <= padded[-1][1] + 0.08:
            padded[-1][1] = max(padded[-1][1], pen)
        else:
            padded.append([pst, pen])

    if not padded:
        return [{"start": 0.0, "end": round(duration, 3)}]

    return [{"start": round(st, 3), "end": round(en, 3)} for st, en in padded]


def run_whisper(
    whisper_bin: str,
    wav_path: Path,
    out_dir: Path,
    model: str,
    language: str | None,
) -> Path:
    """Run Whisper CLI with word timestamps and return JSON output path."""
    cmd = [
        whisper_bin,
        str(wav_path),
        "--model",
        model,
        "--word_timestamps",
        "True",
        "--output_format",
        "all",
        "--output_dir",
        str(out_dir),
    ]
    if language:
        cmd.extend(["--language", language])
    subprocess.run(cmd, check=True)
    json_path = out_dir / f"{wav_path.stem}.json"
    if not json_path.exists():
        sys.exit(f"Error: expected Whisper JSON output at {json_path}")
    return json_path


def remap_words(whisper_json: Path, cuts: list[dict]) -> list[dict]:
    """Map Whisper word timestamps onto post-cut timeline coordinates."""
    data = json.loads(whisper_json.read_text(encoding="utf-8-sig"))
    raw_words: list[dict] = []
    for seg in data.get("segments", []):
        for w in seg.get("words", []):
            txt = str(w.get("word", "")).strip()
            if not txt:
                continue
            st = float(w.get("start", 0.0))
            en = float(w.get("end", st + 0.15))
            if en <= st:
                en = st + 0.12
            raw_words.append({"start": st, "end": en, "word": txt})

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
                remapped.append(
                    {
                        "start": round(ns, 3),
                        "end": round(ne, 3),
                        "word": w["word"],
                        "raw_start": round(w["start"], 3),
                        "raw_end": round(w["end"], 3),
                    }
                )
        acc += c_dur
    return remapped


def write_timeline_transcript(words: list[dict], txt_out: Path) -> None:
    """Group remapped words into ~2.5s visual beat lines for fast timeline authoring."""
    lines: list[str] = []
    cur: list[dict] = []
    for w in words:
        if not cur:
            cur.append(w)
            continue
        span = w["end"] - cur[0]["start"]
        gap = w["start"] - cur[-1]["end"]
        cur.append(w)
        if span >= 2.4 or gap > 0.35 or w["word"][-1:] in ".?!":
            st = cur[0]["start"]
            en = cur[-1]["end"]
            phrase = " ".join(item["word"] for item in cur)
            lines.append(f"[{st:06.2f}s -> {en:06.2f}s] {phrase}")
            cur = []
    if cur:
        st = cur[0]["start"]
        en = cur[-1]["end"]
        phrase = " ".join(item["word"] for item in cur)
        lines.append(f"[{st:06.2f}s -> {en:06.2f}s] {phrase}")
    txt_out.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Transcribe commentary voiceover and compute tight silence-trimmed cuts."
    )
    parser.add_argument("input_media", help="Path to user voiceover audio or video.")
    parser.add_argument("--out-dir", required=True, help="Working directory for outputs.")
    parser.add_argument("--model", default="base", help="Whisper model. Default: base.")
    parser.add_argument("--language", default=None, help="Optional language code (e.g. en).")
    parser.add_argument(
        "--silence-db", type=float, default=-35.0, help="Silence dB threshold. Default: -35.0."
    )
    parser.add_argument(
        "--silence-dur",
        type=float,
        default=0.20,
        help="Minimum silence duration to trim (sec). Default: 0.20.",
    )
    parser.add_argument(
        "--pad",
        type=float,
        default=0.04,
        help="Micro-breath pad kept around speech segments (sec). Default: 0.04.",
    )
    parser.add_argument(
        "--no-trim", action="store_true", help="Keep full voiceover without cutting silences."
    )
    args = parser.parse_args()

    media_path = Path(args.input_media).expanduser().resolve()
    if not media_path.exists():
        sys.exit(f"Error: input media not found: {media_path}")

    out_dir = Path(args.out_dir).expanduser().resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    ffmpeg_bin = require_bin("ffmpeg")
    ffprobe_bin = require_bin("ffprobe")
    whisper_bin = require_bin("whisper")

    duration = probe_duration(ffprobe_bin, media_path)
    wav_path = out_dir / f"{media_path.stem}_16k.wav"
    silences = extract_wav_and_silences(
        ffmpeg_bin, media_path, wav_path, args.silence_db, args.silence_dur
    )
    silences_path = out_dir / "silences.json"
    silences_path.write_text(json.dumps(silences, indent=2), encoding="utf-8")

    cuts = compute_suggested_cuts(duration, silences, args.pad, args.no_trim)
    cuts_path = out_dir / "suggested_cuts.json"
    cuts_path.write_text(json.dumps(cuts, indent=2), encoding="utf-8")

    whisper_json = run_whisper(whisper_bin, wav_path, out_dir, args.model, args.language)
    words = remap_words(whisper_json, cuts)

    words_path = out_dir / "timeline_words.json"
    words_path.write_text(json.dumps(words, indent=2), encoding="utf-8")

    transcript_path = out_dir / "timeline_transcript.txt"
    write_timeline_transcript(words, transcript_path)

    trimmed_dur = round(sum(c["end"] - c["start"] for c in cuts), 3)
    summary = {
        "input_media": str(media_path),
        "raw_duration": round(duration, 3),
        "trimmed_duration": trimmed_dur,
        "saved_seconds": round(max(0.0, duration - trimmed_dur), 3),
        "cut_count": len(cuts),
        "word_count": len(words),
        "files": {
            "wav": str(wav_path),
            "silences_json": str(silences_path),
            "suggested_cuts_json": str(cuts_path),
            "whisper_json": str(whisper_json),
            "timeline_words_json": str(words_path),
            "timeline_transcript": str(transcript_path),
        },
    }
    (out_dir / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
