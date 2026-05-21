"""TTS worker interfaces for the speech service."""

from .worker import StubTTSWorker, SynthesisInput, SynthesisResult, TTSWorker

__all__ = [
    "StubTTSWorker",
    "SynthesisInput",
    "SynthesisResult",
    "TTSWorker",
]
