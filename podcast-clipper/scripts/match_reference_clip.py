#!/usr/bin/env python3
"""Match a short-form reference clip against long-form source video(s) and extract clean raw footage."""

from __future__ import annotations

import argparse
import difflib
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

VIDEO_EXTS = {".mp4", ".mkv", ".mov", ".webm", ".m4v"}


def require_bin(name: str) -> str:
    """Return full binary path or exit with a clear message."""
    path = shutil.which(name)
    if not path:
        sys.exit(f"Error: required tool '{name}' was not found on PATH.")
    return path


def format_ts_ms(seconds: float) -> str:
    """Format seconds as HH:MM:SS.mmm."""
    ms_total = max(0, int(round(seconds * 1000)))
    h, rem = divmod(ms_total, 3600 * 1000)
    m, rem = divmod(rem, 60 * 1000)
    s, ms = divmod(rem, 1000)
    return f"{h:02d}:{m:02d}:{s:02d}.{ms:03d}"


def format_srt_ts(seconds: float) -> str:
    """Format seconds as HH:MM:SS,mmm for SRT files."""
    return format_ts_ms(seconds).replace(".", ",")


def normalize_word(word: str) -> str:
    """Normalize a spoken token for robust dialogue matching."""
    return re.sub(r"[^a-z0-9']+", "", word.lower()).strip("'")


def parse_srt_ts(ts_str: str) -> float:
    """Parse HH:MM:SS,mmm or HH:MM:SS.mmm into seconds."""
    m = re.match(r"(\d+):(\d+):(\d+)[,.](\d+)", ts_str.strip())
    if not m:
        return 0.0
    h, m_, s, ms = int(m.group(1)), int(m.group(2)), int(m.group(3)), int(m.group(4).ljust(3, "0")[:3])
    return h * 3600 + m_ * 60 + s + ms / 1000.0


def transcribe_with_faster_whisper(
    media_path: Path,
    model_name: str = "base",
    language: str | None = None,
    vad_filter: bool = False,
) -> dict:
    """Transcribe media using faster-whisper with word-level timestamps."""
    try:
        from faster_whisper import WhisperModel
    except ImportError:
        sys.exit(
            "Error: faster-whisper is not installed. Install with `pip install faster-whisper`."
        )

    model = WhisperModel(model_name, device="cpu", compute_type="int8")
    segments_iter, info = model.transcribe(
        str(media_path),
        language=language,
        word_timestamps=True,
        vad_filter=vad_filter,
    )
    segments = []
    for seg in segments_iter:
        words = []
        if seg.words:
            for w in seg.words:
                words.append(
                    {
                        "word": w.word.strip(),
                        "start": round(float(w.start), 3),
                        "end": round(float(w.end), 3),
                    }
                )
        segments.append(
            {
                "start": round(float(seg.start), 3),
                "end": round(float(seg.end), 3),
                "text": " ".join(seg.text.split()),
                "words": words,
            }
        )
    return {
        "language": getattr(info, "language", language or "en"),
        "segments": segments,
    }


def save_source_transcript_files(source_path: Path, data: dict) -> Path:
    """Save transcript.txt, transcript.srt, and <stem>_whisper.json beside source video."""
    src_dir = source_path.parent
    txt_path = src_dir / "transcript.txt"
    srt_path = src_dir / "transcript.srt"
    json_path = src_dir / f"{source_path.stem}_whisper.json"

    txt_lines = []
    srt_lines = []
    for idx, seg in enumerate(data.get("segments", []), start=1):
        start = float(seg["start"])
        end = float(seg["end"])
        text = seg["text"]
        if not text:
            continue
        txt_lines.append(f"[{format_ts_ms(start)} - {format_ts_ms(end)}] {text}")
        srt_lines.append(f"{idx}\n{format_srt_ts(start)} --> {format_srt_ts(end)}\n{text}\n")

    txt_path.write_text("\n".join(txt_lines) + "\n", encoding="utf-8")
    srt_path.write_text("\n".join(srt_lines), encoding="utf-8")
    json_path.write_text(json.dumps(data, indent=2), encoding="utf-8")
    return json_path


