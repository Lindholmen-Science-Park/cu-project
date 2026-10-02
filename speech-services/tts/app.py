from __future__ import annotations

import time
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import PlainTextResponse

from shared.config import Settings, load_settings
from shared.errors import SpeechServiceError, speech_error_response
from shared.logging import configure_logging, get_logger, reset_request_id, set_request_id
from shared.metrics import MetricsRegistry
from shared.models import ComponentStatus, TTSSynthesisRequest, TTSSynthesisResponse
from shared.queue import AsyncRequestLimiter, QueueFullError

from .cache import normalize_tts_format, normalize_tts_text
from .engines import normalize_tts_engine
from .languages import normalize_tts_language
from .worker import SynthesisInput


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
    from .engines import PIPER_TTS_ENGINE, normalize_tts_engine

    if normalize_tts_engine(settings.tts_engine, default=settings.tts_default_engine) == PIPER_TTS_ENGINE:
        from .piper_worker import PiperTTSWorker

        return PiperTTSWorker(settings)
    from .chatterbox_worker import ChatterboxTTSWorker

    return ChatterboxTTSWorker(settings)


def _worker(app: FastAPI):
    if app.state.worker is None:
        app.state.worker = _default_worker(app.state.settings)
    return app.state.worker


def create_tts_app(settings: Settings | None = None, worker=None) -> FastAPI:
    settings = settings or load_settings()
    configured_engine = normalize_tts_engine(settings.tts_engine, default=settings.tts_default_engine)
    configure_logging(settings.log_level)
    logger = get_logger("tts.app")

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        if settings.tts_load_model_on_startup:
            try:
                await _worker(app).load()
            except Exception:
                logger.exception("tts_model_load_failed")
        yield

    app = FastAPI(
        title="Goteverse TTS Service",
        version=settings.version,
        docs_url="/internal/tts/docs",
        redoc_url=None,
        openapi_url="/internal/tts/openapi.json",
        lifespan=lifespan,
    )
    app.state.settings = settings
    app.state.configured_engine = configured_engine
    app.state.metrics = MetricsRegistry()
    app.state.limiter = AsyncRequestLimiter(settings.tts_max_active_requests, settings.tts_max_queue_size)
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

    @app.get("/internal/tts/status", response_model=ComponentStatus)
    async def status(request: Request) -> ComponentStatus:
        limiter: AsyncRequestLimiter = request.app.state.limiter
        state = limiter.state
        total_mib, free_mib = _gpu_memory_mib()
        request.app.state.metrics.set_tts_request_state(state.active, state.queued)
        request.app.state.metrics.set_tts_gpu_memory(total_mib, free_mib)
        component = _worker(request.app).status(queue_depth=state.queued, active_requests=state.active)
        component.details["gpu_total_mib"] = total_mib
        component.details["gpu_free_mib"] = free_mib
        return component

    @app.get("/internal/tts/metrics", response_class=PlainTextResponse)
    async def metrics(request: Request) -> PlainTextResponse:
        state = request.app.state.limiter.state
        total_mib, free_mib = _gpu_memory_mib()
        request.app.state.metrics.set_tts_request_state(state.active, state.queued)
        request.app.state.metrics.set_tts_gpu_memory(total_mib, free_mib)
        return PlainTextResponse(
            request.app.state.metrics.render_tts_prometheus(),
            media_type="text/plain; version=0.0.4",
        )

    @app.post("/internal/tts/synthesize", response_model=TTSSynthesisResponse)
    async def synthesize(request: Request, body: TTSSynthesisRequest):
        route = "/internal/tts/synthesize"
        request_id = body.request_id or request.headers.get(settings.request_id_header) or f"tts_{uuid.uuid4().hex}"
        try:
            text = normalize_tts_text(body.text)
            if not text:
                request.app.state.metrics.record_speech_error(route, "unsupported_format")
                return speech_error_response(400, "unsupported_format", "Text is required for speech synthesis.")
            if len(text) > settings.tts_max_text_chars:
                request.app.state.metrics.record_speech_error(route, "too_long")
                return speech_error_response(413, "too_long", "Text is too long for speech synthesis.")
            language = normalize_tts_language(body.language)
        except ValueError:
            request.app.state.metrics.record_speech_error(route, "unsupported_language")
            return speech_error_response(400, "unsupported_language", "Unsupported speech synthesis language.")
        try:
            audio_format = normalize_tts_format(body.format)
        except ValueError:
            request.app.state.metrics.record_speech_error(route, "unsupported_format")
            return speech_error_response(400, "unsupported_format", "Unsupported speech synthesis audio format.")
        try:
            engine = normalize_tts_engine(body.engine, default=request.app.state.configured_engine)
        except ValueError:
            request.app.state.metrics.record_speech_error(route, "unsupported_engine")
            return speech_error_response(400, "unsupported_engine", "Unsupported speech synthesis engine.")
        if engine != request.app.state.configured_engine:
            request.app.state.metrics.record_speech_error(route, "unsupported_engine")
            return speech_error_response(
                400, "unsupported_engine", "This TTS sidecar is not configured for that engine."
            )

        limiter: AsyncRequestLimiter = request.app.state.limiter
        try:
            async with limiter.slot():
                state = limiter.state
                request.app.state.metrics.set_tts_request_state(state.active, state.queued)
                started = time.perf_counter()
                result = await _worker(request.app).synthesize(
                    SynthesisInput(
                        text=text,
                        language=language,
                        voice_id=body.voice_id,
                        engine=engine,
                        format=audio_format,
                        request_id=request_id,
                    )
                )
                latency_ms = round((time.perf_counter() - started) * 1000)
                request.app.state.metrics.record_tts_synthesis(
                    engine=result.engine,
                    language=result.language,
                    status="completed",
                    latency_ms=latency_ms,
                )
                return TTSSynthesisResponse(
                    audio_url=result.audio_url,
                    language=result.language,
                    voice_id=result.voice_id,
                    engine=result.engine,
                    cached=result.cached,
                    duration_ms=result.duration_ms,
                    format=result.format,
                )
        except QueueFullError:
            request.app.state.metrics.record_speech_error(route, "queue_full")
            return speech_error_response(
                429,
                "queue_full",
                "Speech synthesis is busy. Please try again.",
                retry_after_ms=2000,
            )
        except SpeechServiceError as exc:
            request.app.state.metrics.record_speech_error(route, exc.code)
            request.app.state.metrics.record_tts_synthesis(
                engine=engine,
                language=language,
                status=exc.code,
                latency_ms=0,
            )
            return speech_error_response(exc.status_code, exc.code, exc.message, exc.retry_after_ms)
        except Exception:
            request.app.state.metrics.record_speech_error(route, "internal")
            logger.exception("tts_synthesis_failed")
            return speech_error_response(500, "internal", "Speech synthesis failed.")

    return app


app = create_tts_app()
