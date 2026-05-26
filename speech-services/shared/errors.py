from __future__ import annotations

from typing import Literal

from fastapi.responses import JSONResponse
from pydantic import BaseModel

SpeechErrorCode = Literal[
    "unsupported_language",
    "unsupported_engine",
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


class SpeechServiceError(Exception):
    def __init__(
        self,
        status_code: int,
        code: SpeechErrorCode,
        message: str,
        retry_after_ms: int | None = None,
    ):
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message
        self.retry_after_ms = retry_after_ms


def speech_error_response(
    status_code: int,
    code: SpeechErrorCode,
    message: str,
    retry_after_ms: int | None = None,
) -> JSONResponse:
    payload = SpeechErrorResponse(
        error=SpeechError(
            code=code,
            message=message,
            retry_after_ms=retry_after_ms,
        )
    )
    return JSONResponse(status_code=status_code, content=payload.model_dump())
