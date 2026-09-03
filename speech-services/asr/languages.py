from __future__ import annotations

SUPPORTED_API_LANGUAGES = {"en", "sv", "fr", "es"}
LANGUAGE_NAME_TO_API = {
    "english": "en",
    "swedish": "sv",
    "french": "fr",
    "spanish": "es",
}
UNKNOWN_LANGUAGE = "und"


def normalize_api_language(language: str | None) -> str | None:
    if language is None:
        return None
    normalized = (language or "").strip().lower()
    if normalized in {"", "auto"}:
        return None
    if normalized not in SUPPORTED_API_LANGUAGES:
        raise ValueError(normalized)
    return normalized


def to_api_language(language: str, fallback: str | None = None) -> str:
    normalized = (language or "").strip()
    for part in normalized.split(","):
        part = part.strip()
        base_language = part.lower().replace("_", "-").split("-", 1)[0]
        if base_language in SUPPORTED_API_LANGUAGES:
            return base_language
        language_name = part.lower()
        if language_name in LANGUAGE_NAME_TO_API:
            return LANGUAGE_NAME_TO_API[language_name]

    fallback_language = normalize_api_language(fallback)
    return fallback_language or UNKNOWN_LANGUAGE
