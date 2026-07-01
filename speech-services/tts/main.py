from __future__ import annotations

import uvicorn

from shared.config import load_settings


def main() -> None:
    settings = load_settings()
    uvicorn.run(
        "tts.app:app",
        host=settings.tts_host,
        port=settings.tts_chatterbox_port,
        reload=False,
    )


if __name__ == "__main__":
    main()
