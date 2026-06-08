from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


class LiveHealthResponse(BaseModel):
    status: Literal["live"]
    service: str
    version: str


class ComponentStatus(BaseModel):
    name: str
    status: Literal["stub", "ready", "unavailable"]
    accepting_requests: bool
    models_loaded: bool
    queue_depth: int = 0
    details: dict[str, Any] = Field(default_factory=dict)


class ReadyHealthResponse(BaseModel):
    status: Literal["ready", "unavailable"]
    service: str
    version: str
    components: list[ComponentStatus]


class STTCapabilities(BaseModel):
    languages: list[str]
    auto_detect: bool
    streaming: bool
    default_engine: str
    engines: list[str]
    max_duration_s: int
    max_upload_mb: int
    models: dict[str, str]
    model_revisions: dict[str, str]
    benchmark_models: dict[str, str]
    benchmark_model_revisions: dict[str, str]
    max_active_requests: int
    max_queue_size: int
    status: str


class VoiceCapability(BaseModel):
    id: str
    language: str
    engine: str
    package_sha256: str | None = None


class TTSCapabilities(BaseModel):
    languages: list[str]
    default_engine: str
    engines: list[str]
    fallback_engine: str | None
    voices: list[VoiceCapability]
    max_text_chars: int
    max_active_requests: int
    max_queue_size: int
    cache_dir: str
    primary_revision: str
    primary_package_sha256: str | None
    fallback_revision: str
    status: str


class CapabilitiesResponse(BaseModel):
    stt: STTCapabilities
    tts: TTSCapabilities


class TTSSynthesisRequest(BaseModel):
    text: str
    language: str
    voice_id: str | None = None
    engine: str = "auto"
    format: str = "ogg_opus"
    request_id: str | None = None


class TTSSynthesisResponse(BaseModel):
    audio_url: str
    language: str
    voice_id: str
    engine: str
    cached: bool
    duration_ms: int | None = None
    format: str


class STTTranscriptionResponse(BaseModel):
    id: str
    request_id: str
    status: Literal["completed"]
    text: str
    language: str
    duration_ms: int
    latency_ms: int
    model: str
    segments: list[dict[str, Any]] = Field(default_factory=list)
