"""ASR worker interfaces for the speech service."""

from .worker import ASRWorker, StubASRWorker, TranscriptionInput, TranscriptionResult

__all__ = [
    "ASRWorker",
    "StubASRWorker",
    "TranscriptionInput",
    "TranscriptionResult",
]
