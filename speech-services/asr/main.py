from __future__ import annotations

import uvicorn

from shared.config import load_settings


def main() -> None:
    settings = load_settings()
    uvicorn.run(
        "asr.app:app",
        host=settings.asr_host,
        port=settings.asr_whisper_port,
        reload=False,
    )


if __name__ == "__main__":
    main()
