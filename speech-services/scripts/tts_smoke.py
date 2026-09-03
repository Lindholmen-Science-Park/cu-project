from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any
from urllib.parse import urljoin

import httpx


def _synthesize(
    endpoint: str,
    text: str,
    language: str,
    engine: str | None,
    voice_id: str | None,
    audio_format: str,
    timeout_s: float,
) -> dict[str, Any]:
    payload = {
        "text": text,
        "language": language,
        "format": audio_format,
    }
    if engine:
        payload["engine"] = engine
    if voice_id:
        payload["voice_id"] = voice_id
    response = httpx.post(endpoint, json=payload, timeout=timeout_s)
    try:
        body = response.json()
    except Exception:
        body = {"text": response.text}
    return {
        "ok": response.status_code == 200,
        "status_code": response.status_code,
        "response": body,
    }


def _download_audio(endpoint: str, audio_url: str, output_path: Path, timeout_s: float) -> None:
    if audio_url.startswith("/"):
        base = endpoint.split("/speech/v1/", 1)[0]
        audio_url = urljoin(f"{base}/", audio_url.lstrip("/"))
    response = httpx.get(audio_url, timeout=timeout_s)
    response.raise_for_status()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_bytes(response.content)


def main() -> int:
    parser = argparse.ArgumentParser(description="Run a TTS smoke request through the public speech gateway.")
    parser.add_argument(
        "--endpoint",
        default="http://127.0.0.1:8088/speech/v1/tts",
        help="Gateway TTS endpoint.",
    )
    parser.add_argument("--text", default="Hello from the Goteverse speech service.", help="Text to synthesize.")
    parser.add_argument("--language", default="en-US", help="BCP-47 language tag, e.g. en-US, sv-SE, fr-FR, es-ES.")
    parser.add_argument("--engine", help="Optional TTS engine. Omit to use the gateway default.")
    parser.add_argument("--voice-id", help="Optional voice id from the local voice manifest.")
    parser.add_argument("--format", choices=["ogg_opus", "wav"], default="ogg_opus", help="Output audio format.")
    parser.add_argument("--timeout-s", type=float, default=180.0, help="Request timeout.")
    parser.add_argument("--output", type=Path, help="Optional path to write the generated audio.")
    args = parser.parse_args()

    result = _synthesize(
        endpoint=args.endpoint,
        text=args.text,
        language=args.language,
        engine=args.engine,
        voice_id=args.voice_id,
        audio_format=args.format,
        timeout_s=args.timeout_s,
    )
    if result["ok"] and args.output:
        _download_audio(args.endpoint, result["response"]["audio_url"], args.output, args.timeout_s)

    print(json.dumps(result, indent=2, ensure_ascii=True))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
