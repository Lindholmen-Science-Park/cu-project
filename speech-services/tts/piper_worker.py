from __future__ import annotations

import asyncio
import shutil
import subprocess
import uuid
from pathlib import Path

from shared.config import Settings
from shared.errors import SpeechServiceError
from shared.models import ComponentStatus

from .audio import convert_wav, probe_duration_ms
from .cache import cache_filename, normalize_tts_format, normalize_tts_text, safe_cache_path
from .engines import PIPER_TTS_ENGINE
from .languages import normalize_tts_language
from .voices import VoiceCatalog, VoiceSpec
from .worker import SynthesisInput, SynthesisResult


class PiperTTSWorker:
    model_id = "piper"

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

    async def load(self) -> None:
        return None

    def status(self, queue_depth: int = 0, active_requests: int = 0) -> ComponentStatus:
        binary = self._binary_path()
        voices = self._catalog.for_engine(PIPER_TTS_ENGINE)
        missing_models = [voice.id for voice in voices if voice.model_path is None or not voice.model_path.exists()]
        missing_configs = [
            voice.id for voice in voices if voice.config_path is not None and not voice.config_path.exists()
        ]
        ready = bool(binary and voices and not missing_models and not missing_configs)
        return ComponentStatus(
            name="tts",
            status="ready" if ready else "unavailable",
            accepting_requests=ready,
            models_loaded=ready,
            queue_depth=queue_depth,
            details={
                "engine": PIPER_TTS_ENGINE,
                "active_requests": active_requests,
                "binary": binary,
                "voice_manifest": str(self._catalog.manifest_path or self._settings.tts_voice_manifest),
                "voice_count": len(voices),
                "missing_model_voices": missing_models,
                "missing_config_voices": missing_configs,
                "cache_dir": self._settings.tts_cache_dir,
                "voice_manifest_error": self._catalog_error,
            },
        )

    async def synthesize(self, item: SynthesisInput) -> SynthesisResult:
        return await asyncio.to_thread(self._synthesize_sync, item)

    def _synthesize_sync(self, item: SynthesisInput) -> SynthesisResult:
        text = normalize_tts_text(item.text)
        if not text:
            raise SpeechServiceError(400, "unsupported_format", "Text is required for speech synthesis.")
        language = normalize_tts_language(item.language)
        audio_format = normalize_tts_format(item.format)
        voice = self._resolve_voice(language, item.voice_id)
        binary = self._require_binary()
        self._require_voice_artifacts(voice)

        filename = cache_filename(
            PIPER_TTS_ENGINE,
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
            command = [
                binary,
                "--model",
                str(voice.model_path),
                "--output_file",
                str(tmp_wav),
            ]
            if voice.config_path is not None:
                command.extend(["--config", str(voice.config_path)])
            result = subprocess.run(
                command,
                input=text,
                check=False,
                capture_output=True,
                text=True,
                timeout=self._settings.tts_request_timeout_s,
            )
            if result.returncode != 0:
                detail = result.stderr.strip() or "Piper synthesis failed."
                raise SpeechServiceError(500, "internal", detail)
            convert_wav(tmp_wav, tmp_output, audio_format)
            tmp_output.replace(output_path)
        except subprocess.TimeoutExpired as exc:
            raise SpeechServiceError(503, "model_unavailable", "Piper synthesis timed out.") from exc
        except RuntimeError as exc:
            raise SpeechServiceError(503, "model_unavailable", str(exc)) from exc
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

    def _resolve_voice(self, language: str, voice_id: str | None) -> VoiceSpec:
        try:
            return self._catalog.resolve(PIPER_TTS_ENGINE, language, voice_id)
        except KeyError as exc:
            raise SpeechServiceError(400, "unsupported_voice", "Requested Piper voice is not configured.") from exc

    def _binary_path(self) -> str | None:
        configured = self._settings.tts_piper_bin
        if Path(configured).exists():
            return configured
        return shutil.which(configured)

    def _require_binary(self) -> str:
        binary = self._binary_path()
        if not binary:
            raise SpeechServiceError(503, "model_unavailable", "Piper binary is not available.")
        return binary

    @staticmethod
    def _require_voice_artifacts(voice: VoiceSpec) -> None:
        if voice.model_path is None or not voice.model_path.exists():
            raise SpeechServiceError(503, "model_unavailable", "Piper voice model is not available.")
        if voice.config_path is not None and not voice.config_path.exists():
            raise SpeechServiceError(503, "model_unavailable", "Piper voice config is not available.")

    def _cache_key_parts(self, voice: VoiceSpec) -> tuple[str | None, ...]:
        return (
            self._settings.tts_piper_revision,
            voice.package_sha256,
            str(voice.model_path or ""),
            str(voice.config_path or ""),
            "piper-defaults-v1",
        )
