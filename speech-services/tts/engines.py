from __future__ import annotations

PIPER_TTS_ENGINE = "piper"
CHATTERBOX_TTS_ENGINE = "chatterbox"
AUTO_TTS_ENGINE = "auto"
SUPPORTED_TTS_ENGINES = (PIPER_TTS_ENGINE, CHATTERBOX_TTS_ENGINE)


def normalize_tts_engine(engine: str | None, default: str = PIPER_TTS_ENGINE) -> str:
    normalized = (engine or AUTO_TTS_ENGINE).strip().lower()
    if normalized == AUTO_TTS_ENGINE:
        normalized = default.strip().lower() or PIPER_TTS_ENGINE
    if normalized in SUPPORTED_TTS_ENGINES:
        return normalized
    raise ValueError(normalized)
