from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from huggingface_hub import snapshot_download

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from shared.config import Settings


def _models(settings: Settings, selection: str) -> list[tuple[str, str, str]]:
    candidates = [
        ("small", settings.asr_small_model, settings.asr_small_revision),
        ("primary", settings.asr_primary_model, settings.asr_primary_revision),
    ]
    if selection == "all":
        return candidates
    return [item for item in candidates if item[0] == selection]


def main() -> int:
    parser = argparse.ArgumentParser(description="Download pinned Qwen3-ASR model snapshots.")
    parser.add_argument(
        "--model",
        choices=["small", "primary", "all"],
        default="all",
        help="Which pinned model snapshot to download.",
    )
    args = parser.parse_args()

    settings = Settings()
    Path(settings.asr_model_cache_dir).mkdir(parents=True, exist_ok=True)
    results = []
    for name, repo_id, revision in _models(settings, args.model):
        path = snapshot_download(
            repo_id=repo_id,
            revision=revision,
            cache_dir=settings.asr_model_cache_dir,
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
