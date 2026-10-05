from __future__ import annotations

from pathlib import Path

from shared.config import Settings

from .engines import PIPER_TTS_ENGINE
from .voices import VoiceSpec

# Female voices for the gateway languages. Spanish uses the female es_MX Claude
# model under the es-ES tag the viewer already requests.
PIPER_VOICE_FILES = (
    ("en-US", "en-US-lessac", "en_US-lessac-medium"),
    ("sv-SE", "sv-SE-alma", "sv_SE-alma-medium"),
    ("fr-FR", "fr-FR-siwis", "fr_FR-siwis-medium"),
    ("es-ES", "es-ES-claude", "es_MX-claude-high"),
)


def default_piper_voices(settings: Settings) -> list[VoiceSpec]:
    root = Path(settings.tts_piper_voices_dir)
    voices: list[VoiceSpec] = []
    for language, voice_id, stem in PIPER_VOICE_FILES:
        voices.append(
            VoiceSpec(
                id=voice_id,
                language=language,
                engine=PIPER_TTS_ENGINE,
                model_path=root / f"{stem}.onnx",
                config_path=root / f"{stem}.onnx.json",
            )
        )
    return voices
