from __future__ import annotations

import threading
import time
from collections import Counter


def _label(value: str) -> str:
    return value.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")


class MetricsRegistry:
    def __init__(self) -> None:
        self._started_at = time.time()
        self._active_requests = 0
        self._request_counts: Counter[tuple[str, str, int]] = Counter()
        self._speech_error_counts: Counter[tuple[str, str]] = Counter()
        self._asr_transcription_counts: Counter[tuple[str, str, str]] = Counter()
        self._asr_latency_sum_ms: Counter[tuple[str, str, str]] = Counter()
        self._asr_latency_max_ms: dict[tuple[str, str, str], int] = {}
        self._asr_active_requests = 0
        self._asr_queue_depth = 0
        self._asr_gpu_total_mib: int | None = None
        self._asr_gpu_free_mib: int | None = None
        self._tts_synthesis_counts: Counter[tuple[str, str, str]] = Counter()
        self._tts_latency_sum_ms: Counter[tuple[str, str, str]] = Counter()
        self._tts_latency_max_ms: dict[tuple[str, str, str], int] = {}
        self._tts_active_requests = 0
        self._tts_queue_depth = 0
        self._tts_gpu_total_mib: int | None = None
        self._tts_gpu_free_mib: int | None = None
        self._lock = threading.Lock()

    def start_request(self) -> None:
        with self._lock:
            self._active_requests += 1

    def finish_request(self, method: str, path: str, status_code: int) -> None:
        with self._lock:
            self._active_requests = max(0, self._active_requests - 1)
            self._request_counts[(method, path, status_code)] += 1

    def set_asr_request_state(self, active_requests: int, queue_depth: int) -> None:
        with self._lock:
            self._asr_active_requests = max(0, active_requests)
            self._asr_queue_depth = max(0, queue_depth)

    def set_asr_gpu_memory(self, total_mib: int | None, free_mib: int | None) -> None:
        with self._lock:
            self._asr_gpu_total_mib = total_mib
            self._asr_gpu_free_mib = free_mib

    def set_tts_request_state(self, active_requests: int, queue_depth: int) -> None:
        with self._lock:
            self._tts_active_requests = max(0, active_requests)
            self._tts_queue_depth = max(0, queue_depth)

    def set_tts_gpu_memory(self, total_mib: int | None, free_mib: int | None) -> None:
        with self._lock:
            self._tts_gpu_total_mib = total_mib
            self._tts_gpu_free_mib = free_mib

    def record_speech_error(self, route: str, code: str) -> None:
        with self._lock:
            self._speech_error_counts[(route, code)] += 1

    def record_asr_transcription(self, model: str, language: str, status: str, latency_ms: int) -> None:
        key = (model, language, status)
        with self._lock:
            self._asr_transcription_counts[key] += 1
            self._asr_latency_sum_ms[key] += latency_ms
            self._asr_latency_max_ms[key] = max(self._asr_latency_max_ms.get(key, 0), latency_ms)

    def record_tts_synthesis(self, engine: str, language: str, status: str, latency_ms: int) -> None:
        key = (engine, language, status)
        with self._lock:
            self._tts_synthesis_counts[key] += 1
            self._tts_latency_sum_ms[key] += latency_ms
            self._tts_latency_max_ms[key] = max(self._tts_latency_max_ms.get(key, 0), latency_ms)

    def render_prometheus(self, include_asr: bool = True) -> str:
        with self._lock:
            active_requests = self._active_requests
            request_counts = dict(self._request_counts)
            speech_error_counts = dict(self._speech_error_counts)
            asr_transcription_counts = dict(self._asr_transcription_counts)
            asr_latency_sum_ms = dict(self._asr_latency_sum_ms)
            asr_latency_max_ms = dict(self._asr_latency_max_ms)
            asr_active_requests = self._asr_active_requests
            asr_queue_depth = self._asr_queue_depth
            asr_gpu_total_mib = self._asr_gpu_total_mib
            asr_gpu_free_mib = self._asr_gpu_free_mib
            uptime = time.time() - self._started_at

        lines = [
            "# HELP speech_gateway_uptime_seconds Gateway process uptime in seconds.",
            "# TYPE speech_gateway_uptime_seconds gauge",
            f"speech_gateway_uptime_seconds {uptime:.3f}",
            "# HELP speech_gateway_active_requests Active HTTP requests.",
            "# TYPE speech_gateway_active_requests gauge",
            f"speech_gateway_active_requests {active_requests}",
            "# HELP speech_gateway_requests_total HTTP requests handled by the gateway.",
            "# TYPE speech_gateway_requests_total counter",
        ]

        for (method, path, status_code), count in sorted(request_counts.items()):
            lines.append(
                "speech_gateway_requests_total"
                f'{{method="{_label(method)}",path="{_label(path)}",status="{status_code}"}} '
                f"{count}"
            )

        lines.extend(
            [
                "# HELP speech_errors_total Speech API errors by route and code.",
                "# TYPE speech_errors_total counter",
            ]
        )
        for (route, code), count in sorted(speech_error_counts.items()):
            lines.append(f'speech_errors_total{{route="{_label(route)}",code="{_label(code)}"}} {count}')

        if not include_asr:
            return "\n".join(lines) + "\n"

        lines.extend(
            [
                "# HELP speech_asr_active_requests Active ASR transcription requests.",
                "# TYPE speech_asr_active_requests gauge",
                f"speech_asr_active_requests {asr_active_requests}",
                "# HELP speech_asr_queue_depth Queued ASR transcription requests.",
                "# TYPE speech_asr_queue_depth gauge",
                f"speech_asr_queue_depth {asr_queue_depth}",
                "# HELP speech_asr_transcriptions_total ASR transcriptions by model, language, and status.",
                "# TYPE speech_asr_transcriptions_total counter",
            ]
        )
        for (model, language, status), count in sorted(asr_transcription_counts.items()):
            key = (model, language, status)
            labels = f'model="{_label(model)}",language="{_label(language)}",status="{_label(status)}"'
            lines.append(f"speech_asr_transcriptions_total{{{labels}}} {count}")
            lines.append(f"speech_asr_latency_ms_sum{{{labels}}} {asr_latency_sum_ms[key]}")
            lines.append(f"speech_asr_latency_ms_max{{{labels}}} {asr_latency_max_ms[key]}")

        if asr_gpu_total_mib is not None:
            lines.extend(
                [
                    "# HELP speech_asr_gpu_memory_total_mib Total GPU memory visible to ASR.",
                    "# TYPE speech_asr_gpu_memory_total_mib gauge",
                    f"speech_asr_gpu_memory_total_mib {asr_gpu_total_mib}",
                ]
            )
        if asr_gpu_free_mib is not None:
            lines.extend(
                [
                    "# HELP speech_asr_gpu_memory_free_mib Free GPU memory visible to ASR.",
                    "# TYPE speech_asr_gpu_memory_free_mib gauge",
                    f"speech_asr_gpu_memory_free_mib {asr_gpu_free_mib}",
                ]
            )

        return "\n".join(lines) + "\n"

    def render_tts_prometheus(self) -> str:
        with self._lock:
            speech_error_counts = dict(self._speech_error_counts)
            tts_synthesis_counts = dict(self._tts_synthesis_counts)
            tts_latency_sum_ms = dict(self._tts_latency_sum_ms)
            tts_latency_max_ms = dict(self._tts_latency_max_ms)
            tts_active_requests = self._tts_active_requests
            tts_queue_depth = self._tts_queue_depth
            tts_gpu_total_mib = self._tts_gpu_total_mib
            tts_gpu_free_mib = self._tts_gpu_free_mib

        lines = [
            "# HELP speech_tts_service_available TTS service availability.",
            "# TYPE speech_tts_service_available gauge",
            "speech_tts_service_available 1",
            "# HELP speech_tts_active_requests Active TTS synthesis requests.",
            "# TYPE speech_tts_active_requests gauge",
            f"speech_tts_active_requests {tts_active_requests}",
            "# HELP speech_tts_queue_depth Queued TTS synthesis requests.",
            "# TYPE speech_tts_queue_depth gauge",
            f"speech_tts_queue_depth {tts_queue_depth}",
            "# HELP speech_errors_total Speech API errors by route and code.",
            "# TYPE speech_errors_total counter",
        ]
        for (route, code), count in sorted(speech_error_counts.items()):
            lines.append(f'speech_errors_total{{route="{_label(route)}",code="{_label(code)}"}} {count}')

        lines.extend(
            [
                "# HELP speech_tts_syntheses_total TTS syntheses by engine, language, and status.",
                "# TYPE speech_tts_syntheses_total counter",
            ]
        )
        for (engine, language, status), count in sorted(tts_synthesis_counts.items()):
            key = (engine, language, status)
            labels = f'engine="{_label(engine)}",language="{_label(language)}",status="{_label(status)}"'
            lines.append(f"speech_tts_syntheses_total{{{labels}}} {count}")
            lines.append(f"speech_tts_latency_ms_sum{{{labels}}} {tts_latency_sum_ms[key]}")
            lines.append(f"speech_tts_latency_ms_max{{{labels}}} {tts_latency_max_ms[key]}")

        if tts_gpu_total_mib is not None:
            lines.extend(
                [
                    "# HELP speech_tts_gpu_memory_total_mib Total GPU memory visible to TTS.",
                    "# TYPE speech_tts_gpu_memory_total_mib gauge",
                    f"speech_tts_gpu_memory_total_mib {tts_gpu_total_mib}",
                ]
            )
        if tts_gpu_free_mib is not None:
            lines.extend(
                [
                    "# HELP speech_tts_gpu_memory_free_mib Free GPU memory visible to TTS.",
                    "# TYPE speech_tts_gpu_memory_free_mib gauge",
                    f"speech_tts_gpu_memory_free_mib {tts_gpu_free_mib}",
                ]
            )

        return "\n".join(lines) + "\n"

    def render_asr_prometheus(self) -> str:
        with self._lock:
            speech_error_counts = dict(self._speech_error_counts)
            asr_transcription_counts = dict(self._asr_transcription_counts)
            asr_latency_sum_ms = dict(self._asr_latency_sum_ms)
            asr_latency_max_ms = dict(self._asr_latency_max_ms)
            asr_active_requests = self._asr_active_requests
            asr_queue_depth = self._asr_queue_depth
            asr_gpu_total_mib = self._asr_gpu_total_mib
            asr_gpu_free_mib = self._asr_gpu_free_mib

        lines = [
            "# HELP speech_asr_service_available ASR service availability.",
            "# TYPE speech_asr_service_available gauge",
            "speech_asr_service_available 1",
            "# HELP speech_asr_active_requests Active ASR transcription requests.",
            "# TYPE speech_asr_active_requests gauge",
            f"speech_asr_active_requests {asr_active_requests}",
            "# HELP speech_asr_queue_depth Queued ASR transcription requests.",
            "# TYPE speech_asr_queue_depth gauge",
            f"speech_asr_queue_depth {asr_queue_depth}",
            "# HELP speech_errors_total Speech API errors by route and code.",
            "# TYPE speech_errors_total counter",
        ]
        for (route, code), count in sorted(speech_error_counts.items()):
            lines.append(f'speech_errors_total{{route="{_label(route)}",code="{_label(code)}"}} {count}')

        lines.extend(
            [
                "# HELP speech_asr_transcriptions_total ASR transcriptions by model, language, and status.",
                "# TYPE speech_asr_transcriptions_total counter",
            ]
        )
        for (model, language, status), count in sorted(asr_transcription_counts.items()):
            key = (model, language, status)
            labels = f'model="{_label(model)}",language="{_label(language)}",status="{_label(status)}"'
            lines.append(f"speech_asr_transcriptions_total{{{labels}}} {count}")
            lines.append(f"speech_asr_latency_ms_sum{{{labels}}} {asr_latency_sum_ms[key]}")
            lines.append(f"speech_asr_latency_ms_max{{{labels}}} {asr_latency_max_ms[key]}")

        if asr_gpu_total_mib is not None:
            lines.extend(
                [
                    "# HELP speech_asr_gpu_memory_total_mib Total GPU memory visible to ASR.",
                    "# TYPE speech_asr_gpu_memory_total_mib gauge",
                    f"speech_asr_gpu_memory_total_mib {asr_gpu_total_mib}",
                ]
            )
        if asr_gpu_free_mib is not None:
            lines.extend(
                [
                    "# HELP speech_asr_gpu_memory_free_mib Free GPU memory visible to ASR.",
                    "# TYPE speech_asr_gpu_memory_free_mib gauge",
                    f"speech_asr_gpu_memory_free_mib {asr_gpu_free_mib}",
                ]
            )

        return "\n".join(lines) + "\n"
