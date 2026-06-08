from __future__ import annotations

import argparse
import json
from collections.abc import Sequence
from pathlib import Path
from typing import Any
from urllib.parse import urljoin

import httpx


def gateway_endpoint(gateway_url: str, path: str) -> str:
    return f"{gateway_url.rstrip('/')}/{path.lstrip('/')}"


def resolve_audio_url(gateway_url: str, audio_url: str) -> str:
    if audio_url.startswith("/"):
        return urljoin(f"{gateway_url.rstrip('/')}/", audio_url.lstrip("/"))
    return audio_url


def synthesize_default_tts(
    gateway_url: str,
    text: str,
    language: str,
    voice_id: str | None,
    audio_format: str,
    timeout_s: float,
) -> dict[str, Any]:
    payload = {
        "text": text,
        "language": language,
        "format": audio_format,
    }
    if voice_id:
        payload["voice_id"] = voice_id

    response = httpx.post(
        gateway_endpoint(gateway_url, "/speech/v1/tts"),
        json=payload,
        timeout=timeout_s,
    )
    response.raise_for_status()
    return response.json()


def download_audio(gateway_url: str, audio_url: str, output_path: Path, timeout_s: float) -> None:
    response = httpx.get(resolve_audio_url(gateway_url, audio_url), timeout=timeout_s)
    response.raise_for_status()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_bytes(response.content)


def transcribe_audio(gateway_url: str, audio_path: Path, content_type: str, timeout_s: float) -> dict[str, Any]:
    with audio_path.open("rb") as handle:
        response = httpx.post(
            gateway_endpoint(gateway_url, "/speech/v1/stt/transcriptions"),
            data={"mode": "final"},
            files={"audio": (audio_path.name, handle, content_type)},
            timeout=timeout_s,
        )
    response.raise_for_status()
    return response.json()


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run a TTS-default plus STT roundtrip smoke through the gateway.")
    parser.add_argument("--gateway-url", default="http://127.0.0.1:8088", help="Public gateway base URL.")
    parser.add_argument("--text", default="Hello from the Goteverse speech service.", help="Text to synthesize.")
    parser.add_argument("--language", default="en-US", help="TTS language tag.")
    parser.add_argument("--voice-id", help="Optional Chatterbox voice id from the local voice manifest.")
    parser.add_argument("--format", choices=["wav", "ogg_opus"], default="wav", help="Generated audio format.")
    parser.add_argument("--expected-engine", default="chatterbox", help="Expected default TTS engine.")
    parser.add_argument("--timeout-s", type=float, default=180.0, help="Request timeout.")
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("reports/local/speech-roundtrip-tts.wav"),
        help="Path for the generated TTS audio.",
    )
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv)
    tts = synthesize_default_tts(
        gateway_url=args.gateway_url,
        text=args.text,
        language=args.language,
        voice_id=args.voice_id,
        audio_format=args.format,
        timeout_s=args.timeout_s,
    )
    if tts.get("engine") != args.expected_engine:
        print(
            json.dumps(
                {
                    "ok": False,
                    "error": f"expected TTS engine {args.expected_engine}, got {tts.get('engine')}",
                    "tts": tts,
                },
                indent=2,
                ensure_ascii=True,
            )
        )
        return 1

    download_audio(args.gateway_url, tts["audio_url"], args.output, args.timeout_s)
    content_type = "audio/wav" if args.format == "wav" else "audio/ogg"
    stt = transcribe_audio(args.gateway_url, args.output, content_type, args.timeout_s)
    ok = stt.get("status") == "completed" and bool(str(stt.get("text", "")).strip())

    print(
        json.dumps(
            {
                "ok": ok,
                "tts": tts,
                "stt": stt,
                "audio_path": str(args.output),
            },
            indent=2,
            ensure_ascii=True,
        )
    )
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
