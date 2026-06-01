from __future__ import annotations

import uvicorn

from shared.config import load_settings
from tts.engines import CHATTERBOX_TTS_ENGINE, normalize_tts_engine


def main() -> None:
    settings = load_settings()
    engine = normalize_tts_engine(settings.tts_engine, default=settings.tts_default_engine)
    port = settings.tts_chatterbox_port if engine == CHATTERBOX_TTS_ENGINE else settings.tts_piper_port
    uvicorn.run(
        "tts.app:app",
        host=settings.tts_host,
        port=port,
        reload=False,
    )


if __name__ == "__main__":
    main()
