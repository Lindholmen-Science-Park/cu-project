from __future__ import annotations

WHISPER_ASR_ENGINE = "whisper"
DEFAULT_ASR_ENGINE = WHISPER_ASR_ENGINE
SUPPORTED_ASR_ENGINES = (WHISPER_ASR_ENGINE,)


def normalize_asr_engine(engine: str | None) -> str:
    normalized = (engine or "").strip().lower()
    if normalized == "":
        return DEFAULT_ASR_ENGINE
    if normalized == WHISPER_ASR_ENGINE:
        return WHISPER_ASR_ENGINE
    raise ValueError(normalized)
