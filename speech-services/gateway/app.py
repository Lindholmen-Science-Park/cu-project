from __future__ import annotations

import time
import uuid
from typing import Annotated

from fastapi import FastAPI, File, Form, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import PlainTextResponse

from asr import RemoteASRWorker, StubASRWorker, TranscriptionInput
from asr.engines import DEFAULT_ASR_ENGINE, PRIMARY_ASR_ENGINE, WHISPER_ASR_ENGINE, normalize_asr_engine
from asr.languages import normalize_api_language
from shared.config import Settings, load_settings
from shared.errors import SpeechServiceError, speech_error_response
from shared.logging import configure_logging, get_logger, reset_request_id, set_request_id
from shared.metrics import MetricsRegistry
from shared.models import (
    CapabilitiesResponse,
    LiveHealthResponse,
    ReadyHealthResponse,
    STTCapabilities,
    STTTranscriptionResponse,
    TTSCapabilities,
)
from tts import StubTTSWorker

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


def _remote_asr_worker(settings: Settings, engine: str):
    if engine == WHISPER_ASR_ENGINE:
        return RemoteASRWorker(settings, settings.asr_whisper_service_url)
    return RemoteASRWorker(settings, settings.asr_primary_service_url)


def _asr_worker(settings: Settings):
    if settings.asr_worker_mode == "stub":
        return StubASRWorker(settings)
    return _remote_asr_worker(settings, normalize_asr_engine(settings.asr_default_engine))


def _asr_workers(settings: Settings):
    if settings.asr_worker_mode == "stub":
        return {
            WHISPER_ASR_ENGINE: StubASRWorker(settings),
            PRIMARY_ASR_ENGINE: StubASRWorker(settings),
        }
    return {
        WHISPER_ASR_ENGINE: _remote_asr_worker(settings, WHISPER_ASR_ENGINE),
        PRIMARY_ASR_ENGINE: _remote_asr_worker(settings, PRIMARY_ASR_ENGINE),
    }


