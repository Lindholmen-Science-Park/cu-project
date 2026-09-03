from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from shared.config import Settings
from tts.chatterbox_models import required_chatterbox_model_files, validate_chatterbox_model_dir


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Download the pinned Chatterbox snapshot or check required files in an existing local directory."
    )
    parser.add_argument(
        "--output-dir",
        help="Local model directory. Defaults to SPEECH_TTS_CHATTERBOX_MODEL_DIR or model-cache/chatterbox.",
    )
    parser.add_argument(
        "--verify-only",
        action="store_true",
        help="Check required local files without network access; this does not independently prove their revision.",
    )
    args = parser.parse_args()

    settings = Settings()
    output_dir = Path(args.output_dir or settings.tts_chatterbox_model_dir or "model-cache/chatterbox").expanduser()
    required_files = required_chatterbox_model_files(settings.tts_chatterbox_t3_model)

    if not args.verify_only:
        from huggingface_hub import snapshot_download

        output_dir.mkdir(parents=True, exist_ok=True)
        snapshot_download(
            repo_id=settings.tts_chatterbox_model_id,
            revision=settings.tts_chatterbox_model_revision,
            local_dir=output_dir,
            allow_patterns=required_files,
        )

    verified_dir = validate_chatterbox_model_dir(output_dir, settings.tts_chatterbox_t3_model)
    print(
        json.dumps(
            {
                "ok": True,
                "operation": "artifact-check" if args.verify_only else "pinned-download",
                "repo_id": settings.tts_chatterbox_model_id,
                "configured_revision": settings.tts_chatterbox_model_revision,
                "path": str(verified_dir),
                "files": list(required_files),
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
