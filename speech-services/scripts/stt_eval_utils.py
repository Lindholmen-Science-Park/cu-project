from __future__ import annotations

import json
import re
import statistics
import subprocess
import time
import unicodedata
from pathlib import Path
from typing import Any

import httpx


def normalize_text(text: str) -> str:
    chars = []
    for char in text.casefold():
        category = unicodedata.category(char)
        if category[0] in {"L", "N"}:
            chars.append(char)
        elif char.isspace():
            chars.append(" ")
    return " ".join("".join(chars).split())


def edit_distance(reference: list[str], hypothesis: list[str]) -> int:
    previous = list(range(len(hypothesis) + 1))
    for index, ref_item in enumerate(reference, start=1):
        current = [index]
        for hyp_index, hyp_item in enumerate(hypothesis, start=1):
            substitution_cost = 0 if ref_item == hyp_item else 1
            current.append(
                min(
                    previous[hyp_index] + 1,
                    current[hyp_index - 1] + 1,
                    previous[hyp_index - 1] + substitution_cost,
                )
            )
        previous = current
    return previous[-1]


def word_error_stats(reference: str, hypothesis: str) -> tuple[int, int]:
    reference_words = normalize_text(reference).split()
    hypothesis_words = normalize_text(hypothesis).split()
    return edit_distance(reference_words, hypothesis_words), len(reference_words)


def char_error_stats(reference: str, hypothesis: str) -> tuple[int, int]:
    reference_chars = list(normalize_text(reference).replace(" ", ""))
    hypothesis_chars = list(normalize_text(hypothesis).replace(" ", ""))
    return edit_distance(reference_chars, hypothesis_chars), len(reference_chars)


def percentile(values: list[int], percentile_value: float) -> int | None:
    if not values:
        return None
    ordered = sorted(values)
    index = round((len(ordered) - 1) * percentile_value)
    return ordered[index]


def post_transcription(
    endpoint: str,
    engine: str,
    audio_bytes: bytes,
    language_mode: str,
    timeout_s: float,
    filename: str = "sample.wav",
    content_type: str = "audio/wav",
) -> dict[str, Any]:
    data = {"mode": "final", "engine": engine}
    if language_mode == "forced":
        data["language"] = "sv"
    files = {"audio": (filename, audio_bytes, content_type)}
    response = httpx.post(endpoint, data=data, files=files, timeout=timeout_s)
    try:
        payload = response.json()
    except Exception:
        payload = {"text": response.text}
    return {
        "ok": response.status_code == 200,
        "status_code": response.status_code,
        "payload": payload,
    }


def summarize_results(
    results: list[dict[str, Any]],
    elapsed_s: float,
    resource_summary: dict[str, Any] | None = None,
) -> dict[str, Any]:
    successful = [item for item in results if item["ok"]]
    word_errors = sum(item["word_errors"] for item in successful)
    reference_words = sum(item["reference_words"] for item in successful)
    char_errors = sum(item["char_errors"] for item in successful)
    reference_chars = sum(item["reference_chars"] for item in successful)
    latencies = [item["latency_ms"] for item in successful if item["latency_ms"] is not None]
    audio_duration_ms = [item["duration_ms"] for item in successful if item.get("duration_ms") is not None]
    total_audio_s = sum(audio_duration_ms) / 1000

    summary = {
        "total": len(results),
        "ok": len(successful),
        "failed": len(results) - len(successful),
        "wer": word_errors / reference_words if reference_words else None,
        "cer": char_errors / reference_chars if reference_chars else None,
        "word_errors": word_errors,
        "reference_words": reference_words,
        "char_errors": char_errors,
        "reference_chars": reference_chars,
        "latency_ms_mean": round(statistics.mean(latencies)) if latencies else None,
        "latency_ms_p50": percentile(latencies, 0.50),
        "latency_ms_p95": percentile(latencies, 0.95),
        "audio_duration_s": round(total_audio_s, 3),
        "items_per_s": round(len(successful) / elapsed_s, 4) if elapsed_s else None,
        "audio_realtime_factor": round(total_audio_s / elapsed_s, 4) if elapsed_s else None,
        "elapsed_s": round(elapsed_s, 3),
    }
    if resource_summary is not None:
        summary["resources"] = resource_summary
    return summary


def result_for_item(
    index: int,
    item_id: str | int | None,
    reference: str,
    response: dict[str, Any],
) -> dict[str, Any]:
    payload = response["payload"]
    transcription = payload if response["ok"] else {}
    hypothesis = transcription.get("text", "")
    word_errors, reference_words = word_error_stats(reference, hypothesis)
    char_errors, reference_chars = char_error_stats(reference, hypothesis)
    return {
        "index": index,
        "id": item_id,
        "ok": response["ok"],
        "status_code": response["status_code"],
        "reference": reference,
        "hypothesis": hypothesis,
        "detected_language": transcription.get("language"),
        "model": transcription.get("model"),
        "duration_ms": transcription.get("duration_ms"),
        "latency_ms": transcription.get("latency_ms"),
        "word_errors": word_errors if response["ok"] else 0,
        "reference_words": reference_words if response["ok"] else 0,
        "char_errors": char_errors if response["ok"] else 0,
        "reference_chars": reference_chars if response["ok"] else 0,
        "error": payload.get("error") if not response["ok"] else None,
    }


