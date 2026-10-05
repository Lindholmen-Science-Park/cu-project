from __future__ import annotations

import time
import uuid
from typing import Annotated

from fastapi import FastAPI, File, Form, Request, Response, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, PlainTextResponse

from asr import RemoteASRWorker, StubASRWorker, TranscriptionInput
from asr.engines import DEFAULT_ASR_ENGINE, WHISPER_ASR_ENGINE, normalize_asr_engine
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
    TTSSynthesisRequest,
    TTSSynthesisResponse,
)
from tts import RemoteTTSWorker, StubTTSWorker, SynthesisInput
from tts.cache import cache_media_type, normalize_tts_format, normalize_tts_text, safe_cache_path
from tts.engines import CHATTERBOX_TTS_ENGINE, PIPER_TTS_ENGINE, normalize_tts_engine
from tts.languages import normalize_tts_language
from tts.voices import VoiceCatalog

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

STT_UPLOAD_READ_CHUNK_BYTES = 1024 * 1024
STT_MULTIPART_OVERHEAD_BYTES = 64 * 1024


def _max_stt_upload_bytes(settings: Settings) -> int:
    return settings.stt_max_upload_mb * 1024 * 1024


def _stt_payload_too_large_response():
    return speech_error_response(
        status_code=413,
        code="payload_too_large",
        message="Audio upload is too large.",
    )


def _stt_request_content_length_exceeds_limit(request: Request, settings: Settings) -> bool:
    if request.method.upper() != "POST":
        return False
    if request.url.path != f"{settings.route_prefix}/stt/transcriptions":
        return False

    content_length = request.headers.get("content-length")
    if content_length is None:
        return False
    try:
        request_size = int(content_length)
    except ValueError:
        return False
    return request_size > _max_stt_upload_bytes(settings) + STT_MULTIPART_OVERHEAD_BYTES


async def _read_upload_file_limited(audio: UploadFile, max_bytes: int) -> bytes | None:
    audio_bytes = bytearray()
    while True:
        read_size = min(STT_UPLOAD_READ_CHUNK_BYTES, max_bytes - len(audio_bytes) + 1)
        chunk = await audio.read(read_size)
        if not chunk:
            return bytes(audio_bytes)
        if len(audio_bytes) + len(chunk) > max_bytes:
            return None
        audio_bytes.extend(chunk)


def _remote_asr_worker(settings: Settings):
    return RemoteASRWorker(settings, settings.asr_whisper_service_url)


def _asr_worker(settings: Settings):
    if settings.asr_worker_mode == "stub":
        return StubASRWorker(settings)
    return _remote_asr_worker(settings)


def _asr_workers(settings: Settings):
    if settings.asr_worker_mode == "stub":
        return {
            WHISPER_ASR_ENGINE: StubASRWorker(settings),
        }
    return {
        WHISPER_ASR_ENGINE: _remote_asr_worker(settings),
    }


def _remote_tts_worker(settings: Settings):
    if settings.tts_default_engine.strip().lower() == PIPER_TTS_ENGINE:
        return RemoteTTSWorker(settings, settings.tts_piper_service_url)
    return RemoteTTSWorker(settings, settings.tts_chatterbox_service_url)


def _tts_worker(settings: Settings):
    if settings.tts_worker_mode == "stub":
        return StubTTSWorker(settings)
    return _remote_tts_worker(settings)


def _tts_workers(settings: Settings):
    if settings.tts_worker_mode == "stub":
        return {
            CHATTERBOX_TTS_ENGINE: StubTTSWorker(settings),
        }
    if settings.tts_default_engine.strip().lower() == PIPER_TTS_ENGINE:
        return {
            PIPER_TTS_ENGINE: _remote_tts_worker(settings),
        }
    return {
        CHATTERBOX_TTS_ENGINE: _remote_tts_worker(settings),
    }


def _tts_voice_capabilities(settings: Settings) -> list[dict[str, str]]:
    try:
        catalog = VoiceCatalog.load(settings.tts_voice_manifest)
    except Exception:
        return settings.tts_voice_capabilities
    capabilities = catalog.capabilities()
    existing_ids = {voice["id"] for voice in capabilities}
    return [
        *capabilities,
        *(voice for voice in settings.tts_voice_capabilities if voice["id"] not in existing_ids),
    ]


