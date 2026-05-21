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
        self._lock = threading.Lock()

    def start_request(self) -> None:
        with self._lock:
            self._active_requests += 1

    def finish_request(self, method: str, path: str, status_code: int) -> None:
        with self._lock:
            self._active_requests = max(0, self._active_requests - 1)
            self._request_counts[(method, path, status_code)] += 1

    def render_prometheus(self) -> str:
        with self._lock:
            active_requests = self._active_requests
            request_counts = dict(self._request_counts)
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

        return "\n".join(lines) + "\n"
