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


def _float_env(name: str, default: float) -> float:
    raw = os.getenv(name)
    if raw is None or not raw.strip():
        return default
    return float(raw)


def _bool_env(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None or not raw.strip():
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _env(name: str, default: str) -> str:
    raw = os.getenv(name)
    if raw is None or not raw.strip():
        return default
    return raw


def _asr_benchmark_model_env(language: str, default: str) -> str:
    legacy = os.getenv(f"SPEECH_ASR_FALLBACK_{language.upper()}")
    return _env(f"SPEECH_ASR_BENCHMARK_{language.upper()}", legacy or default)


def _asr_benchmark_revision_env(language: str, default: str) -> str:
    legacy = os.getenv(f"SPEECH_ASR_FALLBACK_{language.upper()}_REVISION")
    return _env(f"SPEECH_ASR_BENCHMARK_{language.upper()}_REVISION", legacy or default)


def _normalized_asr_engine(engine: str) -> str:
    normalized = engine.strip().lower()
    if normalized in {"", "whisper"}:
        return "whisper"
    if normalized in {"primary", "qwen"}:
        return "primary"
    return normalized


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

    cors_origins: tuple[str, ...] = field(
        default_factory=lambda: _csv_env(
            "SPEECH_CORS_ORIGINS",
            (
                "http://localhost:5173",
                "http://127.0.0.1:5173",
            ),
        )
    )

    stt_languages: tuple[str, ...] = ("en", "sv", "fr", "es")
    tts_languages: tuple[str, ...] = ("en-US", "sv-SE", "fr-FR", "es-ES")

    stt_max_duration_s: int = field(default_factory=lambda: _int_env("SPEECH_STT_MAX_DURATION_S", 60))
    stt_max_upload_mb: int = field(default_factory=lambda: _int_env("SPEECH_STT_MAX_UPLOAD_MB", 12))
    tts_max_text_chars: int = field(default_factory=lambda: _int_env("SPEECH_TTS_MAX_TEXT_CHARS", 1200))
    asr_max_active_requests: int = field(default_factory=lambda: _int_env("SPEECH_ASR_MAX_ACTIVE_REQUESTS", 1))
    asr_max_queue_size: int = field(default_factory=lambda: _int_env("SPEECH_ASR_MAX_QUEUE_SIZE", 2))
    asr_worker_mode: str = field(default_factory=lambda: os.getenv("SPEECH_ASR_WORKER", "remote"))
    asr_default_engine: str = field(default_factory=lambda: os.getenv("SPEECH_ASR_DEFAULT_ENGINE", "whisper"))
    asr_service_url: str = field(default_factory=lambda: os.getenv("SPEECH_ASR_SERVICE_URL", "http://127.0.0.1:8091"))
    asr_primary_service_url: str = field(
        default_factory=lambda: os.getenv(
            "SPEECH_ASR_PRIMARY_SERVICE_URL",
            os.getenv("SPEECH_ASR_SERVICE_URL", "http://127.0.0.1:8091"),
        )
    )
    asr_whisper_service_url: str = field(
        default_factory=lambda: os.getenv("SPEECH_ASR_WHISPER_SERVICE_URL", "http://127.0.0.1:8092")
    )
    asr_host: str = field(default_factory=lambda: os.getenv("SPEECH_ASR_HOST", "127.0.0.1"))
    asr_port: int = field(default_factory=lambda: _int_env("SPEECH_ASR_PORT", 8091))
    asr_whisper_port: int = field(default_factory=lambda: _int_env("SPEECH_ASR_WHISPER_PORT", 8092))
    asr_request_timeout_s: float = field(default_factory=lambda: _float_env("SPEECH_ASR_REQUEST_TIMEOUT_S", 120.0))
    asr_status_timeout_s: float = field(default_factory=lambda: _float_env("SPEECH_ASR_STATUS_TIMEOUT_S", 1.0))
    asr_engine: str = field(default_factory=lambda: os.getenv("SPEECH_ASR_ENGINE", "whisper"))
    asr_active_model: str = field(default_factory=lambda: os.getenv("SPEECH_ASR_ACTIVE_MODEL", "small"))
    asr_model_cache_dir: str = field(default_factory=lambda: os.getenv("SPEECH_ASR_MODEL_CACHE_DIR", "model-cache"))
    asr_backend: str = field(default_factory=lambda: os.getenv("SPEECH_ASR_BACKEND", "transformers"))
    asr_qwen_dtype: str = field(default_factory=lambda: os.getenv("SPEECH_ASR_QWEN_DTYPE", "bfloat16"))
    asr_qwen_max_inference_batch_size: int = field(
        default_factory=lambda: _int_env("SPEECH_ASR_QWEN_MAX_INFERENCE_BATCH_SIZE", 1)
    )
    asr_qwen_max_new_tokens: int = field(default_factory=lambda: _int_env("SPEECH_ASR_QWEN_MAX_NEW_TOKENS", 512))
    asr_load_model_on_startup: bool = field(default_factory=lambda: _bool_env("SPEECH_ASR_LOAD_MODEL_ON_STARTUP", True))
    asr_vad_enabled: bool = field(default_factory=lambda: _bool_env("SPEECH_ASR_VAD_ENABLED", True))
    asr_vad_threshold: float = field(default_factory=lambda: _float_env("SPEECH_ASR_VAD_THRESHOLD", 0.35))
    asr_vad_min_speech_ms: int = field(default_factory=lambda: _int_env("SPEECH_ASR_VAD_MIN_SPEECH_MS", 150))
    asr_vad_min_silence_ms: int = field(default_factory=lambda: _int_env("SPEECH_ASR_VAD_MIN_SILENCE_MS", 800))
    asr_vad_speech_pad_ms: int = field(default_factory=lambda: _int_env("SPEECH_ASR_VAD_SPEECH_PAD_MS", 300))
    asr_whisper_device: str = field(default_factory=lambda: os.getenv("SPEECH_ASR_WHISPER_DEVICE", "cuda"))
    asr_whisper_compute_type: str = field(
        default_factory=lambda: os.getenv("SPEECH_ASR_WHISPER_COMPUTE_TYPE", "float16")
    )
    asr_whisper_cpu_threads: int = field(default_factory=lambda: _int_env("SPEECH_ASR_WHISPER_CPU_THREADS", 0))
    asr_whisper_num_workers: int = field(default_factory=lambda: _int_env("SPEECH_ASR_WHISPER_NUM_WORKERS", 1))
    asr_whisper_beam_size: int = field(default_factory=lambda: _int_env("SPEECH_ASR_WHISPER_BEAM_SIZE", 5))
    asr_whisper_default_language: str = field(
        default_factory=lambda: os.getenv("SPEECH_ASR_WHISPER_DEFAULT_LANGUAGE", "en")
    )
    asr_whisper_use_language_models: bool = field(
        default_factory=lambda: _bool_env("SPEECH_ASR_WHISPER_USE_LANGUAGE_MODELS", False)
    )
    tts_max_active_requests: int = field(default_factory=lambda: _int_env("SPEECH_TTS_MAX_ACTIVE_REQUESTS", 1))
    tts_max_queue_size: int = field(default_factory=lambda: _int_env("SPEECH_TTS_MAX_QUEUE_SIZE", 4))
    tts_worker_mode: str = field(default_factory=lambda: os.getenv("SPEECH_TTS_WORKER", "remote"))
    tts_default_engine: str = field(default_factory=lambda: os.getenv("SPEECH_TTS_DEFAULT_ENGINE", "chatterbox"))
    tts_service_url: str = field(default_factory=lambda: os.getenv("SPEECH_TTS_SERVICE_URL", "http://127.0.0.1:8094"))
    tts_piper_service_url: str = field(
        default_factory=lambda: os.getenv("SPEECH_TTS_PIPER_SERVICE_URL", "http://127.0.0.1:8093")
    )
    tts_chatterbox_service_url: str = field(
        default_factory=lambda: os.getenv(
            "SPEECH_TTS_CHATTERBOX_SERVICE_URL",
            os.getenv("SPEECH_TTS_SERVICE_URL", "http://127.0.0.1:8094"),
        )
    )
    tts_host: str = field(default_factory=lambda: os.getenv("SPEECH_TTS_HOST", "127.0.0.1"))
    tts_piper_port: int = field(default_factory=lambda: _int_env("SPEECH_TTS_PIPER_PORT", 8093))
    tts_chatterbox_port: int = field(default_factory=lambda: _int_env("SPEECH_TTS_CHATTERBOX_PORT", 8094))
    tts_request_timeout_s: float = field(default_factory=lambda: _float_env("SPEECH_TTS_REQUEST_TIMEOUT_S", 180.0))
    tts_status_timeout_s: float = field(default_factory=lambda: _float_env("SPEECH_TTS_STATUS_TIMEOUT_S", 1.0))
    tts_engine: str = field(default_factory=lambda: os.getenv("SPEECH_TTS_ENGINE", "chatterbox"))
    tts_cache_dir: str = field(default_factory=lambda: os.getenv("SPEECH_TTS_CACHE_DIR", ".cache/speech/tts"))
    tts_voice_manifest: str = field(
        default_factory=lambda: os.getenv("SPEECH_TTS_VOICE_MANIFEST", "voice-assets/voices.local.json")
    )
    tts_piper_bin: str = field(default_factory=lambda: os.getenv("SPEECH_PIPER_BIN", "piper"))
    tts_piper_revision: str = field(default_factory=lambda: os.getenv("SPEECH_TTS_PIPER_REVISION", "voice-manifest"))
    tts_chatterbox_device: str = field(default_factory=lambda: os.getenv("SPEECH_TTS_CHATTERBOX_DEVICE", "cuda"))
    tts_chatterbox_t3_model: str = field(default_factory=lambda: os.getenv("SPEECH_TTS_CHATTERBOX_T3_MODEL", "v3"))
    tts_chatterbox_revision: str = field(
        default_factory=lambda: os.getenv(
            "SPEECH_TTS_CHATTERBOX_REVISION",
            "github-65b18437192794391a0308a8f705b1e33e633948",
        )
    )
    tts_chatterbox_package_sha256: str = field(
        default_factory=lambda: os.getenv(
            "SPEECH_TTS_CHATTERBOX_PACKAGE_SHA256",
            "83782500e3ad4e7c919132e9d7eb8755f29f57c5bde5ec48c655ca23a4eb113c",
        )
    )
    tts_load_model_on_startup: bool = field(default_factory=lambda: _bool_env("SPEECH_TTS_LOAD_MODEL_ON_STARTUP", True))
    cache_dir: str = field(default_factory=lambda: os.getenv("SPEECH_CACHE_DIR", ".cache/speech"))
    upload_tmp_dir: str = field(default_factory=lambda: os.getenv("SPEECH_UPLOAD_TMP_DIR", "tmp/uploads"))

    asr_primary_model: str = field(default_factory=lambda: os.getenv("SPEECH_ASR_PRIMARY_MODEL", "Qwen/Qwen3-ASR-1.7B"))
    asr_primary_revision: str = field(
        default_factory=lambda: os.getenv(
            "SPEECH_ASR_PRIMARY_REVISION",
            "7278e1e70fe206f11671096ffdd38061171dd6e5",
        )
    )
    asr_small_model: str = field(default_factory=lambda: os.getenv("SPEECH_ASR_SMALL_MODEL", "Qwen/Qwen3-ASR-0.6B"))
    asr_small_revision: str = field(
        default_factory=lambda: os.getenv(
            "SPEECH_ASR_SMALL_REVISION",
            "5eb144179a02acc5e5ba31e748d22b0cf3e303b0",
        )
    )
    asr_benchmark_models: dict[str, str] = field(
        default_factory=lambda: {
            "sv": _asr_benchmark_model_env("sv", "KBLab/kb-whisper-medium"),
            "en": _asr_benchmark_model_env("en", "mobiuslabsgmbh/faster-whisper-large-v3-turbo"),
            "fr": _asr_benchmark_model_env("fr", "mobiuslabsgmbh/faster-whisper-large-v3-turbo"),
            "es": _asr_benchmark_model_env("es", "mobiuslabsgmbh/faster-whisper-large-v3-turbo"),
        }
    )
    asr_benchmark_revisions: dict[str, str] = field(
        default_factory=lambda: {
            "sv": _asr_benchmark_revision_env(
                "sv",
                "0abe10b9d7f75d0902656e5c06c5c4d549604dc5",
            ),
            "en": _asr_benchmark_revision_env(
                "en",
                "0a363e9161cbc7ed1431c9597a8ceaf0c4f78fcf",
            ),
            "fr": _asr_benchmark_revision_env(
                "fr",
                "0a363e9161cbc7ed1431c9597a8ceaf0c4f78fcf",
            ),
            "es": _asr_benchmark_revision_env(
                "es",
                "0a363e9161cbc7ed1431c9597a8ceaf0c4f78fcf",
            ),
        }
    )

    tts_primary_engine: str = field(
        default_factory=lambda: os.getenv(
            "SPEECH_TTS_PRIMARY_ENGINE",
            os.getenv("SPEECH_TTS_DEFAULT_ENGINE", "chatterbox"),
        )
    )
    tts_primary_revision: str = field(
        default_factory=lambda: os.getenv(
            "SPEECH_TTS_PRIMARY_REVISION",
            os.getenv("SPEECH_TTS_CHATTERBOX_REVISION", "github-65b18437192794391a0308a8f705b1e33e633948"),
        )
    )
    tts_primary_package_sha256: str = field(
        default_factory=lambda: os.getenv(
            "SPEECH_TTS_PRIMARY_PACKAGE_SHA256",
            os.getenv(
                "SPEECH_TTS_CHATTERBOX_PACKAGE_SHA256",
                "83782500e3ad4e7c919132e9d7eb8755f29f57c5bde5ec48c655ca23a4eb113c",
            ),
        )
    )
    tts_fallback_engine: str = field(default_factory=lambda: os.getenv("SPEECH_TTS_FALLBACK_ENGINE", ""))
    tts_fallback_revision: str = field(
        default_factory=lambda: os.getenv("SPEECH_TTS_FALLBACK_REVISION", "not-deployed")
    )

    @property
    def asr_models_by_language(self) -> dict[str, str]:
        if _normalized_asr_engine(self.asr_default_engine) == "whisper":
            if self.asr_whisper_use_language_models:
                return dict(self.asr_benchmark_models)
            default_language = self.asr_whisper_default_language.strip().lower() or "en"
            model = self.asr_benchmark_models.get(default_language, self.asr_benchmark_models["en"])
            return dict.fromkeys(self.stt_languages, model)
        return dict.fromkeys(self.stt_languages, self.asr_primary_model)

    @property
    def asr_model_revisions_by_language(self) -> dict[str, str]:
        if _normalized_asr_engine(self.asr_default_engine) == "whisper":
            if self.asr_whisper_use_language_models:
                return dict(self.asr_benchmark_revisions)
            default_language = self.asr_whisper_default_language.strip().lower() or "en"
            revision = self.asr_benchmark_revisions.get(default_language, self.asr_benchmark_revisions["en"])
            return dict.fromkeys(self.stt_languages, revision)
        return dict.fromkeys(self.stt_languages, self.asr_primary_revision)

    @property
    def asr_available_engines(self) -> list[str]:
        return ["whisper", "primary"]

    @property
    def tts_available_engines(self) -> list[str]:
        return ["chatterbox", "piper"]

    @property
    def active_asr_model_id(self) -> str:
        if self.asr_active_model == "primary":
            return self.asr_primary_model
        return self.asr_small_model

    @property
    def active_asr_model_revision(self) -> str:
        if self.asr_active_model == "primary":
            return self.asr_primary_revision
        return self.asr_small_revision

    @property
    def tts_voice_capabilities(self) -> list[dict[str, str]]:
        voices: list[dict[str, str]] = []
        for language in self.tts_languages:
            voices.append(
                {
                    "id": f"{language}-guide-piper",
                    "language": language,
                    "engine": "piper",
                }
            )
            voice = {
                "id": f"{language}-guide-chatterbox",
                "language": language,
                "engine": "chatterbox",
            }
            if self.tts_chatterbox_package_sha256:
                voice["package_sha256"] = self.tts_chatterbox_package_sha256
            voices.append(voice)
        return voices


@lru_cache
def load_settings() -> Settings:
    return Settings()
