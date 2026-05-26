from __future__ import annotations

import subprocess
from dataclasses import dataclass

import numpy as np

SAMPLE_RATE = 16000


@dataclass(frozen=True)
class DecodedAudio:
    samples: np.ndarray
    sample_rate: int

    @property
    def duration_ms(self) -> int:
        return int(round((len(self.samples) / self.sample_rate) * 1000))


def decode_to_mono_16k(audio_bytes: bytes, timeout_s: float = 20.0) -> DecodedAudio:
    command = [
        "ffmpeg",
        "-hide_banner",
        "-loglevel",
        "error",
        "-i",
        "pipe:0",
        "-ac",
        "1",
        "-ar",
        str(SAMPLE_RATE),
        "-f",
        "f32le",
        "pipe:1",
    ]
    try:
        process = subprocess.run(
            command,
            input=audio_bytes,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=False,
            timeout=timeout_s,
        )
    except (FileNotFoundError, subprocess.TimeoutExpired) as exc:
        raise ValueError("Audio decoder failed.") from exc

    if process.returncode != 0 or not process.stdout:
        raise ValueError("Audio decoder failed.")

    samples = np.frombuffer(process.stdout, dtype=np.float32).copy()
    if samples.size == 0:
        raise ValueError("Decoded audio is empty.")

    samples = np.nan_to_num(samples, nan=0.0, posinf=0.0, neginf=0.0)
    samples = np.clip(samples, -1.0, 1.0).astype(np.float32, copy=False)
    return DecodedAudio(samples=samples, sample_rate=SAMPLE_RATE)
