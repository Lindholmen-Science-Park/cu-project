from __future__ import annotations

CHATTERBOX_TTS_ENGINE = "chatterbox"
PIPER_TTS_ENGINE = "piper"
AUTO_TTS_ENGINE = "auto"
DEFAULT_TTS_ENGINE = CHATTERBOX_TTS_ENGINE
SUPPORTED_TTS_ENGINES = (CHATTERBOX_TTS_ENGINE, PIPER_TTS_ENGINE)


def normalize_tts_engine(engine: str | None, default: str = DEFAULT_TTS_ENGINE) -> str:
    normalized = (engine or AUTO_TTS_ENGINE).strip().lower()
    if normalized == AUTO_TTS_ENGINE:
        normalized = default.strip().lower() or DEFAULT_TTS_ENGINE
    if normalized in SUPPORTED_TTS_ENGINES:
        return normalized
    raise ValueError(normalized)