def words_from_whisper_json(json_path: Path) -> list[dict]:
    """Load word-level tokens from a Whisper or faster-whisper JSON file."""
    data = json.loads(json_path.read_text(encoding="utf-8-sig"))
    words: list[dict] = []
    for seg in data.get("segments", []):
        seg_words = seg.get("words") or []
        if seg_words:
            for w in seg_words:
                raw = str(w.get("word", "")).strip()
                norm = normalize_word(raw)
                if norm:
                    words.append(
                        {
                            "raw": raw,
                            "norm": norm,
                            "start": float(w.get("start", seg.get("start", 0.0))),
                            "end": float(w.get("end", seg.get("end", 0.0))),
                        }
                    )
        else:
            tokens = str(seg.get("text", "")).split()
            if not tokens:
                continue
            s0 = float(seg.get("start", 0.0))
            s1 = float(seg.get("end", s0))
            step = (s1 - s0) / max(1, len(tokens))
            for i, tok in enumerate(tokens):
                norm = normalize_word(tok)
                if norm:
                    words.append(
                        {
                            "raw": tok,
                            "norm": norm,
                            "start": round(s0 + i * step, 3),
                            "end": round(s0 + (i + 1) * step, 3),
                        }
                    )
    return words


def words_from_srt(srt_path: Path) -> list[dict]:
    """Parse an SRT file into approximate word-level tokens."""
    content = srt_path.read_text(encoding="utf-8-sig", errors="replace")
    blocks = re.split(r"\r?\n\r?\n+", content.strip())
    words: list[dict] = []
    for block in blocks:
        lines = [ln.strip() for ln in block.splitlines() if ln.strip()]
        if len(lines) < 2:
            continue
        ts_line = lines[1] if "-->" in lines[1] else (lines[0] if "-->" in lines[0] else "")
        if "-->" not in ts_line:
            continue
        start_s, end_s = [parse_srt_ts(p) for p in ts_line.split("-->", 1)]
        text_start_idx = 2 if "-->" in lines[1] else 1
        text = " ".join(lines[text_start_idx:])
        tokens = text.split()
        if not tokens:
            continue
        step = max(0.0, end_s - start_s) / len(tokens)
        for i, tok in enumerate(tokens):
            norm = normalize_word(tok)
            if norm:
                words.append(
                    {
                        "raw": tok,
                        "norm": norm,
                        "start": round(start_s + i * step, 3),
                        "end": round(start_s + (i + 1) * step, 3),
                    }
                )
    return words


def words_from_txt(txt_path: Path) -> list[dict]:
    """Parse [HH:MM:SS - HH:MM:SS] transcript.txt or transcript_segments.txt."""
    words: list[dict] = []
    pat = re.compile(
        r"\[(\d{2}:\d{2}(?::\d{2})?(?:\.\d{1,3})?)\s*-\s*(\d{2}:\d{2}(?::\d{2})?(?:\.\d{1,3})?)\]\s*(?:\([^)]*\)\s*)?(.*)"
    )

    def _to_sec(t: str) -> float:
        parts = t.split(":")
        if len(parts) == 2:
            return int(parts[0]) * 60 + float(parts[1])
        return int(parts[0]) * 3600 + int(parts[1]) * 60 + float(parts[2])

    for line in txt_path.read_text(encoding="utf-8-sig", errors="replace").splitlines():
        m = pat.match(line.strip())
        if not m:
            continue
        s0, s1, text = _to_sec(m.group(1)), _to_sec(m.group(2)), m.group(3).strip()
        tokens = text.split()
        if not tokens:
            continue
        step = max(0.0, s1 - s0) / len(tokens)
        for i, tok in enumerate(tokens):
            norm = normalize_word(tok)
            if norm:
                words.append(
                    {
                        "raw": tok,
                        "norm": norm,
                        "start": round(s0 + i * step, 3),
                        "end": round(s0 + (i + 1) * step, 3),
                    }
                )
    return words


