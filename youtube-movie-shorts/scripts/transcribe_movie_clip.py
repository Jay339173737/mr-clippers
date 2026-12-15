#!/usr/bin/env python3
"""Transcribe original movie scene dialogue with Whisper and detect optional dead air."""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

SCENE_MAX_SECONDS = 90.0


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
    start_sec: float | None,
    end_sec: float | None,
) -> list[dict]:
    """Extract 16kHz mono WAV (optionally sliced) and detect silence intervals."""
    cmd = [ffmpeg_bin, "-y"]
    if start_sec is not None and start_sec > 0:
        cmd.extend(["-ss", f"{start_sec:.3f}"])
    if end_sec is not None and end_sec > 0:
        cmd.extend(["-to", f"{end_sec:.3f}"])
    cmd.extend(
        [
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
    )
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
    trim: bool,
) -> list[dict]:
    """Return full-clip cut by default, or invert long silences when --trim is enabled."""
    if duration <= 0.0:
        return []
    if not trim or not silences:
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
        if (en - st) < 0.2:
            continue
        pst = max(0.0, st - pad)
        pen = min(duration, en + pad)
        if padded and pst <= padded[-1][1] + 0.12:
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


def fmt_mmss(sec: float) -> str:
    """Format seconds as MM:SS.cc for readable movie scene logs."""
    m = int(sec // 60)
    s = sec - m * 60
    return f"{m:02d}:{s:05.2f}"


def write_dialogue_transcript(whisper_json: Path, txt_out: Path, offset: float) -> tuple[int, list[dict]]:
    """Write readable timestamped dialogue lines and extract flat word list."""
    data = json.loads(whisper_json.read_text(encoding="utf-8-sig"))
    lines: list[str] = []
    words: list[dict] = []
    for seg in data.get("segments", []):
        st = float(seg.get("start", 0.0)) + offset
        en = float(seg.get("end", st)) + offset
        txt = str(seg.get("text", "")).strip()
        if txt:
            lines.append(f"[{fmt_mmss(st)} -> {fmt_mmss(en)}] ({st:07.2f}s) {txt}")
        for w in seg.get("words", []):
            wt = str(w.get("word", "")).strip()
            if not wt:
                continue
            ws = float(w.get("start", 0.0)) + offset
            we = float(w.get("end", ws + 0.15)) + offset
            if we <= ws:
                we = ws + 0.12
            words.append({"start": round(ws, 3), "end": round(we, 3), "word": wt})

    txt_out.write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")
    return len(lines), words


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Transcribe original movie clip dialogue with Whisper word timestamps."
    )
    parser.add_argument("input_media", help="Path to movie clip or full movie video.")
    parser.add_argument("--out-dir", required=True, help="Working directory for outputs.")
    parser.add_argument("--model", default="base", help="Whisper model. Default: base.")
    parser.add_argument("--language", default=None, help="Optional language code (e.g. en).")
    parser.add_argument("--start", type=float, default=None, help="Optional start time (sec).")
    parser.add_argument("--end", type=float, default=None, help="Optional end time (sec).")
    parser.add_argument(
        "--silence-db", type=float, default=-38.0, help="Silence dB threshold. Default: -38.0."
    )
    parser.add_argument(
        "--silence-dur",
        type=float,
        default=1.2,
        help="Minimum silence duration to detect (sec). Default: 1.2.",
    )
    parser.add_argument(
        "--pad",
        type=float,
        default=0.18,
        help="Cinematic breath pad kept around cuts when --trim is set. Default: 0.18.",
    )
    parser.add_argument(
        "--trim",
        action="store_true",
        help="Trim detected long silences into suggested_cuts.json (off by default to preserve cinematic pacing).",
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

    full_duration = probe_duration(ffprobe_bin, media_path)
    wav_path = out_dir / f"{media_path.stem}_16k.wav"
    silences = extract_wav_and_silences(
        ffmpeg_bin,
        media_path,
        wav_path,
        args.silence_db,
        args.silence_dur,
        args.start,
        args.end,
    )
    wav_duration = probe_duration(ffprobe_bin, wav_path)

    silences_path = out_dir / "silences.json"
    silences_path.write_text(json.dumps(silences, indent=2), encoding="utf-8")

    cuts = compute_suggested_cuts(wav_duration, silences, args.pad, args.trim)
    cuts_path = out_dir / "suggested_cuts.json"
    cuts_path.write_text(json.dumps(cuts, indent=2), encoding="utf-8")

    whisper_json = run_whisper(whisper_bin, wav_path, out_dir, args.model, args.language)
    offset = float(args.start or 0.0)
    transcript_path = out_dir / "dialogue_transcript.txt"
    seg_count, words = write_dialogue_transcript(whisper_json, transcript_path, offset)

    words_path = out_dir / "dialogue_words.json"
    words_path.write_text(json.dumps(words, indent=2), encoding="utf-8")

    summary = {
        "input_media": str(media_path),
        "raw_duration": round(full_duration, 3),
        "transcribed_duration": round(wav_duration, 3),
        "auto_mode": "extract" if full_duration > SCENE_MAX_SECONDS else "scene",
        "segment_count": seg_count,
        "word_count": len(words),
        "silence_count": len(silences),
        "files": {
            "wav": str(wav_path),
            "silences_json": str(silences_path),
            "suggested_cuts_json": str(cuts_path),
            "whisper_json": str(whisper_json),
            "dialogue_words_json": str(words_path),
            "dialogue_transcript": str(transcript_path),
        },
    }
    (out_dir / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
