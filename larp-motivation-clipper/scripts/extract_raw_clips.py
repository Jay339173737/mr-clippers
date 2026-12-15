#!/usr/bin/env python3
"""
TJR Raw Motivation Clip Finder - Helper CLI
Downloads source video, transcribes with word-level timestamps, and extracts
100% unedited raw video clips (no subtitles, no music, no effects, no crops).
"""

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path

DEFAULT_BASE_DIR = Path(r"E:\Creatives\02_Projects\TJR_Lifestyle_And_Motivation\TJR_Raw_Clips")


def sanitize_filename(name: str, max_len: int = 80) -> str:
    cleaned = re.sub(r'[<>:"/\\|?*]+', "", name)
    cleaned = re.sub(r"\s+", "_", cleaned.strip())
    cleaned = re.sub(r"_+", "_", cleaned)
    return cleaned[:max_len].strip("_") or "TJR_Video"


def format_ts(seconds: float) -> str:
    seconds = max(0.0, float(seconds))
    mins = int(seconds // 60)
    secs = seconds % 60
    return f"{mins:02d}:{secs:05.2f}"


def parse_ts(ts) -> float:
    if isinstance(ts, (int, float)):
        return float(ts)
    s = str(ts).strip()
    parts = s.split(":")
    if len(parts) == 1:
        return float(parts[0])
    if len(parts) == 2:
        return int(parts[0]) * 60 + float(parts[1])
    if len(parts) == 3:
        return int(parts[0]) * 3600 + int(parts[1]) * 60 + float(parts[2])
    raise ValueError(f"Unsupported timestamp format: {ts}")


def cmd_download(args):
    url = args.url
    # Fetch video title first
    probe = subprocess.run(
        ["yt-dlp", "--no-update", "--skip-download", "--print", "%(title)s", url],
        capture_output=True,
        text=True,
        check=True,
    )
    title = probe.stdout.strip().splitlines()[-1]
    folder_name = sanitize_filename(title)
    project_dir = Path(args.base_dir) / folder_name
    source_dir = project_dir / "source"
    clips_dir = project_dir / "clips"
    source_dir.mkdir(parents=True, exist_ok=True)
    clips_dir.mkdir(parents=True, exist_ok=True)

    out_template = str(source_dir / "source_video.%(ext)s")
    cmd = [
        "yt-dlp",
        "--no-update",
        "-f",
        "bestvideo[vcodec^=avc1][ext=mp4]+bestaudio[ext=m4a]/bestvideo[ext=mp4]+bestaudio[ext=m4a]/best",
        "--merge-output-format",
        "mp4",
        "-o",
        out_template,
        url,
    ]
    print(f"[download] Title: {title}")
    print(f"[download] Project dir: {project_dir}")
    subprocess.run(cmd, check=True)

    video_path = source_dir / "source_video.mp4"
    print(f"[download] Saved: {video_path}")
    return str(video_path)


def cmd_transcribe(args):
    video_path = Path(args.video)
    if not video_path.exists():
        sys.exit(f"Video not found: {video_path}")

    out_dir = video_path.parent
    wav_path = out_dir / "audio_16k.wav"

    # Extract 16kHz mono WAV for fast, accurate transcription
    print(f"[transcribe] Extracting audio to {wav_path} ...")
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-i",
            str(video_path),
            "-vn",
            "-acodec",
            "pcm_s16le",
            "-ar",
            "16000",
            "-ac",
            "1",
            str(wav_path),
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )

    segments_data = []
    backend = None

    try:
        from faster_whisper import WhisperModel

        backend = "faster_whisper"
        device = args.device
        compute_type = "int8" if device == "cpu" else "float16"
        print(f"[transcribe] Using faster-whisper ({args.model}, device={device}, compute={compute_type}) ...")
        model = WhisperModel(args.model, device=device, compute_type=compute_type)
        segs, info = model.transcribe(
            str(wav_path),
            language="en",
            word_timestamps=True,
            vad_filter=True,
        )
        for seg in segs:
            words = []
            if seg.words:
                for w in seg.words:
                    words.append(
                        {
                            "word": w.word,
                            "start": round(w.start, 3),
                            "end": round(w.end, 3),
                        }
                    )
            segments_data.append(
                {
                    "id": seg.id,
                    "start": round(seg.start, 3),
                    "end": round(seg.end, 3),
                    "text": seg.text.strip(),
                    "words": words,
                }
            )
    except ImportError:
        try:
            import whisper

            backend = "openai_whisper"
            print(f"[transcribe] Using openai-whisper ({args.model}) ...")
            model = whisper.load_model(args.model)
            result = model.transcribe(str(wav_path), language="en", word_timestamps=True)
            for seg in result.get("segments", []):
                words = []
                for w in seg.get("words", []):
                    words.append(
                        {
                            "word": w["word"],
                            "start": round(float(w["start"]), 3),
                            "end": round(float(w["end"]), 3),
                        }
                    )
                segments_data.append(
                    {
                        "id": seg["id"],
                        "start": round(float(seg["start"]), 3),
                        "end": round(float(seg["end"]), 3),
                        "text": seg["text"].strip(),
                        "words": words,
                    }
                )
        except ImportError:
            sys.exit(
                "Neither faster-whisper nor openai-whisper is installed. "
                "Install one with: pip install faster-whisper"
            )

    json_path = out_dir / "transcript.json"
    txt_path = out_dir / "transcript.txt"

    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(
            {"backend": backend, "video": str(video_path), "segments": segments_data},
            f,
            indent=2,
            ensure_ascii=False,
        )

    lines = []
    for seg in segments_data:
        lines.append(f"[{format_ts(seg['start'])} - {format_ts(seg['end'])}] {seg['text']}")
    with open(txt_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")

    # Clean up temporary wav
    if wav_path.exists():
        wav_path.unlink()

    print(f"[transcribe] Done ({len(segments_data)} segments).")
    print(f"[transcribe] JSON: {json_path}")
    print(f"[transcribe] TXT:  {txt_path}")


def cmd_extract(args):
    video_path = Path(args.video)
    manifest_path = Path(args.manifest)
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    with open(manifest_path, "r", encoding="utf-8") as f:
        clips = json.load(f)

    results = []
    for clip in clips:
        num = int(clip["number"])
        title = clip["title"]
        start_s = parse_ts(clip["start"])
        end_s = parse_ts(clip["end"])
        duration = round(end_s - start_s, 3)
        if duration <= 0:
            raise ValueError(f"Invalid clip duration for CLIP {num:02d}: {start_s} -> {end_s}")

        slug = sanitize_filename(title, max_len=50)
        out_file = out_dir / f"CLIP_{num:02d}_{slug}.mp4"

        if getattr(args, "skip_existing", False) and out_file.exists() and out_file.stat().st_size > 100_000:
            size_mb = out_file.stat().st_size / (1024 * 1024)
            print(f"[extract] CLIP {num:02d}: skipping existing ({out_file.name}, {size_mb:.2f} MB)")
            results.append(
                {
                    "number": num,
                    "title": title,
                    "file": str(out_file),
                    "duration": duration,
                    "size_mb": round(size_mb, 2),
                }
            )
            continue

        # Frame-accurate raw extraction: NO video/audio filters, NO crops, NO overlays.
        # Re-encodes at visually lossless CRF 18 (superfast) with original audio quality so cuts
        # are exact to the millisecond with zero keyframe drift or frozen start frames.
        cmd = [
            "ffmpeg",
            "-y",
            "-ss",
            f"{start_s:.3f}",
            "-i",
            str(video_path),
            "-t",
            f"{duration:.3f}",
            "-map",
            "0:v:0",
            "-map",
            "0:a:0",
            "-c:v",
            "libx264",
            "-preset",
            "superfast",
            "-crf",
            "18",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            "-movflags",
            "+faststart",
            str(out_file),
        ]
        print(f"[extract] CLIP {num:02d}: {format_ts(start_s)} -> {format_ts(end_s)} ({duration:.2f}s) -> {out_file.name}")
        subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

        size_mb = out_file.stat().st_size / (1024 * 1024)
        results.append(
            {
                "number": num,
                "title": title,
                "file": str(out_file),
                "duration": duration,
                "size_mb": round(size_mb, 2),
            }
        )

    print(f"[extract] Extracted {len(results)} raw clips successfully.")
    for r in results:
        print(f"  - CLIP {r['number']:02d}: {r['file']} ({r['duration']:.1f}s, {r['size_mb']} MB)")


def main():
    parser = argparse.ArgumentParser(description="TJR Raw Motivation Clip Finder CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    p_dl = sub.add_parser("download", help="Download a TJR YouTube video")
    p_dl.add_argument("--url", required=True, help="YouTube video URL")
    p_dl.add_argument("--base-dir", default=str(DEFAULT_BASE_DIR), help="Base output directory")
    p_dl.set_defaults(func=cmd_download)

    p_tr = sub.add_parser("transcribe", help="Transcribe source video with word timestamps")
    p_tr.add_argument("--video", required=True, help="Path to source video")
    p_tr.add_argument("--model", default="base.en", help="Whisper model size (default: base.en)")
    p_tr.add_argument("--device", default="cpu", help="Device: cpu or cuda (default: cpu)")
    p_tr.set_defaults(func=cmd_transcribe)

    p_ex = sub.add_parser("extract", help="Extract raw unedited clips from manifest JSON")
    p_ex.add_argument("--video", required=True, help="Path to source video")
    p_ex.add_argument("--manifest", required=True, help="Path to clips manifest JSON")
    p_ex.add_argument("--out-dir", required=True, help="Directory to save raw clips")
    p_ex.add_argument("--skip-existing", action="store_true", help="Skip clips that already exist and are non-empty")
    p_ex.set_defaults(func=cmd_extract)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