def find_existing_transcript(source_path: Path) -> tuple[Path | None, str | None]:
    """Locate an existing saved transcript for a source video without re-transcribing."""
    src_dir = source_path.parent
    stem = source_path.stem
    candidates = [
        (src_dir / f"{stem}_whisper.json", "json"),
        (src_dir / f"{stem}.json", "json"),
        (src_dir / "transcript" / f"{stem}_16k.json", "json"),
        (src_dir / "transcript" / f"{stem}.json", "json"),
        (src_dir / f"{stem}.srt", "srt"),
        (src_dir / "transcript.srt", "srt"),
        (src_dir / "transcript" / f"{stem}_16k.srt", "srt"),
        (src_dir / "transcript" / "transcript_segments.txt", "txt"),
        (src_dir / "transcript.txt", "txt"),
    ]
    for path, kind in candidates:
        if path.exists() and path.stat().st_size > 0:
            return path, kind
    # Also check any *_whisper.json or *.json in transcript/ subdir
    t_dir = src_dir / "transcript"
    if t_dir.is_dir():
        for p in sorted(t_dir.glob("*.json")):
            if p.name not in {"silences.json", "summary.json"} and p.stat().st_size > 0:
                return p, "json"
    return None, None


def load_source_words(
    source_path: Path,
    model_name: str,
    transcribe_missing: bool,
) -> tuple[list[dict], str]:
    """Load words from an existing transcript, or transcribe once if missing and allowed."""
    t_path, kind = find_existing_transcript(source_path)
    if t_path is not None:
        if kind == "json":
            return words_from_whisper_json(t_path), f"reused:{t_path}"
        if kind == "srt":
            return words_from_srt(t_path), f"reused:{t_path}"
        if kind == "txt":
            return words_from_txt(t_path), f"reused:{t_path}"

    if not transcribe_missing:
        sys.exit(
            f"No existing transcript found for {source_path}. "
            "Pass --transcribe-missing to generate and save one."
        )

    data = transcribe_with_faster_whisper(source_path, model_name=model_name, vad_filter=True)
    saved_json = save_source_transcript_files(source_path, data)
    return words_from_whisper_json(saved_json), f"transcribed_once:{saved_json}"


