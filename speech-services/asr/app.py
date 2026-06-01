from __future__ import annotations

import time
import uuid
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import FastAPI, File, Form, Request, UploadFile
from fastapi.responses import PlainTextResponse

from shared.config import Settings, load_settings
from shared.errors import SpeechServiceError, speech_error_response
from shared.logging import configure_logging, get_logger, reset_request_id, set_request_id
from shared.metrics import MetricsRegistry
from shared.models import ComponentStatus, STTTranscriptionResponse
from shared.queue import AsyncRequestLimiter, QueueFullError

from .engines import WHISPER_ASR_ENGINE
from .languages import normalize_api_language
from .worker import TranscriptionInput

SUPPORTED_AUDIO_CONTENT_TYPES = {
    "audio/webm",
    "audio/ogg",
    "audio/opus",
    "audio/wav",
    "audio/x-wav",
    "audio/wave",
    "audio/mpeg",
    "audio/mp3",
    "audio/mp4",
    "audio/aac",
    "audio/x-m4a",
    "application/octet-stream",
}


def _gpu_memory_mib() -> tuple[int | None, int | None]:
    try:
        import torch

        if not torch.cuda.is_available():
            return None, None
        free, total = torch.cuda.mem_get_info(0)
        return round(total / 1024 / 1024), round(free / 1024 / 1024)
    except Exception:
        return None, None


def _default_worker(settings: Settings):
    if settings.asr_engine.strip().lower() == WHISPER_ASR_ENGINE:
        from .whisper_worker import FasterWhisperASRWorker

        return FasterWhisperASRWorker(settings)

    from .qwen_worker import QwenASRWorker
    from .vad import SileroVAD

    return QwenASRWorker(settings, SileroVAD(settings))


def _worker(app: FastAPI):
    if app.state.worker is None:
        app.state.worker = _default_worker(app.state.settings)
    return app.state.worker


def _metric_model_id(worker, settings: Settings, language: str | None) -> str:
    metric_model_id = getattr(worker, "metric_model_id", None)
    if callable(metric_model_id):
        return metric_model_id(language)
    return getattr(worker, "model_id", settings.active_asr_model_id)


