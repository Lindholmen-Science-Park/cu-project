from __future__ import annotations

import httpx

from shared.config import Settings
from shared.errors import SpeechServiceError
from shared.models import ComponentStatus, TTSSynthesisResponse

from .worker import SynthesisInput, SynthesisResult


class RemoteTTSWorker:
    def __init__(self, settings: Settings, base_url: str | None = None):
        self._settings = settings
        self._base_url = (base_url or settings.tts_service_url).rstrip("/")

    def status(self) -> ComponentStatus:
        try:
            with httpx.Client(timeout=self._settings.tts_status_timeout_s) as client:
                response = client.get(f"{self._base_url}/internal/tts/status")
            response.raise_for_status()
            return ComponentStatus.model_validate(response.json())
        except Exception as exc:
            return ComponentStatus(
                name="tts",
                status="unavailable",
                accepting_requests=False,
                models_loaded=False,
                queue_depth=0,
                details={
                    "service_url": self._base_url,
                    "error": type(exc).__name__,
                },
            )

    async def synthesize(self, item: SynthesisInput) -> SynthesisResult:
        payload = {
            "text": item.text,
            "language": item.language,
            "engine": item.engine,
            "format": item.format,
        }
        if item.voice_id:
            payload["voice_id"] = item.voice_id
        if item.request_id:
            payload["request_id"] = item.request_id

        headers = {}
        if item.request_id:
            headers[self._settings.request_id_header] = item.request_id

        try:
            async with httpx.AsyncClient(timeout=self._settings.tts_request_timeout_s) as client:
                response = await client.post(f"{self._base_url}/internal/tts/synthesize", json=payload, headers=headers)
        except httpx.TimeoutException as exc:
            raise SpeechServiceError(
                status_code=503,
                code="model_unavailable",
                message="Speech synthesis timed out. Please try again.",
            ) from exc
        except httpx.HTTPError as exc:
            raise SpeechServiceError(
                status_code=503,
                code="model_unavailable",
                message="Speech synthesis service is unavailable.",
            ) from exc

        if response.status_code >= 400:
            try:
                error = response.json().get("error", {})
                raise SpeechServiceError(
                    status_code=response.status_code,
                    code=error.get("code", "internal"),
                    message=error.get("message", "Speech synthesis failed."),
                    retry_after_ms=error.get("retry_after_ms"),
                )
            except SpeechServiceError:
                raise
            except Exception as exc:
                raise SpeechServiceError(
                    status_code=response.status_code,
                    code="internal",
                    message="Speech synthesis failed.",
                ) from exc

        result = TTSSynthesisResponse.model_validate(response.json())
        return SynthesisResult(
            audio_url=result.audio_url,
            language=result.language,
            voice_id=result.voice_id,
            engine=result.engine,
            cached=result.cached,
            duration_ms=result.duration_ms,
            format=result.format,
        )

    async def metrics_text(self) -> str:
        try:
            async with httpx.AsyncClient(timeout=self._settings.tts_status_timeout_s) as client:
                response = await client.get(f"{self._base_url}/internal/tts/metrics")
            response.raise_for_status()
            return response.text
        except Exception:
            return (
                "# HELP speech_tts_service_available TTS service availability from gateway.\n"
                "# TYPE speech_tts_service_available gauge\n"
                "speech_tts_service_available 0\n"
            )
