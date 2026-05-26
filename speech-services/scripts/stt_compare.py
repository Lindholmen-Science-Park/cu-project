from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import httpx

FLEURS_CONFIGS = {
    "en": "en_us",
    "sv": "sv_se",
    "fr": "fr_fr",
    "es": "es_419",
}


def _fleurs_sample(language: str) -> tuple[bytes, str]:
    from datasets import Audio, load_dataset

    dataset = load_dataset(
        "google/fleurs",
        FLEURS_CONFIGS[language],
        split="test",
        streaming=True,
    ).cast_column("audio", Audio(decode=False))
    sample = next(iter(dataset))
    audio = sample["audio"]
    return audio["bytes"], "audio/wav"


def _custom_sample(spec: str) -> tuple[str, bytes, str]:
    language, path_text = spec.split("=", 1)
    path = Path(path_text)
    suffix = path.suffix.lower()
    content_type = {
        ".wav": "audio/wav",
        ".webm": "audio/webm",
        ".ogg": "audio/ogg",
        ".mp4": "audio/mp4",
        ".m4a": "audio/mp4",
        ".aac": "audio/aac",
    }.get(suffix, "application/octet-stream")
    return language.strip().lower(), path.read_bytes(), content_type


def _post(
    endpoint: str,
    engine: str,
    expected_language: str,
    audio_bytes: bytes,
    content_type: str,
    language_mode: str,
) -> dict[str, Any]:
    files = {"audio": ("sample", audio_bytes, content_type)}
    data = {"mode": "final", "engine": engine}
    if language_mode == "forced":
        data["language"] = expected_language

    response = httpx.post(endpoint, data=data, files=files, timeout=240)
    try:
        payload = response.json()
    except Exception:
        payload = {"text": response.text}

    transcription = payload if response.status_code == 200 else {}
    return {
        "engine": engine,
        "expected_language": expected_language,
        "status_code": response.status_code,
        "ok": response.status_code == 200,
        "text": transcription.get("text"),
        "detected_language": transcription.get("language"),
        "model": transcription.get("model"),
        "latency_ms": transcription.get("latency_ms"),
        "response": payload,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Compare STT engines through the public speech gateway.")
    parser.add_argument(
        "--endpoint",
        default="http://127.0.0.1:8088/speech/v1/stt/transcriptions",
        help="Gateway STT endpoint.",
    )
    parser.add_argument(
        "--source",
        choices=["fleurs", "custom"],
        default="fleurs",
        help="Use public FLEURS samples or --sample language=path inputs.",
    )
    parser.add_argument(
        "--sample",
        action="append",
        default=[],
        help="Custom sample in language=/path/audio form. Repeat for en/sv/fr/es.",
    )
    parser.add_argument(
        "--engines",
        default="primary,whisper",
        help="Comma-separated engines to compare. Supported values: primary, whisper.",
    )
    parser.add_argument(
        "--language-mode",
        choices=["auto", "forced"],
        default="forced",
        help="Force sample language hints or let each engine auto-detect.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        help="Optional JSON output path, for example reports/local/stt-compare.json.",
    )
    args = parser.parse_args()

    engines = [engine.strip() for engine in args.engines.split(",") if engine.strip()]
    samples = []
    if args.source == "fleurs":
        for language in ("en", "sv", "fr", "es"):
            audio_bytes, content_type = _fleurs_sample(language)
            samples.append((language, audio_bytes, content_type))
    else:
        if not args.sample:
            print("custom source requires at least one --sample language=/path/audio input")
            return 2
        samples = [_custom_sample(sample) for sample in args.sample]

    results = []
    for language, audio_bytes, content_type in samples:
        for engine in engines:
            results.append(_post(args.endpoint, engine, language, audio_bytes, content_type, args.language_mode))

    output = {
        "ok": all(item["ok"] for item in results),
        "language_mode": args.language_mode,
        "results": results,
    }
    text = json.dumps(output, indent=2, ensure_ascii=True)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(text + "\n", encoding="utf-8")
    print(text)
    return 0 if output["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