def create_asr_app(settings: Settings | None = None, worker=None) -> FastAPI:
    settings = settings or load_settings()
    configure_logging(settings.log_level)
    logger = get_logger("asr.app")

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        if settings.asr_load_model_on_startup:
            try:
                await _worker(app).load()
            except Exception:
                logger.exception("asr_model_load_failed")
        yield

    app = FastAPI(
        title="Goteverse ASR Service",
        version=settings.version,
        docs_url="/internal/asr/docs",
        redoc_url=None,
        openapi_url="/internal/asr/openapi.json",
        lifespan=lifespan,
    )
    app.state.settings = settings
    app.state.metrics = MetricsRegistry()
    app.state.limiter = AsyncRequestLimiter(settings.asr_max_active_requests, settings.asr_max_queue_size)
    app.state.worker = worker

    @app.middleware("http")
    async def request_context_middleware(request: Request, call_next):
        request_id = request.headers.get(settings.request_id_header) or f"req_{uuid.uuid4().hex}"
        token = set_request_id(request_id)
        started = time.perf_counter()
        status_code = 500
        try:
            response = await call_next(request)
            status_code = response.status_code
            response.headers[settings.request_id_header] = request_id
            return response
        finally:
            elapsed_ms = int((time.perf_counter() - started) * 1000)
            logger.info(
                "http_request",
                extra={
                    "method": request.method,
                    "path": request.url.path,
                    "status_code": status_code,
                    "elapsed_ms": elapsed_ms,
                    "request_id": request_id,
                },
            )
            reset_request_id(token)

    @app.get("/internal/asr/status", response_model=ComponentStatus)
    async def status(request: Request) -> ComponentStatus:
        limiter: AsyncRequestLimiter = request.app.state.limiter
        state = limiter.state
        total_mib, free_mib = _gpu_memory_mib()
        request.app.state.metrics.set_asr_request_state(state.active, state.queued)
        request.app.state.metrics.set_asr_gpu_memory(total_mib, free_mib)
        component = _worker(request.app).status(queue_depth=state.queued, active_requests=state.active)
        component.details["gpu_total_mib"] = total_mib
        component.details["gpu_free_mib"] = free_mib
        return component

    @app.get("/internal/asr/metrics", response_class=PlainTextResponse)
    async def metrics(request: Request) -> PlainTextResponse:
        state = request.app.state.limiter.state
        total_mib, free_mib = _gpu_memory_mib()
        request.app.state.metrics.set_asr_request_state(state.active, state.queued)
        request.app.state.metrics.set_asr_gpu_memory(total_mib, free_mib)
        return PlainTextResponse(
            request.app.state.metrics.render_asr_prometheus(),
            media_type="text/plain; version=0.0.4",
        )

    @app.post("/internal/asr/transcriptions", response_model=STTTranscriptionResponse)
    async def transcriptions(
        request: Request,
        audio: Annotated[UploadFile, File()],
        language: Annotated[str | None, Form()] = None,
        mode: Annotated[str, Form()] = "final",
        request_id: Annotated[str | None, Form()] = None,
    ):
        route = "/internal/asr/transcriptions"
        request_id = request_id or request.headers.get(settings.request_id_header) or f"stt_{uuid.uuid4().hex}"
        try:
            language = normalize_api_language(language)
        except ValueError:
            request.app.state.metrics.record_speech_error(route, "unsupported_language")
            return speech_error_response(400, "unsupported_language", "Unsupported speech recognition language.")
        if mode != "final":
            request.app.state.metrics.record_speech_error(route, "unsupported_format")
            return speech_error_response(400, "unsupported_format", "Only final transcription uploads are supported.")

        content_type = (audio.content_type or "application/octet-stream").split(";", 1)[0].strip().lower()
        if content_type not in SUPPORTED_AUDIO_CONTENT_TYPES:
            request.app.state.metrics.record_speech_error(route, "unsupported_format")
            return speech_error_response(415, "unsupported_format", "Unsupported audio format.")

        audio_bytes = await audio.read()
        if len(audio_bytes) > settings.stt_max_upload_mb * 1024 * 1024:
            request.app.state.metrics.record_speech_error(route, "payload_too_large")
            return speech_error_response(413, "payload_too_large", "Audio upload is too large.")

        limiter: AsyncRequestLimiter = request.app.state.limiter
        try:
            async with limiter.slot():
                state = limiter.state
                request.app.state.metrics.set_asr_request_state(state.active, state.queued)
                started = time.perf_counter()
                result = await _worker(request.app).transcribe(
                    TranscriptionInput(
                        audio_bytes=audio_bytes,
                        content_type=content_type,
                        language=language,
                        request_id=request_id,
                        mode=mode,
                        engine=settings.asr_engine,
                    )
                )
                request.app.state.metrics.record_asr_transcription(
                    model=result.model,
                    language=result.language,
                    status="completed",
                    latency_ms=round((time.perf_counter() - started) * 1000),
                )
                return result
        except QueueFullError:
            request.app.state.metrics.record_speech_error(route, "queue_full")
            return speech_error_response(
                429,
                "queue_full",
                "Speech recognition is busy. Please try again.",
                retry_after_ms=2000,
            )
        except ValueError:
            request.app.state.metrics.record_speech_error(route, "audio_decode_failed")
            return speech_error_response(400, "audio_decode_failed", "Audio could not be decoded.")
        except SpeechServiceError as exc:
            worker = _worker(request.app)
            request.app.state.metrics.record_speech_error(route, exc.code)
            request.app.state.metrics.record_asr_transcription(
                model=_metric_model_id(worker, settings, language),
                language=language or "auto",
                status=exc.code,
                latency_ms=0,
            )
            return speech_error_response(exc.status_code, exc.code, exc.message, exc.retry_after_ms)
        except Exception:
            request.app.state.metrics.record_speech_error(route, "internal")
            logger.exception("asr_transcription_failed")
            return speech_error_response(500, "internal", "Speech recognition failed.")

    return app


app = create_asr_app()