class ResourceSampler:
    def __init__(self, pid: int | None = None, port: int | None = None, gpu_baseline_mb: int | None = None):
        self.pid = pid
        self.port = port
        self.gpu_baseline_mb = gpu_baseline_mb
        self.samples: list[dict[str, Any]] = []

    def sample(self, label: str, progress: int | None = None, elapsed_s: float | None = None) -> dict[str, Any] | None:
        pid = self._pid()
        if pid is None:
            return None

        sample = {
            "label": label,
            "progress": progress,
            "elapsed_s": round(elapsed_s, 3) if elapsed_s is not None else None,
            "timestamp_s": round(time.time(), 3),
            "pid": pid,
            "rss_mb": self._proc_status_mb(pid, "VmRSS"),
            "hwm_mb": self._proc_status_mb(pid, "VmHWM"),
        }
        process_vram_mb = self._nvidia_process_vram_mb(pid)
        gpu_used_mb = self._nvidia_total_used_mb()
        sample["vram_process_mb"] = process_vram_mb
        sample["vram_total_used_mb"] = gpu_used_mb
        sample["vram_delta_from_baseline_mb"] = (
            gpu_used_mb - self.gpu_baseline_mb if gpu_used_mb is not None and self.gpu_baseline_mb is not None else None
        )
        self.samples.append(sample)
        return sample

    def summary(self) -> dict[str, Any]:
        rss_values = [sample["rss_mb"] for sample in self.samples if sample["rss_mb"] is not None]
        hwm_values = [sample["hwm_mb"] for sample in self.samples if sample["hwm_mb"] is not None]
        process_vram_values = [
            sample["vram_process_mb"] for sample in self.samples if sample["vram_process_mb"] is not None
        ]
        total_vram_values = [
            sample["vram_total_used_mb"] for sample in self.samples if sample["vram_total_used_mb"] is not None
        ]
        delta_vram_values = [
            sample["vram_delta_from_baseline_mb"]
            for sample in self.samples
            if sample["vram_delta_from_baseline_mb"] is not None
        ]
        first = self.samples[0] if self.samples else {}
        last = self.samples[-1] if self.samples else {}
        return {
            "pid": self.pid,
            "port": self.port,
            "gpu_baseline_mb": self.gpu_baseline_mb,
            "sample_count": len(self.samples),
            "rss_mb_start": first.get("rss_mb"),
            "rss_mb_peak": max(rss_values) if rss_values else None,
            "rss_mb_final": last.get("rss_mb"),
            "hwm_mb_peak": max(hwm_values) if hwm_values else None,
            "vram_process_mb_start": first.get("vram_process_mb"),
            "vram_process_mb_peak": max(process_vram_values) if process_vram_values else None,
            "vram_process_mb_final": last.get("vram_process_mb"),
            "vram_total_used_mb_start": first.get("vram_total_used_mb"),
            "vram_total_used_mb_peak": max(total_vram_values) if total_vram_values else None,
            "vram_total_used_mb_final": last.get("vram_total_used_mb"),
            "vram_delta_from_baseline_mb_start": first.get("vram_delta_from_baseline_mb"),
            "vram_delta_from_baseline_mb_peak": max(delta_vram_values) if delta_vram_values else None,
            "vram_delta_from_baseline_mb_final": last.get("vram_delta_from_baseline_mb"),
        }

    def _pid(self) -> int | None:
        if self.pid is not None:
            return self.pid
        if self.port is None:
            return None
        self.pid = _listening_pid(self.port)
        return self.pid

    @staticmethod
    def _proc_status_mb(pid: int, key: str) -> int | None:
        status_path = Path(f"/proc/{pid}/status")
        try:
            for line in status_path.read_text(encoding="utf-8").splitlines():
                if line.startswith(f"{key}:"):
                    match = re.search(r"(\d+)", line)
                    if match:
                        return round(int(match.group(1)) / 1024)
        except OSError:
            return None
        return None

    @staticmethod
    def _nvidia_process_vram_mb(pid: int) -> int | None:
        try:
            result = subprocess.run(
                [
                    "nvidia-smi",
                    "--query-compute-apps=pid,used_memory",
                    "--format=csv,noheader,nounits",
                ],
                check=False,
                capture_output=True,
                text=True,
                timeout=2,
            )
        except (OSError, subprocess.TimeoutExpired):
            return None
        if result.returncode != 0:
            return None

        total = 0
        for line in result.stdout.splitlines():
            parts = [part.strip() for part in line.split(",")]
            if len(parts) != 2 or not parts[0].isdigit() or not parts[1].isdigit():
                continue
            if int(parts[0]) == pid:
                total += int(parts[1])
        return total or None

    @staticmethod
    def _nvidia_total_used_mb() -> int | None:
        try:
            result = subprocess.run(
                [
                    "nvidia-smi",
                    "--query-gpu=memory.used",
                    "--format=csv,noheader,nounits",
                ],
                check=False,
                capture_output=True,
                text=True,
                timeout=2,
            )
        except (OSError, subprocess.TimeoutExpired):
            return None
        if result.returncode != 0:
            return None
        values = [int(line.strip()) for line in result.stdout.splitlines() if line.strip().isdigit()]
        return sum(values) if values else None


def _listening_pid(port: int) -> int | None:
    try:
        result = subprocess.run(["ss", "-ltnp"], check=False, capture_output=True, text=True, timeout=2)
    except (OSError, subprocess.TimeoutExpired):
        return None
    if result.returncode != 0:
        return None
    for line in result.stdout.splitlines():
        if f":{port} " not in line:
            continue
        match = re.search(r"pid=(\d+)", line)
        if match:
            return int(match.group(1))
    return None


def print_progress(progress: int, summary: dict[str, Any]) -> None:
    print(json.dumps({"progress": progress, "summary": summary}, ensure_ascii=True), flush=True)
