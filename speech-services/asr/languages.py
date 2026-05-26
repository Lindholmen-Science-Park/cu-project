from __future__ import annotations

API_TO_QWEN_LANGUAGE = {
    "en": "English",
    "sv": "Swedish",
    "fr": "French",
    "es": "Spanish",
}

QWEN_TO_API_LANGUAGE = {value: key for key, value in API_TO_QWEN_LANGUAGE.items()}


UNKNOWN_LANGUAGE = "und"


def normalize_api_language(language: str | None) -> str | None:
    if language is None:
        return None
    normalized = (language or "").strip().lower()
    if normalized in {"", "auto"}:
        return None
    if normalized not in API_TO_QWEN_LANGUAGE:
        raise ValueError(normalized)
    return normalized


def to_qwen_language(language: str | None) -> str | None:
    normalized = normalize_api_language(language)
    if normalized is None:
        return None
    return API_TO_QWEN_LANGUAGE[normalized]


def to_api_language(language: str, fallback: str | None = None) -> str:
    normalized = (language or "").strip()
    for part in normalized.split(","):
        part = part.strip()
        primary = part.lower().replace("_", "-").split("-", 1)[0]
        if primary in API_TO_QWEN_LANGUAGE:
            return primary
        canonical = part[:1].upper() + part[1:].lower() if part else ""
        if canonical in QWEN_TO_API_LANGUAGE:
            return QWEN_TO_API_LANGUAGE[canonical]

    fallback_language = normalize_api_language(fallback)
    return fallback_language or UNKNOWN_LANGUAGE
