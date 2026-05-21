from __future__ import annotations

import time
import uuid

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import PlainTextResponse

from asr import StubASRWorker
from shared.config import Settings, load_settings
from shared.logging import configure_logging, get_logger, reset_request_id, set_request_id
from shared.metrics import MetricsRegistry
from shared.models import (
    CapabilitiesResponse,
    LiveHealthResponse,
    ReadyHealthResponse,
    STTCapabilities,
    TTSCapabilities,
)
from tts import StubTTSWorker


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or load_settings()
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
    app.state.metrics = MetricsRegistry()
    app.state.asr_worker = StubASRWorker(settings)
    app.state.tts_worker = StubTTSWorker(settings)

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
                request.app.state.asr_worker.status(),
                request.app.state.tts_worker.status(),
            ],
        )

    @app.get(f"{prefix}/capabilities", response_model=CapabilitiesResponse)
    async def capabilities() -> CapabilitiesResponse:
        return CapabilitiesResponse(
            stt=STTCapabilities(
                languages=list(settings.stt_languages),
                streaming=False,
                max_duration_s=settings.stt_max_duration_s,
                max_upload_mb=settings.stt_max_upload_mb,
                models=settings.asr_models_by_language,
                model_revisions=settings.asr_model_revisions_by_language,
                fallback_models=settings.asr_fallback_models,
                fallback_model_revisions=settings.asr_fallback_revisions,
                max_active_requests=settings.asr_max_active_requests,
                max_queue_size=settings.asr_max_queue_size,
                status="stub",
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

    @app.get(f"{prefix}/metrics", response_class=PlainTextResponse)
    async def metrics(request: Request) -> PlainTextResponse:
        registry: MetricsRegistry = request.app.state.metrics
        return PlainTextResponse(
            registry.render_prometheus(),
            media_type="text/plain; version=0.0.4",
        )

    return app


app = create_app()