def create_app(settings: Settings | None = None, asr_worker=None, tts_worker=None, asr_workers=None) -> FastAPI:
    settings = settings or load_settings()
    default_asr_engine = normalize_asr_engine(settings.asr_default_engine or DEFAULT_ASR_ENGINE)
    configure_logging(settings.log_level)
    logger = get_logger("gateway.app")

    app = FastAPI(
        title="Goteverse Speech Services",
        version=settings.version,
        docs_url=f"{settings.route_prefix}/docs",
        redoc_url=None,
        openapi_url=f"{settings.route_prefix}/openapi.json",
    )

    app.state.settings = settings
    app.state.default_asr_engine = default_asr_engine
    app.state.metrics = MetricsRegistry()
    if asr_workers is not None:
        app.state.asr_workers = asr_workers
    elif asr_worker is not None:
        app.state.asr_workers = {
            default_asr_engine: asr_worker,
            PRIMARY_ASR_ENGINE: asr_worker,
        }
    else:
        app.state.asr_workers = _asr_workers(settings)
    app.state.asr_worker = app.state.asr_workers.get(default_asr_engine) or _asr_worker(settings)
    app.state.tts_worker = tts_worker or StubTTSWorker(settings)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(settings.cors_origins),
        allow_credentials=False,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["*"],
        expose_headers=[settings.request_id_header],
    )

    @app.middleware("http")
    async def request_context_middleware(request: Request, call_next):
        request_id = request.headers.get(settings.request_id_header) or f"req_{uuid.uuid4().hex}"
        token = set_request_id(request_id)
        started = time.perf_counter()
        status_code = 500
        metrics: MetricsRegistry = request.app.state.metrics
        metrics.start_request()

        try:
            response = await call_next(request)
            status_code = response.status_code
            response.headers[settings.request_id_header] = request_id
            return response
        finally:
            elapsed_ms = int((time.perf_counter() - started) * 1000)
            metrics.finish_request(request.method, request.url.path, status_code)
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

    prefix = settings.route_prefix

    @app.get(f"{prefix}/health/live", response_model=LiveHealthResponse)
    async def health_live() -> LiveHealthResponse:
        return LiveHealthResponse(
            status="live",
            service=settings.service_name,
            version=settings.version,
        )

    @app.get(f"{prefix}/health/ready", response_model=ReadyHealthResponse)
    async def health_ready(request: Request) -> ReadyHealthResponse:
        return ReadyHealthResponse(
            status="ready",
            service=settings.service_name,
            version=settings.version,
            components=[
                request.app.state.asr_workers[request.app.state.default_asr_engine].status(),
                request.app.state.tts_worker.status(),
            ],
        )

    @app.get(f"{prefix}/capabilities", response_model=CapabilitiesResponse)
    async def capabilities(request: Request) -> CapabilitiesResponse:
        default_engine = request.app.state.default_asr_engine
        asr_status = request.app.state.asr_workers[default_engine].status()
        return CapabilitiesResponse(
            stt=STTCapabilities(
                languages=list(settings.stt_languages),
                auto_detect=True,
                streaming=False,
                default_engine=default_engine,
                engines=settings.asr_available_engines,
                max_duration_s=settings.stt_max_duration_s,
                max_upload_mb=settings.stt_max_upload_mb,
                models=settings.asr_models_by_language,
                model_revisions=settings.asr_model_revisions_by_language,
                benchmark_models=settings.asr_benchmark_models,
                benchmark_model_revisions=settings.asr_benchmark_revisions,
                max_active_requests=settings.asr_max_active_requests,
                max_queue_size=settings.asr_max_queue_size,
                status=asr_status.status,
            ),
            tts=TTSCapabilities(
                languages=list(settings.tts_languages),
                default_engine=settings.tts_primary_engine,
                fallback_engine=settings.tts_fallback_engine,
                voices=settings.tts_voice_capabilities,
                max_text_chars=settings.tts_max_text_chars,
                max_active_requests=settings.tts_max_active_requests,
                max_queue_size=settings.tts_max_queue_size,
                cache_dir=settings.cache_dir,
                primary_revision=settings.tts_primary_revision,
                primary_package_sha256=settings.tts_primary_package_sha256,
                fallback_revision=settings.tts_fallback_revision,
                status="stub",
            ),
        )

    @app.post(f"{prefix}/stt/transcriptions", response_model=STTTranscriptionResponse)
    async def stt_transcriptions(
        request: Request,
        audio: Annotated[UploadFile, File()],
        language: Annotated[str | None, Form()] = None,
        engine: Annotated[str | None, Form()] = None,
        mode: Annotated[str, Form()] = "final",
        request_id: Annotated[str | None, Form()] = None,
    ):
        request_id = request_id or request.headers.get(settings.request_id_header) or f"stt_{uuid.uuid4().hex}"
        try:
            language = normalize_api_language(language)
        except ValueError:
            return speech_error_response(
                status_code=400,
                code="unsupported_language",
                message="Unsupported speech recognition language.",
            )
        try:
            engine = normalize_asr_engine(engine or request.app.state.default_asr_engine)
        except ValueError:
            return speech_error_response(
                status_code=400,
                code="unsupported_engine",
                message="Unsupported speech recognition engine.",
            )

        if mode != "final":
            return speech_error_response(
                status_code=400,
                code="unsupported_format",
                message="Only final transcription uploads are supported.",
            )

        content_type = (audio.content_type or "application/octet-stream").split(";", 1)[0].strip().lower()
        if content_type not in SUPPORTED_AUDIO_CONTENT_TYPES:
            return speech_error_response(
                status_code=415,
                code="unsupported_format",
                message="Unsupported audio format.",
            )

        audio_bytes = await audio.read()
        max_upload_bytes = settings.stt_max_upload_mb * 1024 * 1024
        if len(audio_bytes) > max_upload_bytes:
            return speech_error_response(
                status_code=413,
                code="payload_too_large",
                message="Audio upload is too large.",
            )

        worker = request.app.state.asr_workers.get(engine)
        if worker is None:
            return speech_error_response(
                status_code=503,
                code="model_unavailable",
                message="Requested speech recognition engine is not configured.",
            )

        try:
            return await worker.transcribe(
                TranscriptionInput(
                    audio_bytes=audio_bytes,
                    content_type=content_type,
                    language=language,
                    request_id=request_id,
                    mode=mode,
                    engine=engine,
                )
            )
        except SpeechServiceError as exc:
            return speech_error_response(
                status_code=exc.status_code,
                code=exc.code,
                message=exc.message,
                retry_after_ms=exc.retry_after_ms,
            )

    @app.get(f"{prefix}/metrics", response_class=PlainTextResponse)
    async def metrics(request: Request) -> PlainTextResponse:
        registry: MetricsRegistry = request.app.state.metrics
        text = registry.render_prometheus(include_asr=False)
        asr_worker = request.app.state.asr_worker
        if hasattr(asr_worker, "metrics_text"):
            text += await asr_worker.metrics_text()
        return PlainTextResponse(text, media_type="text/plain; version=0.0.4")

    return app


app = create_app()
