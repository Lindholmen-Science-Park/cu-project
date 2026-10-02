from __future__ import annotations

import asyncio
import importlib.util
import uuid
from typing import Any

from shared.config import Settings
from shared.errors import SpeechServiceError
from shared.models import ComponentStatus

from .audio import convert_wav, probe_duration_ms, write_wav
from .cache import cache_filename, normalize_tts_format, normalize_tts_text, safe_cache_path
from .engines import PIPER_TTS_ENGINE
from .languages import normalize_tts_language
from .piper_voices import default_piper_voices
from .voices import VoiceCatalog, VoiceSpec
from .worker import SynthesisInput, SynthesisResult


class PiperTTSWorker:
    model_id = "piper"

    def __init__(self, settings: Settings, catalog: VoiceCatalog | None = None):
        self._settings = settings
        self._catalog = catalog if catalog is not None else VoiceCatalog(default_piper_voices(settings))
        self._voices: dict[str, Any] = {}
        self._load_error: str | None = None
        self._load_lock = asyncio.Lock()

    async def load(self) -> None:
        async with self._load_lock:
            await asyncio.to_thread(self._check_ready)

    def status(self, queue_depth: int = 0, active_requests: int = 0) -> ComponentStatus:
        voices = self._catalog.for_engine(PIPER_TTS_ENGINE)
        missing = [voice.id for voice in voices if not self._voice_files_ready(voice)]
        piper_ready = importlib.util.find_spec("piper") is not None
        ready = piper_ready and bool(voices) and not missing and self._load_error is None
        return ComponentStatus(
            name="tts",
            status="ready" if ready else "unavailable",
            accepting_requests=ready,
            models_loaded=ready,
            queue_depth=queue_depth,
            details={
                "active_requests": active_requests,
                "engine": PIPER_TTS_ENGINE,
                "device": "cpu",
                "voices": [voice.id for voice in voices],
                "missing_voices": missing,
                "load_error": self._load_error,
            },
        )

    async def synthesize(self, item: SynthesisInput) -> SynthesisResult:
        await self.load()
        return await asyncio.to_thread(self._synthesize_sync, item)

    def _check_ready(self) -> None:
        if importlib.util.find_spec("piper") is None:
            self._load_error = "piper is not installed"
            raise SpeechServiceError(503, "model_unavailable", "Piper is not installed.")
        missing = [
            voice.id
            for voice in self._catalog.for_engine(PIPER_TTS_ENGINE)
            if not self._voice_files_ready(voice)
        ]
        if missing:
            self._load_error = "missing voices: " + ", ".join(missing)
            raise SpeechServiceError(503, "model_unavailable", "Piper voice files are not available.")
        self._load_error = None

    def _synthesize_sync(self, item: SynthesisInput) -> SynthesisResult:
        text = normalize_tts_text(item.text)
        if not text:
            raise SpeechServiceError(400, "unsupported_format", "Text is required for speech synthesis.")
        language = normalize_tts_language(item.language)
        audio_format = normalize_tts_format(item.format)
        voice = self._resolve_voice(language, item.voice_id)
        self._require_voice_files(voice)

        filename = cache_filename(
            PIPER_TTS_ENGINE,
            voice.id,
            language,
            audio_format,
            text,
            cache_key_parts=(voice.id, "piper-cpu-v1"),
        )
        output_path = safe_cache_path(self._settings.tts_cache_dir, filename)
        audio_url = f"{self._settings.route_prefix}/tts/cache/{filename}"
        if output_path.exists():
            return SynthesisResult(
                audio_url=audio_url,
                language=language,
                voice_id=voice.id,
                engine=PIPER_TTS_ENGINE,
                cached=True,
                duration_ms=probe_duration_ms(output_path),
                format=audio_format,
            )

        output_path.parent.mkdir(parents=True, exist_ok=True)
        token = uuid.uuid4().hex
        tmp_wav = output_path.with_name(f".{output_path.stem}.{token}.wav")
        tmp_output = output_path.with_name(f".{output_path.stem}.{token}{output_path.suffix}")
        try:
            samples, sample_rate = self._render(voice, text)
            write_wav(tmp_wav, samples, sample_rate)
            convert_wav(tmp_wav, tmp_output, audio_format)
            tmp_output.replace(output_path)
        except SpeechServiceError:
            raise
        except Exception as exc:
            raise SpeechServiceError(500, "internal", "Piper synthesis failed.") from exc
        finally:
            for path in (tmp_wav, tmp_output):
                path.unlink(missing_ok=True)

        return SynthesisResult(
            audio_url=audio_url,
            language=language,
            voice_id=voice.id,
            engine=PIPER_TTS_ENGINE,
            cached=False,
            duration_ms=probe_duration_ms(output_path),
            format=audio_format,
        )

    def _render(self, voice: VoiceSpec, text: str):
        import numpy as np
        from piper import PiperVoice

        if voice.model_path is None:
            raise SpeechServiceError(503, "model_unavailable", "Piper voice model is not configured.")
        key = str(voice.model_path)
        loaded = self._voices.get(key)
        if loaded is None:
            loaded = PiperVoice.load(key, config_path=str(voice.config_path) if voice.config_path else None)
            self._voices[key] = loaded
        chunks = [chunk.audio_float_array for chunk in loaded.synthesize(text)]
        if not chunks:
            raise SpeechServiceError(500, "internal", "Piper returned no audio.")
        return np.concatenate(chunks), int(loaded.config.sample_rate)

    def _resolve_voice(self, language: str, voice_id: str | None) -> VoiceSpec:
        try:
            return self._catalog.resolve(PIPER_TTS_ENGINE, language, voice_id)
        except KeyError as exc:
            raise SpeechServiceError(400, "unsupported_voice", "Requested Piper voice is not configured.") from exc

    @staticmethod
    def _voice_files_ready(voice: VoiceSpec) -> bool:
        return (
            voice.model_path is not None
            and voice.model_path.is_file()
            and voice.config_path is not None
            and voice.config_path.is_file()
        )

    def _require_voice_files(self, voice: VoiceSpec) -> None:
        if not self._voice_files_ready(voice):
            raise SpeechServiceError(503, "model_unavailable", "Piper voice files are not available.")
