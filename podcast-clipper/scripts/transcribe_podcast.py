#!/usr/bin/env python3
"""Transcribe a long-form podcast and detect silence gaps using ffmpeg + whisper."""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path


def format_ts(seconds: float) -> str:
    """Format seconds as HH:MM:SS or MM:SS."""
    total = max(0, int(round(seconds)))
    h, rem = divmod(total, 3600)
    m, s = divmod(rem, 60)
    return f"{h:02d}:{m:02d}:{s:02d}" if h > 0 else f"{m:02d}:{s:02d}"


def require_bin(name: str) -> str:
    """Return full binary path or exit with a clear message."""
    path = shutil.which(name)
    if not path:
        sys.exit(f"Error: required tool '{name}' was not found on PATH.")
    return path


def probe_media(ffprobe_bin: str, media_path: Path) -> dict:
    """Probe media metadata using ffprobe."""
    cmd = [
        ffprobe_bin,
        "-v",
        "error",
        "-show_format",
        "-show_streams",
        "-of",
        "json",
        str(media_path),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, check=True)
    return json.loads(res.stdout)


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
    return silences


def run_whisper(
    whisper_bin: str,
    wav_path: Path,
    out_dir: Path,
    model: str,
    language: str | None,
) -> Path:
    """Run Whisper CLI with word timestamps and return the generated JSON path."""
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


def write_compact_transcript(whisper_json: Path, txt_out: Path) -> int:
    """Write [HH:MM:SS - HH:MM:SS] lines for fast viral moment scanning."""
    data = json.loads(whisper_json.read_text(encoding="utf-8"))
    segments = data.get("segments", [])
    lines = []
    for seg in segments:
        start = float(seg.get("start", 0.0))
        end = float(seg.get("end", 0.0))
        text = " ".join(str(seg.get("text", "")).split())
        if text:
            lines.append(f"[{format_ts(start)} - {format_ts(end)}] ({start:.2f}s->{end:.2f}s) {text}")
    txt_out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return len(segments)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Transcribe a podcast and detect dead-air silence intervals."
    )
    parser.add_argument("input_media", help="Path to source podcast video or audio.")
    parser.add_argument(
        "--out-dir",
        required=True,
        help="Directory to write WAV, transcript files, and silence report.",
    )
    parser.add_argument(
        "--model",
        default="base",
        help="Whisper model name (tiny, base, small, medium, turbo). Default: base.",
    )
    parser.add_argument(
        "--language",
        default=None,
        help="Optional spoken language code (e.g., en) to skip auto-detection.",
    )
    parser.add_argument(
        "--silence-db",
        type=float,
        default=-35.0,
        help="Silence threshold in dB. Default: -35.0.",
    )
    parser.add_argument(
        "--silence-dur",
        type=float,
        default=0.45,
        help="Minimum silence duration in seconds. Default: 0.45.",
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

    probe = probe_media(ffprobe_bin, media_path)
    duration = float(probe.get("format", {}).get("duration", 0.0))

    wav_path = out_dir / f"{media_path.stem}_16k.wav"
    silences = extract_wav_and_silences(
        ffmpeg_bin, media_path, wav_path, args.silence_db, args.silence_dur
    )
    (out_dir / "silences.json").write_text(
        json.dumps(silences, indent=2), encoding="utf-8"
    )

    whisper_json = run_whisper(
        whisper_bin, wav_path, out_dir, args.model, args.language
    )
    seg_txt = out_dir / "transcript_segments.txt"
    seg_count = write_compact_transcript(whisper_json, seg_txt)

    summary = {
        "input_media": str(media_path),
        "duration_seconds": round(duration, 2),
        "duration_formatted": format_ts(duration),
        "silence_count": len(silences),
        "whisper_model": args.model,
        "segment_count": seg_count,
        "files": {
            "wav": str(wav_path),
            "silences_json": str(out_dir / "silences.json"),
            "whisper_json": str(whisper_json),
            "transcript_segments": str(seg_txt),
        },
    }
    (out_dir / "summary.json").write_text(
        json.dumps(summary, indent=2), encoding="utf-8"
    )
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
