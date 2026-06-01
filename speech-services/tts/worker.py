from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from shared.config import Settings
from shared.models import ComponentStatus


@dataclass(frozen=True)
class SynthesisInput:
    text: str
    language: str
    voice_id: str | None = None
    engine: str = "auto"
    format: str = "ogg_opus"
    request_id: str | None = None


@dataclass(frozen=True)
class SynthesisResult:
    audio_url: str
    language: str
    voice_id: str
    engine: str
    cached: bool
    duration_ms: int | None
    format: str


class TTSWorker(Protocol):
    def status(self) -> ComponentStatus:
        """Return current TTS worker readiness state."""
        ...

    async def synthesize(self, item: SynthesisInput) -> SynthesisResult:
        """Synthesize assistant text into playable audio."""
        ...


class StubTTSWorker:
    """Placeholder TTS worker.

    Used when the gateway should expose the TTS contract without starting a
    real Piper or Chatterbox sidecar.
    """

    def __init__(self, settings: Settings):
        self._settings = settings

    def status(self) -> ComponentStatus:
        return ComponentStatus(
            name="tts",
            status="stub",
            accepting_requests=False,
            models_loaded=False,
            queue_depth=0,
            details={
                "default_engine": self._settings.tts_default_engine,
                "available_engines": self._settings.tts_available_engines,
                "max_active_requests": self._settings.tts_max_active_requests,
                "max_queue_size": self._settings.tts_max_queue_size,
                "cache_dir": self._settings.tts_cache_dir,
                "supported_languages": list(self._settings.tts_languages),
            },
        )

    async def synthesize(self, item: SynthesisInput) -> SynthesisResult:
        raise NotImplementedError("TTS model inference is not wired in this skeleton.")
