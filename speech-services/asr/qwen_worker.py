from __future__ import annotations

import asyncio
import time
import uuid
from typing import Any

from shared.config import Settings
from shared.errors import SpeechServiceError
from shared.models import ComponentStatus, STTTranscriptionResponse

from .audio_decode import decode_to_mono_16k
from .languages import to_api_language, to_qwen_language
from .vad import SileroVAD
from .worker import TranscriptionInput


def _torch_dtype(name: str):
    import torch

    normalized = name.strip().lower()
    if normalized in {"bf16", "bfloat16"}:
        return torch.bfloat16
    if normalized in {"fp16", "float16", "half"}:
        return torch.float16
    if normalized in {"fp32", "float32"}:
        return torch.float32
    raise ValueError(f"Unsupported Qwen dtype: {name}")


class QwenASRWorker:
    def __init__(self, settings: Settings, vad: SileroVAD):
        self._settings = settings
        self._vad = vad
        self._model: Any | None = None
        self._model_path: str | None = None
        self._load_error: str | None = None
        self._load_lock = asyncio.Lock()

    @property
    def model_id(self) -> str:
        return self._settings.active_asr_model_id

    @property
    def model_revision(self) -> str:
        return self._settings.active_asr_model_revision

    def status(self, queue_depth: int = 0, active_requests: int = 0) -> ComponentStatus:
        return ComponentStatus(
            name="asr",
            status="ready" if self._model is not None else "unavailable",
            accepting_requests=self._model is not None,
            models_loaded=self._model is not None,
            queue_depth=queue_depth,
            details={
                "active_requests": active_requests,
                "active_model": self._settings.asr_active_model,
                "model": self.model_id,
                "revision": self.model_revision,
                "backend": self._settings.asr_backend,
                "model_path": self._model_path,
                "load_error": self._load_error,
            },
        )

    async def load(self) -> None:
        async with self._load_lock:
            if self._model is not None:
                return
            await asyncio.to_thread(self._load_sync)

    def _resolve_model_path(self) -> str:
        from huggingface_hub import snapshot_download

        return snapshot_download(
            repo_id=self.model_id,
            revision=self.model_revision,
            cache_dir=self._settings.asr_model_cache_dir,
            local_files_only=True,
        )

    def _load_sync(self) -> None:
        try:
            from qwen_asr import Qwen3ASRModel

            self._model_path = self._resolve_model_path()
            if self._settings.asr_backend != "transformers":
                raise ValueError("Phase 3 uses the official Qwen Transformers backend.")

            self._model = Qwen3ASRModel.from_pretrained(
                self._model_path,
                dtype=_torch_dtype(self._settings.asr_qwen_dtype),
                device_map="cuda:0",
                max_inference_batch_size=self._settings.asr_qwen_max_inference_batch_size,
                max_new_tokens=self._settings.asr_qwen_max_new_tokens,
            )
            self._vad.load()
            self._load_error = None
        except Exception as exc:
            self._load_error = f"{type(exc).__name__}: {exc}"
            self._model = None
            raise

    async def transcribe(self, item: TranscriptionInput) -> STTTranscriptionResponse:
        if self._model is None:
            raise SpeechServiceError(
                status_code=503,
                code="model_unavailable",
                message="Speech recognition model is not loaded.",
            )

        started = time.perf_counter()
        decoded = await asyncio.to_thread(decode_to_mono_16k, item.audio_bytes)
        if decoded.duration_ms > self._settings.stt_max_duration_s * 1000:
            raise SpeechServiceError(
                status_code=400,
                code="too_long",
                message="Audio is longer than the configured transcription limit.",
            )

        try:
            vad_result = await asyncio.to_thread(self._vad.trim, decoded.samples)
        except ValueError as exc:
            raise SpeechServiceError(
                status_code=400,
                code="vad_no_speech",
                message="No speech detected.",
            ) from exc

        qwen_language = to_qwen_language(item.language)
        transcribe_kwargs = {"audio": (vad_result.samples, decoded.sample_rate)}
        if qwen_language is not None:
            transcribe_kwargs["language"] = qwen_language
        results = await asyncio.to_thread(self._model.transcribe, **transcribe_kwargs)
        if not results:
            raise SpeechServiceError(
                status_code=500,
                code="internal",
                message="Speech recognition returned no result.",
            )

        result = results[0]
        text = (getattr(result, "text", "") or "").strip()
        language = to_api_language(getattr(result, "language", "") or "", fallback=item.language)
        latency_ms = int(round((time.perf_counter() - started) * 1000))
        request_id = item.request_id or f"stt_{uuid.uuid4().hex}"

        return STTTranscriptionResponse(
            id=f"stt_{uuid.uuid4().hex}",
            request_id=request_id,
            status="completed",
            text=text,
            language=language,
            duration_ms=decoded.duration_ms,
            latency_ms=latency_ms,
            model=self.model_id,
            segments=[],
        )
