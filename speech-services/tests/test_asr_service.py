from __future__ import annotations

from fastapi.testclient import TestClient

from asr.app import create_asr_app
from shared.config import Settings
from shared.models import ComponentStatus, STTTranscriptionResponse


def _settings() -> Settings:
    return Settings(asr_load_model_on_startup=False)


class FakeASRWorker:
    def __init__(self):
        self.items = []

    def status(self, queue_depth: int = 0, active_requests: int = 0) -> ComponentStatus:
        return ComponentStatus(
            name="asr",
            status="ready",
            accepting_requests=True,
            models_loaded=True,
            queue_depth=queue_depth,
            details={"active_requests": active_requests},
        )

    async def load(self) -> None:
        return None

    async def transcribe(self, item):
        self.items.append(item)
        return STTTranscriptionResponse(
            id="stt_test",
            request_id=item.request_id or "req_test",
            status="completed",
            text="hello world",
            language=item.language or "sv",
            duration_ms=1000,
            latency_ms=42,
            model="mobiuslabsgmbh/faster-whisper-large-v3-turbo",
            segments=[],
        )


def test_internal_asr_status_reports_worker_state() -> None:
    client = TestClient(create_asr_app(_settings(), worker=FakeASRWorker()))

    response = client.get("/internal/asr/status")

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ready"
    assert payload["accepting_requests"] is True
    assert payload["models_loaded"] is True


def test_internal_asr_transcription_defaults_to_auto_language_and_records_detected_metrics() -> None:
    worker = FakeASRWorker()
    client = TestClient(create_asr_app(_settings(), worker=worker))

    response = client.post(
        "/internal/asr/transcriptions",
        data={"mode": "final", "request_id": "req_client"},
        files={"audio": ("sample.wav", b"fake-audio", "audio/wav")},
    )

    assert response.status_code == 200
    assert response.json()["text"] == "hello world"
    assert response.json()["language"] == "sv"
    assert worker.items[0].language is None
    assert worker.items[0].request_id == "req_client"

    metrics = client.get("/internal/asr/metrics")
    assert metrics.status_code == 200
    assert (
        'speech_asr_transcriptions_total{model="mobiuslabsgmbh/faster-whisper-large-v3-turbo",'
        'language="sv",status="completed"} 1'
    ) in metrics.text


def test_internal_asr_transcription_allows_explicit_language_override() -> None:
    worker = FakeASRWorker()
    client = TestClient(create_asr_app(_settings(), worker=worker))

    response = client.post(
        "/internal/asr/transcriptions",
        data={"language": "fr", "mode": "final"},
        files={"audio": ("sample.wav", b"fake-audio", "audio/wav")},
    )

    assert response.status_code == 200
    assert response.json()["language"] == "fr"
    assert worker.items[0].language == "fr"