def match_dialogue_segments(
    ref_words: list[dict],
    src_words: list[dict],
    split_gap_sec: float = 15.0,
    min_block_words: int = 4,
) -> dict:
    """Match reference dialogue words against source words, supporting jump cuts & multi-section edits."""
    if not ref_words or not src_words:
        return {"confidence": 0.0, "segments": [], "matched_word_count": 0}

    ref_norm = [w["norm"] for w in ref_words]
    src_norm = [w["norm"] for w in src_words]

    # Build n-gram index (4-grams, fallback 3-grams) to find candidate anchor regions quickly
    ngram_size = 4 if len(ref_norm) >= 4 else max(1, len(ref_norm))
    src_index: dict[tuple[str, ...], list[int]] = {}
    for i in range(len(src_norm) - ngram_size + 1):
        key = tuple(src_norm[i : i + ngram_size])
        src_index.setdefault(key, []).append(i)

    # Find matching spans via anchor expansion + SequenceMatcher
    matched_ref_flags = [False] * len(ref_norm)
    matched_src_intervals: list[tuple[int, int, int, int]] = []  # (src_i0, src_i1, ref_i0, ref_i1)

    # Scan reference sequentially to handle both single continuous & multi-section edits
    r_idx = 0
    while r_idx <= len(ref_norm) - ngram_size:
        key = tuple(ref_norm[r_idx : r_idx + ngram_size])
        hits = src_index.get(key, [])
        if not hits:
            r_idx += 1
            continue

        best_match = None
        for s_hit in hits:
            # Align a local window around (s_hit, r_idx)
            s_win_start = max(0, s_hit - 30)
            s_win_end = min(len(src_norm), s_hit + len(ref_norm) - r_idx + 60)
            r_win_start = max(0, r_idx - 15)
            r_win_end = len(ref_norm)

            sm = difflib.SequenceMatcher(
                None,
                src_norm[s_win_start:s_win_end],
                ref_norm[r_win_start:r_win_end],
                autojunk=False,
            )
            blocks = [b for b in sm.get_matching_blocks() if b.size >= min_block_words or (b.size >= 2 and len(ref_norm) < 8)]
            if not blocks:
                continue

            # Group blocks that are close in source time
            s0 = s_win_start + blocks[0].a
            s1 = s_win_start + blocks[-1].a + blocks[-1].size - 1
            r0 = r_win_start + blocks[0].b
            r1 = r_win_start + blocks[-1].b + blocks[-1].size - 1
            total_matched = sum(b.size for b in blocks)
            if best_match is None or total_matched > best_match[0]:
                best_match = (total_matched, s0, s1, r0, r1, blocks, s_win_start, r_win_start)

        if best_match is None:
            r_idx += 1
            continue

        _, s0, s1, r0, r1, blocks, s_ws, r_ws = best_match
        # Split into separate segments if internal source time gap > split_gap_sec
        cur_blocks = [blocks[0]]
        for b in blocks[1:]:
            prev_end_t = src_words[s_ws + cur_blocks[-1].a + cur_blocks[-1].size - 1]["end"]
            cur_start_t = src_words[s_ws + b.a]["start"]
            if cur_start_t - prev_end_t > split_gap_sec:
                matched_src_intervals.append(
                    (
                        s_ws + cur_blocks[0].a,
                        s_ws + cur_blocks[-1].a + cur_blocks[-1].size - 1,
                        r_ws + cur_blocks[0].b,
                        r_ws + cur_blocks[-1].b + cur_blocks[-1].size - 1,
                    )
                )
                cur_blocks = [b]
            else:
                cur_blocks.append(b)
        matched_src_intervals.append(
            (
                s_ws + cur_blocks[0].a,
                s_ws + cur_blocks[-1].a + cur_blocks[-1].size - 1,
                r_ws + cur_blocks[0].b,
                r_ws + cur_blocks[-1].b + cur_blocks[-1].size - 1,
            )
        )
        for ri in range(r0, r1 + 1):
            if 0 <= ri < len(matched_ref_flags):
                matched_ref_flags[ri] = True
        r_idx = max(r_idx + 1, r1 + 1)

    # Deduplicate/merge overlapping source intervals
    merged: list[tuple[int, int, int, int]] = []
    for seg in matched_src_intervals:
        s0, s1, r0, r1 = seg
        if merged:
            ps0, ps1, pr0, pr1 = merged[-1]
            gap_t = src_words[s0]["start"] - src_words[ps1]["end"]
            if 0 <= gap_t <= split_gap_sec and s0 >= ps0:
                merged[-1] = (ps0, max(ps1, s1), min(pr0, r0), max(pr1, r1))
                continue
        merged.append(seg)

    segments_out = []
    for s0, s1, r0, r1 in merged:
        start_t = max(0.0, src_words[s0]["start"] - 0.12)
        end_t = src_words[s1]["end"] + 0.15
        excerpt = " ".join(w["raw"] for w in src_words[s0 : s1 + 1])
        ctx_before = " ".join(w["raw"] for w in src_words[max(0, s0 - 6) : s0])
        ctx_after = " ".join(w["raw"] for w in src_words[s1 + 1 : min(len(src_words), s1 + 7)])
        segments_out.append(
            {
                "start_sec": round(start_t, 3),
                "end_sec": round(end_t, 3),
                "start_ts": format_ts_ms(start_t),
                "end_ts": format_ts_ms(end_t),
                "duration_sec": round(end_t - start_t, 2),
                "first_spoken_word": src_words[s0]["raw"],
                "last_spoken_word": src_words[s1]["raw"],
                "ref_start_word": ref_words[r0]["raw"],
                "ref_end_word": ref_words[r1]["raw"],
                "context_before": ctx_before,
                "matched_dialogue": excerpt,
                "context_after": ctx_after,
            }
        )

    matched_count = sum(1 for f in matched_ref_flags if f)
    confidence = round((matched_count / len(ref_norm)) * 100.0, 1) if ref_norm else 0.0
    return {
        "confidence": confidence,
        "matched_word_count": matched_count,
        "total_ref_words": len(ref_norm),
        "segments": segments_out,
    }


def next_unique_output_path(out_dir: Path, base_stem: str, ext: str = ".mp4") -> Path:
    """Return a non-overwriting output path inside out_dir."""
    out_dir.mkdir(parents=True, exist_ok=True)
    candidate = out_dir / f"{base_stem}{ext}"
    if not candidate.exists():
        return candidate
    idx = 2
    while True:
        candidate = out_dir / f"{base_stem}_v{idx:02d}{ext}"
        if not candidate.exists():
            return candidate
        idx += 1


