from __future__ import annotations

import argparse
import json
import time
from pathlib import Path
from typing import Any

try:
    from scripts.stt_eval_utils import (
        ResourceSampler,
        post_transcription,
        print_progress,
        result_for_item,
        summarize_results,
    )
except ModuleNotFoundError:
    from stt_eval_utils import ResourceSampler, post_transcription, print_progress, result_for_item, summarize_results

DEFAULT_DATASET = "fixie-ai/common_voice_17_0"
DEFAULT_DATASET_CONFIG = "sv-SE"


def _load_dataset(dataset_name: str, split: str, cache_dir: Path, limit: int | None):
    from datasets import Audio, load_dataset

    data_files = {split: f"hf://datasets/{dataset_name}/{DEFAULT_DATASET_CONFIG}/{split}/**/*.parquet"}
    dataset = load_dataset("parquet", data_files=data_files, split=split, cache_dir=str(cache_dir))
    if limit is not None:
        dataset = dataset.select(range(min(limit, len(dataset))))
    return dataset.cast_column("audio", Audio(decode=False))


def _audio_payload(item: dict[str, Any]) -> tuple[bytes, str, str]:
    audio = item["audio"]
    path = str(audio.get("path") or item.get("path") or "sample.mp3")
    filename = Path(path).name or "sample.mp3"
    content_type = "audio/mpeg" if filename.lower().endswith(".mp3") else "application/octet-stream"
    return audio["bytes"], filename, content_type


def main() -> int:
    parser = argparse.ArgumentParser(description="Evaluate one speech gateway engine on Common Voice Swedish.")
    parser.add_argument(
        "--endpoint",
        default="http://127.0.0.1:8088/speech/v1/stt/transcriptions",
        help="Gateway STT endpoint.",
    )
    parser.add_argument("--engine", required=True, help="Gateway engine to evaluate, for example primary or whisper.")
    parser.add_argument("--model-label", required=True, help="Human-readable model label stored in the report.")
    parser.add_argument("--dataset", default=DEFAULT_DATASET, help="Hugging Face dataset repository.")
    parser.add_argument("--split", default="test", help="Common Voice split to evaluate.")
    parser.add_argument("--limit", type=int, help="Optional item limit for smoke or partial runs.")
    parser.add_argument(
        "--language-mode",
        choices=["forced", "auto"],
        default="forced",
        help="Force Swedish language hints or rely on model language detection.",
    )
    parser.add_argument(
        "--dataset-cache",
        type=Path,
        default=Path("data/common-voice"),
        help="Ignored local dataset cache directory.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        required=True,
        help="JSON report path, typically under reports/local/.",
    )
    parser.add_argument("--timeout-s", type=float, default=240.0, help="Per-request timeout in seconds.")
    parser.add_argument("--resource-pid", type=int, help="Optional ASR worker PID for RAM/VRAM sampling.")
    parser.add_argument("--resource-port", type=int, help="Optional ASR worker listen port for RAM/VRAM sampling.")
    parser.add_argument("--gpu-baseline-mb", type=int, help="GPU memory.used baseline before starting the ASR worker.")
    parser.add_argument("--progress-every", type=int, default=100, help="Progress and resource sample interval.")
    args = parser.parse_args()

    dataset = _load_dataset(args.dataset, args.split, args.dataset_cache, args.limit)
    results = []
    resources = ResourceSampler(pid=args.resource_pid, port=args.resource_port, gpu_baseline_mb=args.gpu_baseline_mb)
    started = time.perf_counter()
    resources.sample("start", progress=0, elapsed_s=0)
    for index, item in enumerate(dataset):
        reference = item["sentence"]
        audio_bytes, filename, content_type = _audio_payload(item)
        response = post_transcription(
            args.endpoint,
            args.engine,
            audio_bytes,
            args.language_mode,
            args.timeout_s,
            filename=filename,
            content_type=content_type,
        )
        item_id = item.get("path") or item.get("client_id")
        results.append(result_for_item(index, item_id, reference, response))
        if (index + 1) % args.progress_every == 0:
            elapsed = time.perf_counter() - started
            resources.sample("progress", progress=index + 1, elapsed_s=elapsed)
            print_progress(index + 1, summarize_results(results, elapsed, resources.summary()))

    elapsed_s = time.perf_counter() - started
    resources.sample("final", progress=len(results), elapsed_s=elapsed_s)
    output = {
        "dataset": {
            "name": args.dataset,
            "config": DEFAULT_DATASET_CONFIG,
            "split": args.split,
            "cache_dir": str(args.dataset_cache),
            "limit": args.limit,
            "data_files": f"{DEFAULT_DATASET_CONFIG}/{args.split}/**/*.parquet",
        },
        "model_label": args.model_label,
        "engine": args.engine,
        "language_mode": args.language_mode,
        "summary": summarize_results(results, elapsed_s, resources.summary()),
        "resource_samples": resources.samples,
        "results": results,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(output, indent=2, ensure_ascii=True) + "\n", encoding="utf-8")
    print(
        json.dumps({"output": str(args.output), "summary": output["summary"]}, indent=2, ensure_ascii=True),
        flush=True,
    )
    return 0 if output["summary"]["failed"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
