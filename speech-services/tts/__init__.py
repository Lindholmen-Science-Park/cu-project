"""TTS worker interfaces for the speech service."""

from .remote_client import RemoteTTSWorker
from .worker import StubTTSWorker, SynthesisInput, SynthesisResult, TTSWorker

__all__ = [
    "RemoteTTSWorker",
    "StubTTSWorker",
    "SynthesisInput",
    "SynthesisResult",
    "TTSWorker",
]
