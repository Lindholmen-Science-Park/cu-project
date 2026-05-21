from __future__ import annotations

from typing import Literal

from pydantic import BaseModel


SpeechErrorCode = Literal[
    "unsupported_language",
    "unsupported_voice",
    "unsupported_format",
    "audio_decode_failed",
    "vad_no_speech",
    "too_long",
    "payload_too_large",
    "queue_full",
    "rate_limited",
    "model_unavailable",
    "auth_required",
    "internal",
]


class SpeechError(BaseModel):
    code: SpeechErrorCode
    message: str
    retry_after_ms: int | None = None


class SpeechErrorResponse(BaseModel):
    error: SpeechError
