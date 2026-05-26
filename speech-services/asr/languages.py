from __future__ import annotations


API_TO_QWEN_LANGUAGE = {
    "en": "English",
    "sv": "Swedish",
    "fr": "French",
    "es": "Spanish",
}

QWEN_TO_API_LANGUAGE = {value: key for key, value in API_TO_QWEN_LANGUAGE.items()}


def normalize_api_language(language: str) -> str:
    normalized = (language or "").strip().lower()
    if normalized not in API_TO_QWEN_LANGUAGE:
        raise ValueError(normalized)
    return normalized


def to_qwen_language(language: str) -> str:
    return API_TO_QWEN_LANGUAGE[normalize_api_language(language)]


def to_api_language(language: str, fallback: str) -> str:
    normalized = (language or "").strip()
    if normalized in QWEN_TO_API_LANGUAGE:
        return QWEN_TO_API_LANGUAGE[normalized]
    return normalize_api_language(fallback)
