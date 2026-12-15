#!/usr/bin/env python3
"""Generate YouTube Shorts commentary voiceovers via ElevenLabs REST API (stdlib only)."""

from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parent.parent
VOICE_CONFIG_PATH = SKILL_ROOT / "assets" / "voice_config.json"
BASE_URL = "https://api.elevenlabs.io/v1"


def get_api_key() -> str:
    """Read ELEVENLABS_API_KEY from env or Windows HKCU\\Environment registry."""
    key = os.environ.get("ELEVENLABS_API_KEY", "").strip()
    if key:
        return key
    try:
        import winreg

        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as reg_key:
            val, _ = winreg.QueryValueEx(reg_key, "ELEVENLABS_API_KEY")
            if str(val).strip():
                return str(val).strip()
    except OSError:
        pass
    sys.exit(
        "Error: ELEVENLABS_API_KEY is not set. Set it with:\n"
        '  [Environment]::SetEnvironmentVariable("ELEVENLABS_API_KEY", "<key>", "User")'
    )


def api_request(
    method: str,
    endpoint: str,
    api_key: str,
    payload: dict | None = None,
    accept: str = "application/json",
) -> bytes:
    """Execute an ElevenLabs API request and return raw response bytes."""
    url = f"{BASE_URL}{endpoint}"
    headers = {"xi-api-key": api_key, "Accept": accept}
    data = None
    if payload is not None:
        headers["Content-Type"] = "application/json"
        data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            return resp.read()
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        sys.exit(f"ElevenLabs API HTTP {exc.code} on {endpoint}: {body}")
    except urllib.error.URLError as exc:
        sys.exit(f"ElevenLabs network error on {endpoint}: {exc.reason}")


def fetch_voices(api_key: str) -> list[dict]:
    """Fetch voices available in the user's ElevenLabs account."""
    raw = api_request("GET", "/voices", api_key)
    return json.loads(raw.decode("utf-8")).get("voices", [])


def fetch_shared_voices(api_key: str, search: str) -> list[dict]:
    """Search ElevenLabs Voice Library shared voices."""
    q = urllib.parse.urlencode({"search": search, "page_size": 15})
    raw = api_request("GET", f"/shared-voices?{q}", api_key)
    return json.loads(raw.decode("utf-8")).get("voices", [])


def resolve_voice(api_key: str, voice_arg: str) -> tuple[str, str]:
    """Resolve voice name, saved config, or 20-char voice ID into (voice_id, voice_name)."""
    if VOICE_CONFIG_PATH.exists():
        try:
            cfg = json.loads(VOICE_CONFIG_PATH.read_text(encoding="utf-8-sig"))
            saved_name = str(cfg.get("voice_name", ""))
            saved_id = str(cfg.get("voice_id", ""))
            if saved_id and (
                voice_arg.lower() == saved_name.lower() or voice_arg.lower() in saved_name.lower()
            ):
                return saved_id, saved_name
        except Exception:
            pass

    if len(voice_arg) >= 18 and voice_arg.isalnum():
        return voice_arg, voice_arg

    voices = fetch_voices(api_key)
    q = voice_arg.strip().lower()
    for v in voices:
        if str(v.get("name", "")).strip().lower() == q:
            return v["voice_id"], v["name"]
    for v in voices:
        if q in str(v.get("name", "")).strip().lower():
            return v["voice_id"], v["name"]

    shared = fetch_shared_voices(api_key, voice_arg)
    for v in shared:
        if q in str(v.get("name", "")).strip().lower():
            return v["voice_id"], v["name"]

    sys.exit(f"Error: could not find ElevenLabs voice matching '{voice_arg}'. Run --list-voices.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate voiceover MP3 via ElevenLabs.")
    parser.add_argument("--text", default=None, help="Script text to synthesize.")
    parser.add_argument("--script-file", default=None, help="Path to UTF-8 text script file.")
    parser.add_argument("--output", default=None, help="Output .mp3 file path.")
    parser.add_argument("--voice", default="Adam", help="Voice name or ID. Default: Adam.")
    parser.add_argument(
        "--model-id", default="eleven_multilingual_v2", help="ElevenLabs model_id."
    )
    parser.add_argument("--speed", type=float, default=1.05, help="Speech speed (0.7-1.2).")
    parser.add_argument("--stability", type=float, default=0.45, help="Voice stability.")
    parser.add_argument("--similarity", type=float, default=0.78, help="Similarity boost.")
    parser.add_argument("--style", type=float, default=0.35, help="Style exaggeration.")
    parser.add_argument("--list-voices", action="store_true", help="List available voices.")
    parser.add_argument("--search", default=None, help="Filter/search voices by keyword.")
    args = parser.parse_args()

    api_key = get_api_key()

    if args.list_voices:
        voices = fetch_voices(api_key)
        q = (args.search or "").strip().lower()
        print("=== Account Voices ===")
        for v in voices:
            name = str(v.get("name", ""))
            labels = v.get("labels", {})
            if q and q not in name.lower() and q not in json.dumps(labels).lower():
                continue
            print(f"{v['voice_id']} | {name} | {labels}")
        if args.search:
            shared = fetch_shared_voices(api_key, args.search)
            print("=== Shared Voice Library ===")
            for v in shared:
                print(f"{v.get('voice_id')} | {v.get('name')} | {v.get('category')} | {v.get('description', '')[:80]}")
        return

    text = args.text
    if not text and args.script_file:
        sp = Path(args.script_file).expanduser().resolve()
        if not sp.exists():
            sys.exit(f"Error: script file not found: {sp}")
        text = sp.read_text(encoding="utf-8-sig").strip()
    if not text or not args.output:
        sys.exit("Error: provide --text (or --script-file) and --output, or use --list-voices.")

    voice_id, voice_name = resolve_voice(api_key, args.voice)
    payload = {
        "text": text,
        "model_id": args.model_id,
        "voice_settings": {
            "stability": args.stability,
            "similarity_boost": args.similarity,
            "style": args.style,
            "use_speaker_boost": True,
            "speed": args.speed,
        },
    }
    audio_bytes = api_request(
        "POST", f"/text-to-speech/{voice_id}", api_key, payload=payload, accept="audio/mpeg"
    )
    out_path = Path(args.output).expanduser().resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_bytes(audio_bytes)

    print(
        json.dumps(
            {
                "output": str(out_path),
                "voice_name": voice_name,
                "voice_id": voice_id,
                "bytes": len(audio_bytes),
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
