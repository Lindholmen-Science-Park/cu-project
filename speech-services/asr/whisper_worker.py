from __future__ import annotations

import asyncio
import time
import uuid
from typing import Any

from shared.config import Settings
from shared.errors import SpeechServiceError
from shared.models import ComponentStatus, STTTranscriptionResponse

from .engines import WHISPER_ASR_ENGINE
from .languages import normalize_api_language, to_api_language
from .whisper_models import FASTER_WHISPER_ALLOW_PATTERNS
from .worker import TranscriptionInput


class FasterWhisperASRWorker:
    def __init__(self, settings: Settings):
        self._settings = settings
        self._model: Any | None = None
        self._loaded_language: str | None = None
        self._model_path: str | None = None
        self._load_error: str | None = None
        self._load_lock = asyncio.Lock()

    def _target_language(self, language: str | None) -> str:
        normalized = normalize_api_language(language)
        if self._settings.asr_whisper_use_language_models and normalized in self._settings.asr_benchmark_models:
            return normalized
        default_language = normalize_api_language(self._settings.asr_whisper_default_language)
        return default_language or "en"

    def target_model(self, language: str | None) -> tuple[str, str, str]:
        target_language = self._target_language(language)
        return (
            target_language,
            self._settings.asr_benchmark_models[target_language],
            self._settings.asr_benchmark_revisions[target_language],
        )

    def metric_model_id(self, language: str | None) -> str:
        _, model_id, _ = self.target_model(language)
        return model_id

    def status(self, queue_depth: int = 0, active_requests: int = 0) -> ComponentStatus:
        target_language, model_id, revision = self.target_model(self._loaded_language)
        return ComponentStatus(
            name="asr",
            status="ready" if self._model is not None else "unavailable",
            accepting_requests=self._model is not None,
            models_loaded=self._model is not None,
            queue_depth=queue_depth,
            details={
                "active_requests": active_requests,
                "engine": WHISPER_ASR_ENGINE,
                "loaded_language": self._loaded_language,
                "target_language": target_language,
                "model": model_id,
                "revision": revision,
                "backend": "faster-whisper",
                "device": self._settings.asr_whisper_device,
                "compute_type": self._settings.asr_whisper_compute_type,
                "model_path": self._model_path,
                "load_error": self._load_error,
            },
        )

    async def load(self) -> None:
        await self._ensure_model(self._settings.asr_whisper_default_language)

    async def _ensure_model(self, language: str | None) -> None:
        target_language, _, _ = self.target_model(language)
        async with self._load_lock:
            if self._model is not None and self._loaded_language == target_language:
                return
            await asyncio.to_thread(self._load_sync, target_language)

    def _resolve_model_path(self, model_id: str, revision: str) -> str:
        from huggingface_hub import snapshot_download

        return snapshot_download(
            repo_id=model_id,
            revision=revision,
            cache_dir=self._settings.asr_model_cache_dir,
            allow_patterns=FASTER_WHISPER_ALLOW_PATTERNS,
            local_files_only=True,
        )

    def _load_sync(self, target_language: str) -> None:
        try:
            from faster_whisper import WhisperModel

            model_id = self._settings.asr_benchmark_models[target_language]
            revision = self._settings.asr_benchmark_revisions[target_language]
            self._model_path = self._resolve_model_path(model_id, revision)
            self._model = WhisperModel(
                self._model_path,
                device=self._settings.asr_whisper_device,
                device_index=0,
                compute_type=self._settings.asr_whisper_compute_type,
                cpu_threads=self._settings.asr_whisper_cpu_threads,
                num_workers=self._settings.asr_whisper_num_workers,
            )
            self._loaded_language = target_language
            self._load_error = None
        except Exception as exc:
            self._load_error = f"{type(exc).__name__}: {exc}"
            self._model = None
            self._loaded_language = None
            raise

    async def transcribe(self, item: TranscriptionInput) -> STTTranscriptionResponse:
        await self._ensure_model(item.language)
        if self._model is None:
            raise SpeechServiceError(
                status_code=503,
                code="model_unavailable",
                message="Speech recognition model is not loaded.",
            )

        started = time.perf_counter()
        from .audio_decode import decode_to_mono_16k

        decoded = await asyncio.to_thread(decode_to_mono_16k, item.audio_bytes)
        if decoded.duration_ms > self._settings.stt_max_duration_s * 1000:
            raise SpeechServiceError(
                status_code=400,
                code="too_long",
                message="Audio is longer than the configured transcription limit.",
            )

        vad_samples = await asyncio.to_thread(self._trim_with_vad, decoded.samples)

        whisper_language = normalize_api_language(item.language)
        segment_list, detected = await asyncio.to_thread(self._transcribe_sync, vad_samples, whisper_language)
        text = " ".join(segment["text"] for segment in segment_list if segment["text"]).strip()
        detected_language = to_api_language(detected, fallback=item.language)
        latency_ms = round((time.perf_counter() - started) * 1000)
        request_id = item.request_id or f"stt_{uuid.uuid4().hex}"

        _, model_id, _ = self.target_model(item.language)
        return STTTranscriptionResponse(
            id=f"stt_{uuid.uuid4().hex}",
            request_id=request_id,
            status="completed",
            text=text,
            language=detected_language,
            duration_ms=decoded.duration_ms,
            latency_ms=latency_ms,
            model=model_id,
            segments=segment_list,
        )

    def _trim_with_vad(self, samples):
        if not self._settings.asr_vad_enabled:
            return samples

        from faster_whisper.vad import VadOptions, get_speech_timestamps

        segments = get_speech_timestamps(
            samples,
            VadOptions(
                threshold=self._settings.asr_vad_threshold,
                min_speech_duration_ms=self._settings.asr_vad_min_speech_ms,
                min_silence_duration_ms=self._settings.asr_vad_min_silence_ms,
                speech_pad_ms=self._settings.asr_vad_speech_pad_ms,
            ),
        )
        if not segments:
            raise SpeechServiceError(
                status_code=400,
                code="vad_no_speech",
                message="No speech detected.",
            )

        start = max(0, min(int(segment["start"]) for segment in segments))
        end = min(len(samples), max(int(segment["end"]) for segment in segments))
        if end <= start:
            raise SpeechServiceError(
                status_code=400,
                code="vad_no_speech",
                message="No speech detected.",
            )
        return samples[start:end]

    def _transcribe_sync(self, samples, language: str | None) -> tuple[list[dict[str, float | str]], str]:
        assert self._model is not None
        segments, info = self._model.transcribe(
            samples,
            language=language,
            task="transcribe",
            beam_size=self._settings.asr_whisper_beam_size,
            vad_filter=False,
        )
        segment_list = [
            {
                "start": round(segment.start, 3),
                "end": round(segment.end, 3),
                "text": (segment.text or "").strip(),
            }
            for segment in segments
        ]
        return segment_list, getattr(info, "language", "") or ""
