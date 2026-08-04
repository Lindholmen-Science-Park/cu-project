"""Wall-clock startup timing for stage load phases (console diagnostics)."""

from __future__ import annotations

import time
from typing import List, Tuple


class StartupTiming:
    """Monotonic marks from first stage open through scene.loaded."""

    def __init__(self) -> None:
        self._origin: float | None = None
        self._last: float | None = None
        self._marks: List[Tuple[str, str, float, float]] = []

    def reset(self) -> None:
        self._origin = None
        self._last = None
        self._marks.clear()

    def begin(self, label: str = "stage_open") -> None:
        now = time.perf_counter()
        self._origin = now
        self._last = now
        self._marks.clear()
        self._emit(label, "")

    def mark(self, label: str, phase: str = "") -> None:
        if self._origin is None:
            self.begin("stage_open_implicit")
            return
        self._emit(label, phase)

    def summary(self) -> str:
        if not self._marks:
            return "[stage_core] startup_timing: (no marks)"
        lines = ["[stage_core] startup_timing summary:"]
        for label, phase, step_s, total_s in self._marks:
            phase_suffix = f" [{phase}]" if phase else ""
            lines.append(f"  {label}{phase_suffix}: +{step_s:.2f}s (total {total_s:.2f}s)")
        return "\n".join(lines)

    def _emit(self, label: str, phase: str) -> None:
        now = time.perf_counter()
        if self._origin is None:
            self._origin = now
        if self._last is None:
            self._last = self._origin
        step_s = now - self._last
        total_s = now - self._origin
        self._last = now
        self._marks.append((label, phase, step_s, total_s))
        phase_suffix = f" [{phase}]" if phase else ""
        print(f"[stage_core] startup_timing: {label}{phase_suffix} +{step_s:.2f}s (total {total_s:.2f}s)")


startup_timing = StartupTiming()