def create_app(
    settings: Settings | None = None,
    asr_worker=None,
    tts_worker=None,
    asr_workers=None,
    tts_workers=None,
) -> FastAPI:
    settings = settings or load_settings()
    default_asr_engine = normalize_asr_engine(settings.asr_default_engine or DEFAULT_ASR_ENGINE)
    default_tts_engine = normalize_tts_engine(settings.tts_default_engine)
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
    app.state.default_tts_engine = default_tts_engine
    app.state.metrics = MetricsRegistry()
    if asr_workers is not None:
        app.state.asr_workers = asr_workers
    elif asr_worker is not None:
        app.state.asr_workers = {
            default_asr_engine: asr_worker,
        }
    else:
        app.state.asr_workers = _asr_workers(settings)
    app.state.asr_worker = app.state.asr_workers.get(default_asr_engine) or _asr_worker(settings)
    if tts_workers is not None:
        app.state.tts_workers = tts_workers
    elif tts_worker is not None:
        app.state.tts_workers = {
            default_tts_engine: tts_worker,
        }
    else:
        app.state.tts_workers = _tts_workers(settings)
    app.state.tts_worker = app.state.tts_workers.get(default_tts_engine) or _tts_worker(settings)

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
            if _stt_request_content_length_exceeds_limit(request, settings):
                response = _stt_payload_too_large_response()
                status_code = response.status_code
                response.headers[settings.request_id_header] = request_id
                return response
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
    async def health_ready(request: Request, response: Response) -> ReadyHealthResponse:
        components = [
            request.app.state.asr_workers[request.app.state.default_asr_engine].status(),
            request.app.state.tts_workers[request.app.state.default_tts_engine].status(),
        ]
        ready = all(component.accepting_requests for component in components)
        if not ready:
            response.status_code = 503
        return ReadyHealthResponse(
            status="ready" if ready else "unavailable",
            service=settings.service_name,
            version=settings.version,
            components=components,
        )

    @app.get(f"{prefix}/capabilities", response_model=CapabilitiesResponse)
    async def capabilities(request: Request) -> CapabilitiesResponse:
        default_engine = request.app.state.default_asr_engine
        default_tts_engine = request.app.state.default_tts_engine
        asr_status = request.app.state.asr_workers[default_engine].status()
        tts_status = request.app.state.tts_workers[default_tts_engine].status()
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
                max_active_requests=settings.asr_max_active_requests,
                max_queue_size=settings.asr_max_queue_size,
                status=asr_status.status,
            ),
            tts=TTSCapabilities(
                languages=list(settings.tts_languages),
                default_engine=default_tts_engine,
                engines=settings.tts_available_engines,
                voices=_tts_voice_capabilities(settings),
                max_text_chars=settings.tts_max_text_chars,
                max_active_requests=settings.tts_max_active_requests,
                max_queue_size=settings.tts_max_queue_size,
                cache_dir=settings.tts_cache_dir,
                status=tts_status.status,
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

        audio_bytes = await _read_upload_file_limited(audio, _max_stt_upload_bytes(settings))
        if audio_bytes is None:
            return _stt_payload_too_large_response()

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

    @app.post(f"{prefix}/tts", response_model=TTSSynthesisResponse)
    async def tts_synthesize(request: Request, body: TTSSynthesisRequest):
        route = f"{prefix}/tts"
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
            engine = normalize_tts_engine(body.engine, default=request.app.state.default_tts_engine)
        except ValueError:
            request.app.state.metrics.record_speech_error(route, "unsupported_engine")
            return speech_error_response(400, "unsupported_engine", "Unsupported speech synthesis engine.")
        try:
            audio_format = normalize_tts_format(body.format)
        except ValueError:
            request.app.state.metrics.record_speech_error(route, "unsupported_format")
            return speech_error_response(400, "unsupported_format", "Unsupported speech synthesis audio format.")

        worker = request.app.state.tts_workers.get(engine)
        if worker is None:
            request.app.state.metrics.record_speech_error(route, "model_unavailable")
            return speech_error_response(
                503, "model_unavailable", "Requested speech synthesis engine is not configured."
            )

        try:
            result = await worker.synthesize(
                SynthesisInput(
                    text=text,
                    language=language,
                    voice_id=body.voice_id,
                    engine=engine,
                    format=audio_format,
                    request_id=request_id,
                )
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
        except SpeechServiceError as exc:
            request.app.state.metrics.record_speech_error(route, exc.code)
            return speech_error_response(
                status_code=exc.status_code,
                code=exc.code,
                message=exc.message,
                retry_after_ms=exc.retry_after_ms,
            )

    @app.get(f"{prefix}/tts/cache/{{filename}}")
    async def tts_cache(filename: str):
        try:
            path = safe_cache_path(settings.tts_cache_dir, filename)
        except ValueError:
            return speech_error_response(404, "unsupported_format", "Generated audio was not found.")
        if not path.exists() or not path.is_file():
            return speech_error_response(404, "unsupported_format", "Generated audio was not found.")
        return FileResponse(path, media_type=cache_media_type(filename))

    @app.get(f"{prefix}/metrics", response_class=PlainTextResponse)
    async def metrics(request: Request) -> PlainTextResponse:
        registry: MetricsRegistry = request.app.state.metrics
        text = registry.render_prometheus(include_asr=False)
        asr_worker = request.app.state.asr_workers[request.app.state.default_asr_engine]
        if hasattr(asr_worker, "metrics_text"):
            text += await asr_worker.metrics_text()
        tts_worker = request.app.state.tts_workers[request.app.state.default_tts_engine]
        if hasattr(tts_worker, "metrics_text"):
            text += await tts_worker.metrics_text()
        return PlainTextResponse(text, media_type="text/plain; version=0.0.4")

    return app


app = create_app()
