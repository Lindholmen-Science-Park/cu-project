from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from shared.config import Settings

from .audio_decode import SAMPLE_RATE


@dataclass(frozen=True)
class VADResult:
    samples: np.ndarray
    speech_ms: int
    segments: list[dict[str, int]]


class SileroVAD:
    def __init__(self, settings: Settings):
        self._settings = settings
        self._model = None
        self._get_speech_timestamps = None

    def load(self) -> None:
        if self._model is not None:
            return
        from silero_vad import get_speech_timestamps, load_silero_vad

        self._model = load_silero_vad(onnx=True)
        self._get_speech_timestamps = get_speech_timestamps

    def trim(self, samples: np.ndarray) -> VADResult:
        if not self._settings.asr_vad_enabled:
            duration_ms = int(round((len(samples) / SAMPLE_RATE) * 1000))
            return VADResult(samples=samples, speech_ms=duration_ms, segments=[])

        self.load()
        assert self._model is not None
        assert self._get_speech_timestamps is not None

        import torch

        segments = self._get_speech_timestamps(
            torch.from_numpy(samples.astype(np.float32, copy=False)),
            self._model,
            sampling_rate=SAMPLE_RATE,
            threshold=self._settings.asr_vad_threshold,
            min_speech_duration_ms=self._settings.asr_vad_min_speech_ms,
            min_silence_duration_ms=self._settings.asr_vad_min_silence_ms,
            speech_pad_ms=self._settings.asr_vad_speech_pad_ms,
        )
        if not segments:
            raise ValueError("No speech detected.")

        start = max(0, min(int(segment["start"]) for segment in segments))
        end = min(len(samples), max(int(segment["end"]) for segment in segments))
        if end <= start:
            raise ValueError("No speech detected.")

        speech_ms = int(round(((end - start) / SAMPLE_RATE) * 1000))
        normalized_segments = [
            {"start": int(segment["start"]), "end": int(segment["end"])}
            for segment in segments
        ]
        return VADResult(samples=samples[start:end], speech_ms=speech_ms, segments=normalized_segments)
