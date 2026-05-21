from __future__ import annotations

import os
from dataclasses import dataclass, field
from functools import lru_cache


def _csv_env(name: str, default: tuple[str, ...]) -> tuple[str, ...]:
    raw = os.getenv(name)
    if raw is None:
        return default
    values = tuple(part.strip() for part in raw.split(",") if part.strip())
    return values or default


def _int_env(name: str, default: int) -> int:
    raw = os.getenv(name)
    if raw is None or not raw.strip():
        return default
    return int(raw)


@dataclass(frozen=True)
class Settings:
    service_name: str = "goteverse-speech-services"
    version: str = field(default_factory=lambda: os.getenv("SPEECH_SERVICE_VERSION", "0.1.0"))
    environment: str = field(default_factory=lambda: os.getenv("SPEECH_ENV", "local"))
    host: str = field(default_factory=lambda: os.getenv("SPEECH_HOST", "127.0.0.1"))
    port: int = field(default_factory=lambda: _int_env("SPEECH_PORT", 8088))
    log_level: str = field(default_factory=lambda: os.getenv("SPEECH_LOG_LEVEL", "INFO"))
    route_prefix: str = "/speech/v1"
    request_id_header: str = "X-Request-ID"

    cors_origins: tuple[str, ...] = field(default_factory=lambda: _csv_env(
        "SPEECH_CORS_ORIGINS",
        (
            "http://localhost:5173",
            "http://127.0.0.1:5173",
        ),
    ))

    stt_languages: tuple[str, ...] = ("en", "sv", "fr", "es")
    tts_languages: tuple[str, ...] = ("en-US", "sv-SE", "fr-FR", "es-ES")

    stt_max_duration_s: int = field(
        default_factory=lambda: _int_env("SPEECH_STT_MAX_DURATION_S", 60)
    )
    stt_max_upload_mb: int = field(
        default_factory=lambda: _int_env("SPEECH_STT_MAX_UPLOAD_MB", 12)
    )
    tts_max_text_chars: int = field(
        default_factory=lambda: _int_env("SPEECH_TTS_MAX_TEXT_CHARS", 1200)
    )
    asr_max_active_requests: int = field(
        default_factory=lambda: _int_env("SPEECH_ASR_MAX_ACTIVE_REQUESTS", 1)
    )
    asr_max_queue_size: int = field(
        default_factory=lambda: _int_env("SPEECH_ASR_MAX_QUEUE_SIZE", 2)
    )
    tts_max_active_requests: int = field(
        default_factory=lambda: _int_env("SPEECH_TTS_MAX_ACTIVE_REQUESTS", 1)
    )
    tts_max_queue_size: int = field(
        default_factory=lambda: _int_env("SPEECH_TTS_MAX_QUEUE_SIZE", 4)
    )
    cache_dir: str = field(default_factory=lambda: os.getenv("SPEECH_CACHE_DIR", ".cache/speech"))
    upload_tmp_dir: str = field(
        default_factory=lambda: os.getenv("SPEECH_UPLOAD_TMP_DIR", "tmp/uploads")
    )

    asr_primary_model: str = field(
        default_factory=lambda: os.getenv("SPEECH_ASR_PRIMARY_MODEL", "Qwen/Qwen3-ASR-1.7B")
    )
    asr_primary_revision: str = field(
        default_factory=lambda: os.getenv(
            "SPEECH_ASR_PRIMARY_REVISION",
            "7278e1e70fe206f11671096ffdd38061171dd6e5",
        )
    )
    asr_small_model: str = field(
        default_factory=lambda: os.getenv("SPEECH_ASR_SMALL_MODEL", "Qwen/Qwen3-ASR-0.6B")
    )
    asr_small_revision: str = field(
        default_factory=lambda: os.getenv(
            "SPEECH_ASR_SMALL_REVISION",
            "5eb144179a02acc5e5ba31e748d22b0cf3e303b0",
        )
    )
    asr_fallback_models: dict[str, str] = field(default_factory=lambda: {
        "sv": os.getenv("SPEECH_ASR_FALLBACK_SV", "KBLab/kb-whisper-medium"),
        "en": os.getenv("SPEECH_ASR_FALLBACK_EN", "openai/whisper-large-v3-turbo"),
        "fr": os.getenv("SPEECH_ASR_FALLBACK_FR", "openai/whisper-large-v3-turbo"),
        "es": os.getenv("SPEECH_ASR_FALLBACK_ES", "openai/whisper-large-v3-turbo"),
    })
    asr_fallback_revisions: dict[str, str] = field(default_factory=lambda: {
        "sv": os.getenv(
            "SPEECH_ASR_FALLBACK_SV_REVISION",
            "0abe10b9d7f75d0902656e5c06c5c4d549604dc5",
        ),
        "en": os.getenv(
            "SPEECH_ASR_FALLBACK_EN_REVISION",
            "41f01f3fe87f28c78e2fbf8b568835947dd65ed9",
        ),
        "fr": os.getenv(
            "SPEECH_ASR_FALLBACK_FR_REVISION",
            "41f01f3fe87f28c78e2fbf8b568835947dd65ed9",
        ),
        "es": os.getenv(
            "SPEECH_ASR_FALLBACK_ES_REVISION",
            "41f01f3fe87f28c78e2fbf8b568835947dd65ed9",
        ),
    })

    tts_primary_engine: str = field(
        default_factory=lambda: os.getenv("SPEECH_TTS_PRIMARY_ENGINE", "chatterbox")
    )
    tts_primary_revision: str = field(
        default_factory=lambda: os.getenv("SPEECH_TTS_PRIMARY_REVISION", "0.1.7")
    )
    tts_primary_package_sha256: str = field(
        default_factory=lambda: os.getenv(
            "SPEECH_TTS_PRIMARY_PACKAGE_SHA256",
            "83782500e3ad4e7c919132e9d7eb8755f29f57c5bde5ec48c655ca23a4eb113c",
        )
    )
    tts_fallback_engine: str = field(
        default_factory=lambda: os.getenv("SPEECH_TTS_FALLBACK_ENGINE", "piper")
    )
    tts_fallback_revision: str = field(
        default_factory=lambda: os.getenv("SPEECH_TTS_FALLBACK_REVISION", "unselected")
    )

    @property
    def asr_models_by_language(self) -> dict[str, str]:
        return {language: self.asr_primary_model for language in self.stt_languages}

    @property
    def asr_model_revisions_by_language(self) -> dict[str, str]:
        return {language: self.asr_primary_revision for language in self.stt_languages}

    @property
    def tts_voice_capabilities(self) -> list[dict[str, str]]:
        voices: list[dict[str, str]] = []
        for language in self.tts_languages:
            voices.append({
                "id": f"{language}-guide",
                "language": language,
                "engine": self.tts_primary_engine,
                "package_sha256": self.tts_primary_package_sha256,
            })
            voices.append({
                "id": f"{language}-guide-piper",
                "language": language,
                "engine": self.tts_fallback_engine,
            })
        return voices


@lru_cache
def load_settings() -> Settings:
    return Settings()
