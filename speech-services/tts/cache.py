from __future__ import annotations

import hashlib
import re
from collections.abc import Iterable
from pathlib import Path

SUPPORTED_TTS_FORMATS = ("ogg_opus", "wav")

_CACHE_FILENAME_RE = re.compile(r"^[a-f0-9]{64}\.(?:ogg|wav)$")


def normalize_tts_format(audio_format: str | None) -> str:
    normalized = (audio_format or "ogg_opus").strip().lower().replace("-", "_")
    if normalized in SUPPORTED_TTS_FORMATS:
        return normalized
    raise ValueError(normalized)


def cache_extension(audio_format: str) -> str:
    normalized = normalize_tts_format(audio_format)
    return "ogg" if normalized == "ogg_opus" else "wav"


def cache_media_type(filename: str) -> str:
    return "audio/ogg" if filename.endswith(".ogg") else "audio/wav"


def normalize_tts_text(text: str | None) -> str:
    return " ".join((text or "").split())


def cache_filename(
    engine: str,
    voice_id: str,
    language: str,
    audio_format: str,
    text: str,
    cache_key_parts: Iterable[str | None] = (),
) -> str:
    normalized_format = normalize_tts_format(audio_format)
    key = "\0".join(
        [
            engine.strip().lower(),
            voice_id.strip(),
            language.strip().lower(),
            normalized_format,
            normalize_tts_text(text),
            *(part or "" for part in cache_key_parts),
        ]
    )
    digest = hashlib.sha256(key.encode("utf-8")).hexdigest()
    return f"{digest}.{cache_extension(normalized_format)}"


def safe_cache_path(cache_dir: str | Path, filename: str) -> Path:
    if not _CACHE_FILENAME_RE.fullmatch(filename):
        raise ValueError(filename)
    return Path(cache_dir) / filename
