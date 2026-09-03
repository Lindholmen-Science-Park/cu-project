from __future__ import annotations

import asyncio
import importlib.util
import inspect
import uuid
from typing import Any

from shared.config import Settings
from shared.errors import SpeechServiceError
from shared.models import ComponentStatus

from .audio import convert_wav, probe_duration_ms, write_wav
from .cache import cache_filename, normalize_tts_format, normalize_tts_text, safe_cache_path
from .chatterbox_models import missing_chatterbox_model_files, validate_chatterbox_model_dir
from .engines import CHATTERBOX_TTS_ENGINE
from .languages import normalize_tts_language, to_model_language
from .voices import VoiceCatalog, VoiceSpec
from .worker import SynthesisInput, SynthesisResult


class ChatterboxTTSWorker:
    model_id = "chatterbox-multilingual"

    def __init__(self, settings: Settings, catalog: VoiceCatalog | None = None):
        self._settings = settings
        self._catalog_error: str | None = None
        if catalog is not None:
            self._catalog = catalog
        else:
            try:
                self._catalog = VoiceCatalog.load(settings.tts_voice_manifest)
            except Exception as exc:
                self._catalog = VoiceCatalog([])
                self._catalog_error = f"{type(exc).__name__}: {exc}"
        self._catalog = self._catalog.with_voices(_default_chatterbox_voices(settings))
        self._model: Any | None = None
        self._sample_rate: int | None = None
        self._load_error: str | None = None
        self._load_lock = asyncio.Lock()

    async def load(self) -> None:
        async with self._load_lock:
            if self._model is not None:
                return
            await asyncio.to_thread(self._load_sync)

    def status(self, queue_depth: int = 0, active_requests: int = 0) -> ComponentStatus:
        voices = self._catalog.for_engine(CHATTERBOX_TTS_ENGINE)
        missing_references = [
            voice.id
            for voice in voices
            if voice.reference_audio_path is not None and not voice.reference_audio_path.exists()
        ]
        dependency_available = importlib.util.find_spec("chatterbox") is not None
        model_dir = self._settings.tts_chatterbox_model_dir
        missing_model_files = (
            missing_chatterbox_model_files(model_dir, self._settings.tts_chatterbox_t3_model) if model_dir else []
        )
        model_artifacts_ready = not model_dir or not missing_model_files
        artifacts_ready = dependency_available and model_artifacts_ready and bool(voices) and not missing_references
        ready = artifacts_ready and (self._model is not None or not self._settings.tts_load_model_on_startup)
        return ComponentStatus(
            name="tts",
            status="ready" if ready else "unavailable",
            accepting_requests=ready,
            models_loaded=self._model is not None,
            queue_depth=queue_depth,
            details={
                "engine": CHATTERBOX_TTS_ENGINE,
                "active_requests": active_requests,
                "device": self._settings.tts_chatterbox_device,
                "t3_model": self._settings.tts_chatterbox_t3_model,
                "model_id": self._settings.tts_chatterbox_model_id,
                "configured_model_revision": self._settings.tts_chatterbox_model_revision,
                "package_revision": self._settings.tts_chatterbox_revision,
                "package_sha256": self._settings.tts_chatterbox_package_sha256,
                "model_source": "local" if model_dir else "pretrained",
                "model_dir": model_dir or None,
                "model_artifacts_ready": model_artifacts_ready,
                "missing_model_files": missing_model_files,
                "dependency_available": dependency_available,
                "voice_manifest": str(self._catalog.manifest_path or self._settings.tts_voice_manifest),
                "voice_count": len(voices),
                "missing_reference_voices": missing_references,
                "cache_dir": self._settings.tts_cache_dir,
                "voice_manifest_error": self._catalog_error,
                "load_error": self._load_error,
            },
        )

    async def synthesize(self, item: SynthesisInput) -> SynthesisResult:
        await self.load()
        return await asyncio.to_thread(self._synthesize_sync, item)

    def _load_sync(self) -> None:
        try:
            import torch
            from chatterbox.mtl_tts import ChatterboxMultilingualTTS

            device = torch.device(self._settings.tts_chatterbox_device)
            model_dir = self._settings.tts_chatterbox_model_dir
            loader = ChatterboxMultilingualTTS.from_local if model_dir else ChatterboxMultilingualTTS.from_pretrained
            model_kwargs = {"device": device}
            if model_dir:
                model_kwargs["ckpt_dir"] = validate_chatterbox_model_dir(
                    model_dir, self._settings.tts_chatterbox_t3_model
                )
            if self._settings.tts_chatterbox_t3_model and "t3_model" in inspect.signature(loader).parameters:
                model_kwargs["t3_model"] = self._settings.tts_chatterbox_t3_model
            model = loader(**model_kwargs)
        except Exception as exc:
            self._load_error = f"{type(exc).__name__}: {exc}"
            self._model = None
            raise SpeechServiceError(503, "model_unavailable", "Chatterbox model is not available.") from exc

        self._model = model
        self._sample_rate = int(getattr(model, "sr", 24000))
        self._load_error = None

    def _synthesize_sync(self, item: SynthesisInput) -> SynthesisResult:
        text = normalize_tts_text(item.text)
        if not text:
            raise SpeechServiceError(400, "unsupported_format", "Text is required for speech synthesis.")
        language = normalize_tts_language(item.language)
        model_language = to_model_language(language)
        audio_format = normalize_tts_format(item.format)
        voice = self._resolve_voice(language, item.voice_id)
        self._require_voice_artifacts(voice)

        filename = cache_filename(
            CHATTERBOX_TTS_ENGINE,
            voice.id,
            language,
            audio_format,
            text,
            cache_key_parts=self._cache_key_parts(voice),
        )
        output_path = safe_cache_path(self._settings.tts_cache_dir, filename)
        audio_url = f"{self._settings.route_prefix}/tts/cache/{filename}"
        if output_path.exists():
            return SynthesisResult(
                audio_url=audio_url,
                language=language,
                voice_id=voice.id,
                engine=CHATTERBOX_TTS_ENGINE,
                cached=True,
                duration_ms=probe_duration_ms(output_path),
                format=audio_format,
            )

        model = self._model
        if model is None:
            raise SpeechServiceError(503, "model_unavailable", "Chatterbox model is not loaded.")

        output_path.parent.mkdir(parents=True, exist_ok=True)
        token = uuid.uuid4().hex
        tmp_wav = output_path.with_name(f".{output_path.stem}.{token}.wav")
        tmp_output = output_path.with_name(f".{output_path.stem}.{token}{output_path.suffix}")
        try:
            generate_kwargs = {"language_id": model_language}
            if voice.reference_audio_path is not None:
                generate_kwargs["audio_prompt_path"] = str(voice.reference_audio_path)
            waveform = model.generate(text, **generate_kwargs)
            write_wav(tmp_wav, waveform, self._sample_rate or 24000)
            convert_wav(tmp_wav, tmp_output, audio_format)
            tmp_output.replace(output_path)
        except RuntimeError as exc:
            raise SpeechServiceError(503, "model_unavailable", str(exc)) from exc
        except Exception as exc:
            raise SpeechServiceError(500, "internal", "Chatterbox synthesis failed.") from exc
        finally:
            for path in (tmp_wav, tmp_output):
                path.unlink(missing_ok=True)

        return SynthesisResult(
            audio_url=audio_url,
            language=language,
            voice_id=voice.id,
            engine=CHATTERBOX_TTS_ENGINE,
            cached=False,
            duration_ms=probe_duration_ms(output_path),
            format=audio_format,
        )

    def _resolve_voice(self, language: str, voice_id: str | None) -> VoiceSpec:
        try:
            return self._catalog.resolve(CHATTERBOX_TTS_ENGINE, language, voice_id)
        except KeyError as exc:
            raise SpeechServiceError(400, "unsupported_voice", "Requested Chatterbox voice is not configured.") from exc

    @staticmethod
    def _require_voice_artifacts(voice: VoiceSpec) -> None:
        if voice.reference_audio_path is not None and not voice.reference_audio_path.exists():
            raise SpeechServiceError(503, "model_unavailable", "Chatterbox reference voice audio is not available.")

    def _cache_key_parts(self, voice: VoiceSpec) -> tuple[str | None, ...]:
        local_model_revision = (
            self._settings.tts_chatterbox_model_revision if self._settings.tts_chatterbox_model_dir else None
        )
        return (
            self._settings.tts_chatterbox_model_id,
            "local" if self._settings.tts_chatterbox_model_dir else "pretrained",
            local_model_revision,
            self._settings.tts_chatterbox_revision,
            self._settings.tts_chatterbox_t3_model,
            self._settings.tts_chatterbox_package_sha256,
            voice.package_sha256,
            str(voice.reference_audio_path or ""),
            "chatterbox-generate-defaults-v1",
        )


def _default_chatterbox_voices(settings: Settings) -> list[VoiceSpec]:
    return [
        VoiceSpec(
            id=f"{language}-guide-chatterbox",
            language=language,
            engine=CHATTERBOX_TTS_ENGINE,
            package_sha256=settings.tts_chatterbox_package_sha256 or None,
        )
        for language in settings.tts_languages
    ]
