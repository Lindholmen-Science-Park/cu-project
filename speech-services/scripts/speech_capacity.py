from __future__ import annotations

import argparse
import asyncio
import json
import statistics
import time
from pathlib import Path
from typing import Any

import httpx
from stt_eval_utils import ResourceSampler, percentile


def _custom_sample(spec: str) -> tuple[str, bytes, str]:
    language, path_text = spec.split("=", 1)
    path = Path(path_text)
    content_type = {
        ".wav": "audio/wav",
        ".webm": "audio/webm",
        ".ogg": "audio/ogg",
        ".mp3": "audio/mpeg",
        ".mp4": "audio/mp4",
        ".m4a": "audio/mp4",
        ".aac": "audio/aac",
    }.get(path.suffix.lower(), "application/octet-stream")
    return language.strip().lower(), path.read_bytes(), content_type


async def _post_stt(
    client: httpx.AsyncClient,
    gateway: str,
    engine: str,
    sample: tuple[str, bytes, str],
    force_language: bool,
) -> dict[str, Any]:
    language, audio_bytes, content_type = sample
    data = {"mode": "final", "engine": engine}
    if force_language:
        data["language"] = language
    files = {"audio": ("sample", audio_bytes, content_type)}
    started = time.perf_counter()
    try:
        response = await client.post(f"{gateway}/speech/v1/stt/transcriptions", data=data, files=files)
    except httpx.HTTPError as exc:
        return _exception_result("stt", started, exc)
    return _result("stt", started, response)


async def _post_tts(
    client: httpx.AsyncClient,
    gateway: str,
    engine: str,
    language: str,
    text: str,
    voice_id: str | None,
    audio_format: str,
) -> dict[str, Any]:
    payload = {
        "text": text,
        "language": language,
        "engine": engine,
        "format": audio_format,
    }
    if voice_id:
        payload["voice_id"] = voice_id
    started = time.perf_counter()
    try:
        response = await client.post(f"{gateway}/speech/v1/tts", json=payload)
    except httpx.HTTPError as exc:
        return _exception_result("tts", started, exc)
    return _result("tts", started, response)


def _result(kind: str, started: float, response: httpx.Response) -> dict[str, Any]:
    latency_ms = round((time.perf_counter() - started) * 1000)
    try:
        payload = response.json()
    except Exception:
        payload = {"text": response.text}
    return {
        "kind": kind,
        "ok": response.status_code == 200,
        "status_code": response.status_code,
        "latency_ms": latency_ms,
        "payload": payload,
    }


def _exception_result(kind: str, started: float, exc: httpx.HTTPError) -> dict[str, Any]:
    return {
        "kind": kind,
        "ok": False,
        "status_code": 0,
        "latency_ms": round((time.perf_counter() - started) * 1000),
        "payload": {
            "error": {
                "code": type(exc).__name__,
                "message": str(exc),
            }
        },
    }


async def _sample_resources(samplers: list[ResourceSampler], done: asyncio.Event, started: float) -> None:
    while not done.is_set():
        elapsed_s = time.perf_counter() - started
        for sampler in samplers:
            sampler.sample("running", elapsed_s=elapsed_s)
        try:
            await asyncio.wait_for(done.wait(), timeout=1.0)
        except TimeoutError:
            continue


async def _run(args: argparse.Namespace) -> dict[str, Any]:
    gateway = args.gateway.rstrip("/")
    samples = [_custom_sample(spec) for spec in args.sample]
    if args.scenario in {"stt-only", "mixed-whisper-piper", "mixed-whisper-chatterbox"} and not samples:
        raise ValueError("STT scenarios require at least one --sample language=/path/audio input")

    tts_engine = args.tts_engine
    if args.scenario == "mixed-whisper-piper":
        tts_engine = "piper"
    elif args.scenario == "mixed-whisper-chatterbox":
        tts_engine = "chatterbox"

    tasks = []
    semaphore = asyncio.Semaphore(args.concurrency)

    async def limited(coro):
        async with semaphore:
            return await coro

    timeout = httpx.Timeout(args.timeout_s)
    async with httpx.AsyncClient(timeout=timeout) as client:
        for index in range(args.requests):
            if args.scenario == "stt-only":
                tasks.append(
                    limited(
                        _post_stt(client, gateway, args.stt_engine, samples[index % len(samples)], args.force_language)
                    )
                )
            elif args.scenario == "tts-only":
                tasks.append(
                    limited(
                        _post_tts(
                            client,
                            gateway,
                            tts_engine,
                            args.tts_language,
                            args.tts_text[index % len(args.tts_text)],
                            args.tts_voice_id,
                            args.tts_format,
                        )
                    )
                )
            else:
                tasks.append(
                    limited(
                        _post_stt(client, gateway, args.stt_engine, samples[index % len(samples)], args.force_language)
                    )
                )
                tasks.append(
                    limited(
                        _post_tts(
                            client,
                            gateway,
                            tts_engine,
                            args.tts_language,
                            args.tts_text[index % len(args.tts_text)],
                            args.tts_voice_id,
                            args.tts_format,
                        )
                    )
                )

        samplers = [
            ResourceSampler(port=port, gpu_baseline_mb=args.gpu_baseline_mb)
            for port in (args.asr_resource_port, args.tts_resource_port)
            if port is not None
        ]
        for sampler in samplers:
            sampler.sample("start", progress=0, elapsed_s=0)

        started = time.perf_counter()
        done = asyncio.Event()
        sampler_task = asyncio.create_task(_sample_resources(samplers, done, started))
        results = await asyncio.gather(*tasks)
        elapsed_s = time.perf_counter() - started
        done.set()
        await sampler_task

    for sampler in samplers:
        sampler.sample("finish", progress=len(results), elapsed_s=elapsed_s)

    return {
        "scenario": args.scenario,
        "requests": len(results),
        "concurrency": args.concurrency,
        "elapsed_s": round(elapsed_s, 3),
        "summary": _summary(results, elapsed_s),
        "resources": [sampler.summary() for sampler in samplers],
        "results": results,
    }


