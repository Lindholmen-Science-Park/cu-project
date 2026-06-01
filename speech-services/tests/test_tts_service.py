from __future__ import annotations

from fastapi.testclient import TestClient

from shared.config import Settings
from shared.models import ComponentStatus
from tts.app import create_tts_app
from tts.worker import SynthesisResult


def _settings(tts_engine: str = "chatterbox") -> Settings:
    return Settings(tts_engine=tts_engine, tts_load_model_on_startup=False)


class FakeTTSWorker:
    def __init__(self):
        self.items = []

    def status(self, queue_depth: int = 0, active_requests: int = 0) -> ComponentStatus:
        return ComponentStatus(
            name="tts",
            status="ready",
            accepting_requests=True,
            models_loaded=True,
            queue_depth=queue_depth,
            details={"active_requests": active_requests},
        )

    async def load(self) -> None:
        return None

    async def synthesize(self, item):
        self.items.append(item)
        return SynthesisResult(
            audio_url="/speech/v1/tts/cache/test.ogg",
            language=item.language,
            voice_id=item.voice_id or f"{item.language}-guide-{item.engine}",
            engine=item.engine,
            cached=False,
            duration_ms=1100,
            format=item.format,
        )


def test_internal_tts_status_reports_worker_state() -> None:
    client = TestClient(create_tts_app(_settings(), worker=FakeTTSWorker()))

    response = client.get("/internal/tts/status")

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ready"
    assert payload["accepting_requests"] is True
    assert payload["models_loaded"] is True


def test_internal_tts_synthesis_normalizes_language_and_records_metrics() -> None:
    worker = FakeTTSWorker()
    client = TestClient(create_tts_app(_settings(tts_engine="piper"), worker=worker))

    response = client.post(
        "/internal/tts/synthesize",
        json={"text": "Hello world", "language": "en", "engine": "piper", "request_id": "req_client"},
    )

    assert response.status_code == 200
    assert response.json()["language"] == "en-US"
    assert response.json()["engine"] == "piper"
    assert worker.items[0].language == "en-US"
    assert worker.items[0].request_id == "req_client"

    metrics = client.get("/internal/tts/metrics")
    assert metrics.status_code == 200
    assert 'speech_tts_syntheses_total{engine="piper",language="en-US",status="completed"} 1' in metrics.text


def test_internal_tts_rejects_wrong_engine_for_sidecar() -> None:
    client = TestClient(create_tts_app(_settings(tts_engine="piper"), worker=FakeTTSWorker()))

    response = client.post(
        "/internal/tts/synthesize",
        json={"text": "Hello world", "language": "en-US", "engine": "chatterbox"},
    )

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "unsupported_engine"
