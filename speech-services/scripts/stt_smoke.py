from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import httpx

CONTENT_TYPES_BY_SUFFIX = {
    ".wav": "audio/wav",
    ".webm": "audio/webm",
    ".ogg": "audio/ogg",
    ".opus": "audio/opus",
    ".mp3": "audio/mpeg",
    ".mp4": "audio/mp4",
    ".m4a": "audio/mp4",
    ".aac": "audio/aac",
}


def _sample(spec: str) -> tuple[str, Path, bytes, str]:
    if "=" not in spec:
        raise ValueError("sample must use language=/path/audio form")
    language, path_text = spec.split("=", 1)
    language = language.strip().lower()
    if not language:
        raise ValueError("sample language is required")
    path = Path(path_text).expanduser()
    if not path.exists() or not path.is_file():
        raise ValueError(f"sample file does not exist: {path}")
    content_type = CONTENT_TYPES_BY_SUFFIX.get(path.suffix.lower(), "application/octet-stream")
    return language, path, path.read_bytes(), content_type


def _post(
    endpoint: str,
    expected_language: str,
    path: Path,
    audio_bytes: bytes,
    content_type: str,
    language_mode: str,
    timeout_s: float,
) -> dict[str, Any]:
    files = {"audio": (path.name, audio_bytes, content_type)}
    data = {"mode": "final"}
    if language_mode == "forced" and expected_language != "auto":
        data["language"] = expected_language
    response = httpx.post(endpoint, data=data, files=files, timeout=timeout_s)
    try:
        payload = response.json()
    except Exception:
        payload = {"text": response.text}
    return {
        "sample": str(path),
        "expected_language": expected_language,
        "status_code": response.status_code,
        "ok": response.status_code == 200,
        "response": payload,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Run local audio files through the public speech gateway STT API.")
    parser.add_argument(
        "--endpoint",
        default="http://127.0.0.1:8088/speech/v1/stt/transcriptions",
        help="Gateway STT endpoint.",
    )
    parser.add_argument(
        "--sample",
        action="append",
        required=True,
        help="Local sample in language=/path/audio form. Repeat for en/sv/fr/es as needed.",
    )
    parser.add_argument(
        "--language-mode",
        choices=["auto", "forced"],
        default="auto",
        help="Omit the language field for gateway/model auto-detection, or force each sample language.",
    )
    parser.add_argument("--timeout-s", type=float, default=180.0, help="Request timeout.")
    args = parser.parse_args()

    results = []
    try:
        for sample_spec in args.sample:
            language, path, audio_bytes, content_type = _sample(sample_spec)
            results.append(
                _post(
                    args.endpoint,
                    language,
                    path,
                    audio_bytes,
                    content_type,
                    args.language_mode,
                    args.timeout_s,
                )
            )
    except ValueError as exc:
        print(str(exc), flush=True)
        return 2

    ok = all(item["ok"] for item in results)
    print(json.dumps({"ok": ok, "results": results}, indent=2, ensure_ascii=True))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
