from __future__ import annotations

BASE_TO_BCP47 = {
    "en": "en-US",
    "sv": "sv-SE",
    "fr": "fr-FR",
    "es": "es-ES",
}


def normalize_tts_language(language: str | None) -> str:
    normalized = (language or "").strip().replace("_", "-")
    if not normalized:
        raise ValueError("")
    base_language = normalized.split("-", 1)[0].lower()
    if base_language not in BASE_TO_BCP47:
        raise ValueError(normalized)
    return BASE_TO_BCP47[base_language]


def to_model_language(language: str) -> str:
    return normalize_tts_language(language).split("-", 1)[0]
