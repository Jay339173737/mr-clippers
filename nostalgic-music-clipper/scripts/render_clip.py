"""
Nostalgic Music Clipper — Reusable 1080p Renderer
Builds center-stacked lowercase progressive-highlight ASS captions (Arial Narrow)
and renders with true-RGB 35mm / retro analog film textures (-tune grain).

Usage:
    python render_clip.py <jobs.json>

JSON format (list of job objects):
[
  {
    "source": "C:\\Users\\jayro\\Downloads\\musci\\sources\\song.mp4",
    "output": "C:\\Users\\jayro\\Downloads\\musci\\clips\\song_clip.mp4",
    "ass_path": "C:\\path\\to\\song.ass",
    "start": 19.6,
    "duration": 55.0,
    "look": "35mm",
    "phrases": [
      {
        "end": 5.2,
        "words": [["you", 1.2], ["would", 1.6], ["not", 2.0]]
      }
    ]
  }
]
"""

import json
import os
import subprocess
import sys

ASS_HEADER = """[Script Info]
ScriptType: v4.00+
PlayResX: 1920
PlayResY: 1080
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Stacked,Arial Narrow,86,&H00FFFFFF,&H90FFFFFF,&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,0,0,5,60,60,40,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""


def fmt_time(sec: float) -> str:
    sec = max(0.0, sec)
    h = int(sec // 3600)
    m = int((sec % 3600) // 60)
    s = sec % 60
    return f"{h}:{m:02d}:{s:05.2f}"


def normalize_word(w: str) -> str:
    w = w.strip().strip('.,!?;:"')
    low = w.lower()
    if low in ("i", "i'm", "i'd", "i'll", "i've"):
        return "I" + low[1:]
    return low


def build_ass(phrases: list, ass_path: str) -> None:
    lines = [ASS_HEADER.strip()]
    for ph in phrases:
        words = [(normalize_word(t), float(st)) for t, st in ph["words"] if normalize_word(t)]
        if not words:
            continue
        ph_end = float(ph["end"])
        for i in range(len(words)):
            seg_start = words[i][1]
            seg_end = words[i + 1][1] if i + 1 < len(words) else ph_end
            if seg_end <= seg_start:
                seg_end = seg_start + 0.05
            parts = []
            for j, (w_txt, _) in enumerate(words):
                alpha = r"\1a&H00&" if j <= i else r"\1a&H90&"
                parts.append(r"{\1c&HFFFFFF&" + alpha + "}" + w_txt)
            text = r"\N".join(parts)
            lines.append(
                f"Dialogue: 0,{fmt_time(seg_start)},{fmt_time(seg_end)},Stacked,,0,0,0,,{text}"
            )
    os.makedirs(os.path.dirname(os.path.abspath(ass_path)), exist_ok=True)
    with open(ass_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")


def build_filter_complex(look: str, ass_esc: str) -> str:
    base_scale = "scale=1920:1080:force_original_aspect_ratio=increase:flags=lanczos,crop=1920:1080"
    if look == "clean":
        return f"[0:v]{base_scale},ass='{ass_esc}'[v]"
    if look == "retro":
        return (
            f"[0:v]{base_scale},format=gbrp,split=2[base][hi];"
            "[hi]lutrgb=r='if(gt(val,155),val,0)':g='if(gt(val,155),val,0)':b='if(gt(val,155),val,0)',"
            "gblur=sigma=24,colorbalance=rh=0.25:gh=0.20:bh=-0.18[glow];"
            "[base][glow]blend=all_mode=screen:all_opacity=0.40,"
            "curves=r='0/0.07 0.5/0.53 1/0.97':g='0/0.03 0.5/0.50 1/0.95':b='0/0.08 0.5/0.43 1/0.82',"
            "rgbashift=rh=-3:bh=3:rv=1:bv=-1,"
            "format=yuv420p,"
            "scale=960:540:flags=bilinear,noise=c0s=24:c1s=12:c2s=12:allf=t+u,scale=1920:1080:flags=lanczos,"
            f"vignette=PI/3.8,ass='{ass_esc}'[v]"
        )
    # Default: 35mm Kodak ISO 800
    return (
        f"[0:v]{base_scale},format=gbrp,split=2[base][hi];"
        "[hi]lutrgb=r='if(gt(val,155),val,0)':g='if(gt(val,155),val,0)':b='if(gt(val,155),val,0)',"
        "gblur=sigma=28,colorbalance=rh=0.30:gh=0.12:bh=-0.15[glow];"
        "[base][glow]blend=all_mode=screen:all_opacity=0.45,"
        "curves=r='0/0.02 0.5/0.51 1/0.97':g='0/0.04 0.5/0.50 1/0.95':b='0/0.055 0.5/0.46 1/0.88',"
        "rgbashift=rh=-2:bh=2,"
        "format=yuv420p,"
        "scale=960:540:flags=bilinear,noise=c0s=22:c1s=10:c2s=10:allf=t+u,scale=1920:1080:flags=lanczos,"
        f"vignette=PI/4,ass='{ass_esc}'[v]"
    )


def render_job(job: dict) -> None:
    src = job["source"]
    out = job["output"]
    ass_path = job["ass_path"]
    start = float(job["start"])
    duration = min(58.0, float(job["duration"]))
    look = job.get("look", "35mm")

    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    build_ass(job["phrases"], ass_path)

    ass_esc = ass_path.replace("\\", "/").replace(":", r"\:")
    fade_st = max(0.0, duration - 0.50)

    cmd = [
        "ffmpeg", "-y", "-v", "error",
        "-ss", f"{start:.3f}",
        "-t", f"{duration:.3f}",
        "-i", src,
        "-filter_complex", build_filter_complex(look, ass_esc),
        "-map", "[v]", "-map", "0:a",
        "-af", f"afade=t=out:st={fade_st:.3f}:d=0.50",
        "-c:v", "libx264", "-crf", "19", "-preset", "veryfast",
    ]
    if look != "clean":
        cmd += ["-tune", "grain"]
    cmd += [
        "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "192k",
        "-movflags", "+faststart",
        out,
    ]
    print(f"Rendering ({look}, {duration:.1f}s): {out}", flush=True)
    subprocess.run(cmd, check=True)
    print(f"Done: {out}", flush=True)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python render_clip.py <jobs.json>")
        sys.exit(1)
    jobs = json.load(open(sys.argv[1], encoding="utf-8"))
    for j in jobs:
        render_job(j)