def extract_clean_segment(
    ffmpeg_bin: str,
    source_path: Path,
    start_sec: float,
    end_sec: float,
    output_path: Path,
    stream_copy: bool = False,
) -> None:
    """Extract clean, unedited source footage preserving original resolution, FPS, and audio."""
    duration = max(0.1, end_sec - start_sec)
    if stream_copy:
        cmd = [
            ffmpeg_bin,
            "-y",
            "-ss",
            f"{start_sec:.3f}",
            "-i",
            str(source_path),
            "-t",
            f"{duration:.3f}",
            "-c",
            "copy",
            "-avoid_negative_ts",
            "make_zero",
            str(output_path),
        ]
    else:
        cmd = [
            ffmpeg_bin,
            "-y",
            "-ss",
            f"{start_sec:.3f}",
            "-i",
            str(source_path),
            "-t",
            f"{duration:.3f}",
            "-map",
            "0:v:0",
            "-map",
            "0:a:0?",
            "-c:v",
            "libx264",
            "-crf",
            "14",
            "-preset",
            "fast",
            "-c:a",
            "aac",
            "-b:a",
            "256k",
            "-movflags",
            "+faststart",
            str(output_path),
        ]
    subprocess.run(cmd, check=True, capture_output=True, text=True)


def download_reference_video(url: str, temp_dir: Path) -> Path:
    """Download a reference video into a temporary working folder without modifying it."""
    ytdlp_bin = require_bin("yt-dlp")
    out_tpl = str(temp_dir / "ref_%(id)s.%(ext)s")
    cmd = [
        ytdlp_bin,
        "--no-playlist",
        "-f",
        "bv*+ba/b",
        "--merge-output-format",
        "mp4",
        "-o",
        out_tpl,
        url,
    ]
    subprocess.run(cmd, check=True, capture_output=True, text=True)
    downloaded = [
        p for p in sorted(temp_dir.iterdir())
        if p.is_file() and p.suffix.lower() in VIDEO_EXTS
    ]
    if not downloaded:
        sys.exit(f"Error: yt-dlp finished but no video file was found in {temp_dir}")
    return downloaded[0]


