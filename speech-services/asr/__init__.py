"""ASR worker interfaces for the speech service."""

from .remote_client import RemoteASRWorker
from .worker import ASRWorker, StubASRWorker, TranscriptionInput, TranscriptionResult

__all__ = [
    "ASRWorker",
    "RemoteASRWorker",
    "StubASRWorker",
    "TranscriptionInput",
    "TranscriptionResult",
]
