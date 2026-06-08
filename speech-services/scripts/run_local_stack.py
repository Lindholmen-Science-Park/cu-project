from __future__ import annotations

import argparse
import os
import signal
import subprocess
import sys
import threading
import time
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import TextIO

import httpx


@dataclass(frozen=True)
class ServiceSpec:
    name: str
    command: tuple[str, ...]


@dataclass
class RunningService:
    spec: ServiceSpec
    process: subprocess.Popen[str]
    output_thread: threading.Thread


def project_dir() -> Path:
    return Path(__file__).resolve().parents[1]


def default_services() -> tuple[ServiceSpec, ...]:
    return (
        ServiceSpec("asr-whisper", ("bash", "scripts/run_asr_whisper.sh")),
        ServiceSpec("tts-chatterbox", ("bash", "scripts/run_tts_chatterbox.sh")),
        ServiceSpec("gateway", ("bash", "scripts/run_gateway.sh")),
    )


def readiness_url(gateway_url: str, ready_path: str) -> str:
    return f"{gateway_url.rstrip('/')}/{ready_path.lstrip('/')}"


def _prefix_output(name: str, stream: TextIO) -> None:
    try:
        for line in iter(stream.readline, ""):
            print(f"[{name}] {line}", end="", flush=True)
    finally:
        stream.close()


def start_service(spec: ServiceSpec, cwd: Path, env: dict[str, str]) -> RunningService:
    process = subprocess.Popen(
        spec.command,
        cwd=cwd,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        bufsize=1,
    )
    if process.stdout is None:
        raise RuntimeError(f"{spec.name} did not expose stdout")
    output_thread = threading.Thread(
        target=_prefix_output,
        args=(spec.name, process.stdout),
        daemon=True,
    )
    output_thread.start()
    return RunningService(spec=spec, process=process, output_thread=output_thread)


def start_services(specs: Sequence[ServiceSpec], cwd: Path, env: dict[str, str]) -> list[RunningService]:
    services: list[RunningService] = []
    try:
        for spec in specs:
            print(f"[stack] starting {spec.name}: {' '.join(spec.command)}", flush=True)
            services.append(start_service(spec, cwd, env))
        return services
    except Exception:
        terminate_services(services)
        raise


def terminate_services(services: Sequence[RunningService], grace_s: float = 10.0) -> None:
    for service in reversed(services):
        if service.process.poll() is None:
            service.process.terminate()

    deadline = time.monotonic() + grace_s
    for service in reversed(services):
        remaining_s = max(0.0, deadline - time.monotonic())
        try:
            service.process.wait(timeout=remaining_s)
        except subprocess.TimeoutExpired:
            service.process.kill()
            service.process.wait(timeout=5.0)

    for service in services:
        service.output_thread.join(timeout=1.0)


def _exited_services(services: Sequence[RunningService]) -> list[tuple[str, int]]:
    exited: list[tuple[str, int]] = []
    for service in services:
        code = service.process.poll()
        if code is not None:
            exited.append((service.spec.name, code))
    return exited


def wait_for_ready(
    url: str,
    services: Sequence[RunningService],
    timeout_s: float,
    interval_s: float,
    stop_event: threading.Event | None = None,
) -> None:
    deadline = time.monotonic() + timeout_s
    last_detail = "no response yet"

    with httpx.Client(timeout=min(5.0, max(1.0, interval_s))) as client:
        while time.monotonic() < deadline:
            if stop_event is not None and stop_event.is_set():
                return

            exited = _exited_services(services)
            if exited:
                detail = ", ".join(f"{name} exited with {code}" for name, code in exited)
                raise RuntimeError(f"speech stack stopped before readiness: {detail}")

            try:
                response = client.get(url)
                last_detail = f"HTTP {response.status_code}: {response.text[:300]}"
                if response.status_code == 200:
                    payload = response.json()
                    if payload.get("status") == "ready":
                        print(f"[stack] gateway ready at {url}", flush=True)
                        return
            except Exception as exc:
                last_detail = f"{type(exc).__name__}: {exc}"

            time.sleep(interval_s)

    raise RuntimeError(f"gateway was not ready within {timeout_s:.0f}s at {url}; last result: {last_detail}")


def wait_until_stopped(services: Sequence[RunningService], stop_event: threading.Event) -> int:
    while not stop_event.is_set():
        exited = _exited_services(services)
        if exited:
            detail = ", ".join(f"{name} exited with {code}" for name, code in exited)
            print(f"[stack] {detail}; shutting down", flush=True)
            return max(code for _, code in exited)
        time.sleep(0.5)
    return 0


def parse_args(argv: Sequence[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run the default local speech stack.")
    parser.add_argument("--gateway-url", default="http://127.0.0.1:8088", help="Public gateway base URL.")
    parser.add_argument("--ready-path", default="/speech/v1/health/ready", help="Gateway readiness path.")
    parser.add_argument("--ready-timeout-s", type=float, default=240.0, help="Seconds to wait for readiness.")
    parser.add_argument("--ready-interval-s", type=float, default=2.0, help="Seconds between readiness polls.")
    parser.add_argument("--skip-readiness", action="store_true", help="Start processes without polling readiness.")
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv or sys.argv[1:])
    stop_event = threading.Event()
    services: list[RunningService] = []

    def stop_stack(signum: int, _frame) -> None:
        print(f"[stack] received signal {signum}; stopping services", flush=True)
        stop_event.set()

    for signum in (signal.SIGINT, signal.SIGTERM):
        signal.signal(signum, stop_stack)

    try:
        services = start_services(default_services(), project_dir(), os.environ.copy())
        if not args.skip_readiness:
            wait_for_ready(
                readiness_url(args.gateway_url, args.ready_path),
                services,
                args.ready_timeout_s,
                args.ready_interval_s,
                stop_event,
            )
        return wait_until_stopped(services, stop_event)
    except KeyboardInterrupt:
        stop_event.set()
        return 130
    except Exception as exc:
        print(f"[stack] failed: {exc}", file=sys.stderr, flush=True)
        return 1
    finally:
        terminate_services(services)


if __name__ == "__main__":
    raise SystemExit(main())