def collect_sources(sources: list[str]) -> list[Path]:
    """Expand file and directory paths into a deduplicated list of source videos."""
    found: list[Path] = []
    seen: set[Path] = set()
    for raw in sources:
        p = Path(raw).expanduser().resolve()
        if p.is_file() and p.suffix.lower() in VIDEO_EXTS:
            if p not in seen:
                found.append(p)
                seen.add(p)
        elif p.is_dir():
            for child in sorted(p.iterdir()):
                if child.is_file() and child.suffix.lower() in VIDEO_EXTS and child not in seen:
                    found.append(child)
                    seen.add(child)
    return found


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Analyze a reference short-form clip, match its dialogue in long-form source video(s), and extract clean unedited footage."
    )
    ref_group = parser.add_mutually_exclusive_group(required=True)
    ref_group.add_argument("--reference", help="Path to a local short-form reference clip.")
    ref_group.add_argument(
        "--reference-url",
        help="Video URL to temporarily download, match, extract, verify, and then delete.",
    )
    parser.add_argument(
        "--keep-temp-ref",
        action="store_true",
        help="Keep the temporary downloaded reference folder (default: delete after verified extraction).",
    )
    parser.add_argument(
        "--source",
        required=True,
        nargs="+",
        help="One or more source video paths or directories containing source videos.",
    )
    parser.add_argument(
        "--out-dir",
        default=None,
        help="Directory for extracted raw clips (default: <matched-source-dir>/clips).",
    )
    parser.add_argument(
        "--model",
        default="base",
        help="Whisper model for reference clip (and missing source transcripts). Default: base.",
    )
    parser.add_argument(
        "--transcribe-missing",
        action="store_true",
        help="Transcribe source video once if no saved transcript exists yet.",
    )
    parser.add_argument(
        "--split-gap",
        type=float,
        default=15.0,
        help="Seconds gap in source video to treat as separate edited sections. Default: 15.0.",
    )
    parser.add_argument(
        "--min-confidence",
        type=float,
        default=35.0,
        help="Minimum confidence (%%) to consider a source video a candidate match. Default: 35.0.",
    )
    parser.add_argument(
        "--stream-copy",
        action="store_true",
        help="Use ffmpeg -c copy (keyframe-snapped) instead of frame-accurate visually lossless extraction.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Match and report timestamps without extracting video files.",
    )
    args = parser.parse_args()

    temp_ref_dir: Path | None = None
    if args.reference_url:
        temp_ref_dir = Path(tempfile.mkdtemp(prefix="ref_match_"))
        ref_path = download_reference_video(args.reference_url, temp_ref_dir)
    else:
        ref_path = Path(args.reference).expanduser().resolve()
        if not ref_path.exists():
            sys.exit(f"Error: reference clip not found: {ref_path}")

    source_paths = [p for p in collect_sources(args.source) if p != ref_path]
    if not source_paths:
        sys.exit("Error: no valid source video files found.")

    ffmpeg_bin = require_bin("ffmpeg")

    # 1. Transcribe reference clip
    ref_data = transcribe_with_faster_whisper(ref_path, model_name=args.model, vad_filter=False)
    ref_words: list[dict] = []
    for seg in ref_data.get("segments", []):
        for w in seg.get("words", []):
            norm = normalize_word(w["word"])
            if norm:
                ref_words.append(
                    {
                        "raw": w["word"],
                        "norm": norm,
                        "start": w["start"],
                        "end": w["end"],
                    }
                )
    ref_transcript = " ".join(seg["text"] for seg in ref_data.get("segments", [])).strip()

    # 2. Match against each source video (reusing saved transcripts)
    candidates = []
    for src_path in source_paths:
        src_words, transcript_status = load_source_words(
            src_path, model_name=args.model, transcribe_missing=args.transcribe_missing
        )
        match = match_dialogue_segments(
            ref_words, src_words, split_gap_sec=args.split_gap
        )
        if match["segments"]:
            candidates.append(
                {
                    "source_video": str(src_path),
                    "transcript_status": transcript_status,
                    **match,
                }
            )

    candidates.sort(key=lambda c: c["confidence"], reverse=True)
    strong_candidates = [c for c in candidates if c["confidence"] >= args.min_confidence]

    ambiguous = len(strong_candidates) > 1 and (
        strong_candidates[0]["confidence"] - strong_candidates[1]["confidence"] < 15.0
    )

    extracted_files: list[str] = []
    if strong_candidates and not ambiguous and not args.dry_run:
        winner = strong_candidates[0]
        src_path = Path(winner["source_video"])
        out_dir = Path(args.out_dir).expanduser().resolve() if args.out_dir else (src_path.parent / "clips")
        total_segs = len(winner["segments"])
        for idx, seg in enumerate(winner["segments"], start=1):
            suffix = f"_seg{idx:02d}" if total_segs > 1 else ""
            out_file = next_unique_output_path(out_dir, f"{ref_path.stem}_raw_match{suffix}")
            extract_clean_segment(
                ffmpeg_bin,
                src_path,
                seg["start_sec"],
                seg["end_sec"],
                out_file,
                stream_copy=args.stream_copy,
            )
            seg["extracted_file"] = str(out_file)
            extracted_files.append(str(out_file))

    cleanup_status = {
        "temp_reference_used": bool(temp_ref_dir),
        "temp_reference_deleted": False,
        "extracted_clips_verified": False,
        "temp_dir": str(temp_ref_dir) if temp_ref_dir else None,
    }
    if extracted_files:
        all_exist = all(Path(f).exists() and Path(f).stat().st_size > 0 for f in extracted_files)
        cleanup_status["extracted_clips_verified"] = all_exist
        if temp_ref_dir and all_exist and not args.keep_temp_ref:
            shutil.rmtree(temp_ref_dir, ignore_errors=False)
            cleanup_status["temp_reference_deleted"] = not temp_ref_dir.exists()

    report = {
        "reference_clip": args.reference_url or str(ref_path),
        "reference_transcript": ref_transcript,
        "ambiguous_multiple_sources": ambiguous,
        "candidates": candidates,
        "extracted_files": extracted_files,
        "cleanup_status": cleanup_status,
    }
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
