from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from shared.config import Settings
from shared.models import ComponentStatus, STTTranscriptionResponse


@dataclass(frozen=True)
class TranscriptionInput:
    audio_bytes: bytes
    content_type: str
    language: str | None = None
    request_id: str | None = None
    mode: str = "final"
    engine: str = "whisper"


@dataclass(frozen=True)
class TranscriptionResult:
    id: str
    status: str
    text: str
    language: str
    duration_ms: int | None
    model: str
    segments: list[dict]


class ASRWorker(Protocol):
    def status(self) -> ComponentStatus:
        """Return current ASR worker readiness state."""
        ...

    async def transcribe(self, item: TranscriptionInput) -> STTTranscriptionResponse:
        """Transcribe final-upload audio."""
        ...


class StubASRWorker:
    """Placeholder ASR worker.

    The skeleton must expose operational health without claiming model
    inference is available. Real Qwen3-ASR / Whisper workers will implement
    the same interface later.
    """

    def __init__(self, settings: Settings):
        self._settings = settings

    def status(self) -> ComponentStatus:
        return ComponentStatus(
            name="asr",
            status="stub",
            accepting_requests=False,
            models_loaded=False,
            queue_depth=0,
            details={
                "default_engine": self._settings.asr_default_engine,
                "default_models": self._settings.asr_models_by_language,
                "primary_model": self._settings.asr_primary_model,
                "primary_revision": self._settings.asr_primary_revision,
                "benchmark_sv": self._settings.asr_benchmark_models["sv"],
                "benchmark_multilingual": self._settings.asr_benchmark_models["en"],
                "max_active_requests": self._settings.asr_max_active_requests,
                "max_queue_size": self._settings.asr_max_queue_size,
                "supported_languages": list(self._settings.stt_languages),
            },
        )

    async def transcribe(self, item: TranscriptionInput) -> STTTranscriptionResponse:
        raise NotImplementedError("ASR model inference is not wired in this skeleton.")