def _summary(results: list[dict[str, Any]], elapsed_s: float) -> dict[str, Any]:
    successful = [item for item in results if item["ok"]]
    latencies = [item["latency_ms"] for item in successful]
    by_kind = {}
    for kind in ("stt", "tts"):
        kind_results = [item for item in results if item["kind"] == kind]
        kind_ok = [item for item in kind_results if item["ok"]]
        kind_latencies = [item["latency_ms"] for item in kind_ok]
        by_kind[kind] = {
            "total": len(kind_results),
            "ok": len(kind_ok),
            "failed": len(kind_results) - len(kind_ok),
            "latency_ms_mean": round(statistics.mean(kind_latencies)) if kind_latencies else None,
            "latency_ms_p50": percentile(kind_latencies, 0.50),
            "latency_ms_p95": percentile(kind_latencies, 0.95),
        }

    return {
        "total": len(results),
        "ok": len(successful),
        "failed": len(results) - len(successful),
        "requests_per_s": round(len(successful) / elapsed_s, 4) if elapsed_s else None,
        "latency_ms_mean": round(statistics.mean(latencies)) if latencies else None,
        "latency_ms_p50": percentile(latencies, 0.50),
        "latency_ms_p95": percentile(latencies, 0.95),
        "by_kind": by_kind,
        "error_codes": _error_codes(results),
    }


def _error_codes(results: list[dict[str, Any]]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for item in results:
        if item["ok"]:
            continue
        error = item["payload"].get("error", {})
        code = error.get("code", f"http_{item['status_code']}")
        counts[code] = counts.get(code, 0) + 1
    return counts


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Run local speech service capacity checks through the gateway.")
    parser.add_argument(
        "--scenario",
        choices=["stt-only", "tts-only", "mixed-whisper-piper", "mixed-whisper-chatterbox"],
        required=True,
    )
    parser.add_argument("--gateway", default="http://127.0.0.1:8088", help="Gateway base URL without /speech/v1.")
    parser.add_argument("--requests", type=int, default=4, help="Requests per kind for mixed scenarios.")
    parser.add_argument("--concurrency", type=int, default=1, help="Maximum concurrent public API requests.")
    parser.add_argument("--timeout-s", type=float, default=240.0, help="Per-request timeout.")
    parser.add_argument("--sample", action="append", default=[], help="STT sample in language=/path/audio form.")
    parser.add_argument("--stt-engine", default="whisper", help="STT engine for STT and mixed scenarios.")
    parser.add_argument("--force-language", action="store_true", help="Send explicit language hints to STT.")
    parser.add_argument("--tts-engine", default="chatterbox", help="TTS engine for tts-only scenario.")
    parser.add_argument("--tts-language", default="en-US", help="TTS language tag.")
    parser.add_argument(
        "--tts-text",
        action="append",
        default=None,
        help="TTS text. Repeat to vary requests.",
    )
    parser.add_argument("--tts-voice-id", help="Optional voice id from the local voice manifest.")
    parser.add_argument("--tts-format", choices=["ogg_opus", "wav"], default="ogg_opus")
    parser.add_argument("--asr-resource-port", type=int, help="ASR sidecar port for RAM/VRAM sampling.")
    parser.add_argument("--tts-resource-port", type=int, help="TTS sidecar port for RAM/VRAM sampling.")
    parser.add_argument("--gpu-baseline-mb", type=int, help="nvidia-smi memory.used value before starting workers.")
    parser.add_argument("--output", type=Path, help="Optional JSON report path, normally under reports/local/.")
    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    if not args.tts_text:
        args.tts_text = ["Hello from the Goteverse speech service."]

    report = asyncio.run(_run(args))
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(report, indent=2, ensure_ascii=True), encoding="utf-8")
    print(json.dumps(report["summary"], indent=2, ensure_ascii=True))
    return 0 if report["summary"]["failed"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
