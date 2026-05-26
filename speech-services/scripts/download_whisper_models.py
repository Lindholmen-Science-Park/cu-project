from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from asr.whisper_models import FASTER_WHISPER_ALLOW_PATTERNS
from shared.config import Settings


def _models(settings: Settings, selection: str) -> list[tuple[str, str, str]]:
    candidates = {
        "sv": ("sv", settings.asr_benchmark_models["sv"], settings.asr_benchmark_revisions["sv"]),
        "turbo": ("turbo", settings.asr_benchmark_models["en"], settings.asr_benchmark_revisions["en"]),
    }
    if selection == "all":
        return list(candidates.values())
    return [candidates[selection]]


def main() -> int:
    parser = argparse.ArgumentParser(description="Download pinned faster-whisper benchmark model snapshots.")
    parser.add_argument(
        "--model",
        choices=["sv", "turbo", "all"],
        default="all",
        help="Which pinned benchmark model snapshot to download.",
    )
    args = parser.parse_args()

    settings = Settings()
    Path(settings.asr_model_cache_dir).mkdir(parents=True, exist_ok=True)
    from huggingface_hub import snapshot_download

    results = []
    for name, repo_id, revision in _models(settings, args.model):
        path = snapshot_download(
            repo_id=repo_id,
            revision=revision,
            cache_dir=settings.asr_model_cache_dir,
            allow_patterns=FASTER_WHISPER_ALLOW_PATTERNS,
        )
        results.append(
            {
                "name": name,
                "repo_id": repo_id,
                "revision": revision,
                "path": path,
            }
        )

    print(json.dumps({"ok": True, "models": results}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
