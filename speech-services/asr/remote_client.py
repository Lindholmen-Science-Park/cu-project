from __future__ import annotations

import httpx

from shared.config import Settings
from shared.errors import SpeechServiceError
from shared.models import ComponentStatus, STTTranscriptionResponse

from .worker import TranscriptionInput


class RemoteASRWorker:
    def __init__(self, settings: Settings, base_url: str | None = None):
        self._settings = settings
        self._base_url = (base_url or settings.asr_service_url).rstrip("/")

    def status(self) -> ComponentStatus:
        try:
            with httpx.Client(timeout=self._settings.asr_status_timeout_s) as client:
                response = client.get(f"{self._base_url}/internal/asr/status")
            response.raise_for_status()
            return ComponentStatus.model_validate(response.json())
        except Exception as exc:
            return ComponentStatus(
                name="asr",
                status="unavailable",
                accepting_requests=False,
                models_loaded=False,
                queue_depth=0,
                details={
                    "service_url": self._base_url,
                    "error": type(exc).__name__,
                },
            )

    async def transcribe(self, item: TranscriptionInput) -> STTTranscriptionResponse:
        files = {
            "audio": (
                "audio",
                item.audio_bytes,
                item.content_type,
            )
        }
        data = {
            "mode": item.mode,
        }
        if item.language:
            data["language"] = item.language
        if item.request_id:
            data["request_id"] = item.request_id

        headers = {}
        if item.request_id:
            headers[self._settings.request_id_header] = item.request_id

        try:
            async with httpx.AsyncClient(timeout=self._settings.asr_request_timeout_s) as client:
                response = await client.post(
                    f"{self._base_url}/internal/asr/transcriptions",
                    data=data,
                    files=files,
                    headers=headers,
                )
        except httpx.TimeoutException as exc:
            raise SpeechServiceError(
                status_code=503,
                code="model_unavailable",
                message="Speech recognition timed out. Please try again.",
            ) from exc
        except httpx.HTTPError as exc:
            raise SpeechServiceError(
                status_code=503,
                code="model_unavailable",
                message="Speech recognition service is unavailable.",
            ) from exc

        if response.status_code >= 400:
            try:
                payload = response.json()
                error = payload.get("error", {})
                raise SpeechServiceError(
                    status_code=response.status_code,
                    code=error.get("code", "internal"),
                    message=error.get("message", "Speech recognition failed."),
                    retry_after_ms=error.get("retry_after_ms"),
                )
            except SpeechServiceError:
                raise
            except Exception as exc:
                raise SpeechServiceError(
                    status_code=response.status_code,
                    code="internal",
                    message="Speech recognition failed.",
                ) from exc

        return STTTranscriptionResponse.model_validate(response.json())

    async def metrics_text(self) -> str:
        try:
            async with httpx.AsyncClient(timeout=self._settings.asr_status_timeout_s) as client:
                response = await client.get(f"{self._base_url}/internal/asr/metrics")
            response.raise_for_status()
            return response.text
        except Exception:
            return (
                "# HELP speech_asr_service_available ASR service availability from gateway.\n"
                "# TYPE speech_asr_service_available gauge\n"
                "speech_asr_service_available 0\n"
            )
