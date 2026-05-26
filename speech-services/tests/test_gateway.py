from __future__ import annotations

from fastapi.testclient import TestClient

from gateway.app import create_app
from shared.config import Settings
from shared.errors import SpeechServiceError
from shared.models import ComponentStatus, STTTranscriptionResponse


def _stub_settings() -> Settings:
    return Settings(asr_worker_mode="stub")


class FakeASRWorker:
    def __init__(
        self,
        result: STTTranscriptionResponse | None = None,
        error: SpeechServiceError | None = None,
    ):
        self.result = result
        self.error = error
        self.items = []

    def status(self) -> ComponentStatus:
        return ComponentStatus(
            name="asr",
            status="ready",
            accepting_requests=True,
            models_loaded=True,
            queue_depth=0,
        )

    async def transcribe(self, item):
        self.items.append(item)
        if self.error:
            raise self.error
        return self.result or STTTranscriptionResponse(
            id="stt_test",
            request_id=item.request_id or "req_test",
            status="completed",
            text="hello world",
            language=item.language or "en",
            duration_ms=1000,
            latency_ms=42,
            model="Qwen/Qwen3-ASR-0.6B",
            segments=[],
        )


def test_live_health_returns_service_status() -> None:
    client = TestClient(create_app(_stub_settings()))

    response = client.get("/speech/v1/health/live")

    assert response.status_code == 200
    assert response.json() == {
        "status": "live",
        "service": "goteverse-speech-services",
        "version": "0.1.0",
    }
    assert response.headers["X-Request-ID"].startswith("req_")


def test_ready_health_reports_stub_workers() -> None:
    client = TestClient(create_app(_stub_settings()))

    response = client.get("/speech/v1/health/ready")

    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ready"
    components = {component["name"]: component for component in data["components"]}
    assert components["asr"]["status"] == "stub"
    assert components["asr"]["models_loaded"] is False
    assert components["asr"]["accepting_requests"] is False
    assert components["tts"]["status"] == "stub"
    assert components["tts"]["models_loaded"] is False
    assert components["tts"]["accepting_requests"] is False


def test_capabilities_include_initial_language_and_model_contract() -> None:
    client = TestClient(create_app(_stub_settings()))

    response = client.get("/speech/v1/capabilities")

    assert response.status_code == 200
    data = response.json()
    assert data["stt"]["languages"] == ["en", "sv", "fr", "es"]
    assert data["stt"]["auto_detect"] is True
    assert data["stt"]["streaming"] is False
    assert data["stt"]["max_duration_s"] == 60
    assert data["stt"]["max_upload_mb"] == 12
    assert data["stt"]["models"]["sv"] == "Qwen/Qwen3-ASR-1.7B"
    assert data["stt"]["model_revisions"]["sv"] == "7278e1e70fe206f11671096ffdd38061171dd6e5"
    assert data["stt"]["fallback_models"]["sv"] == "KBLab/kb-whisper-medium"
    assert data["stt"]["fallback_model_revisions"]["sv"] == "0abe10b9d7f75d0902656e5c06c5c4d549604dc5"
    assert data["stt"]["max_active_requests"] == 1
    assert data["stt"]["max_queue_size"] == 2
    assert data["tts"]["languages"] == ["en-US", "sv-SE", "fr-FR", "es-ES"]
    assert data["tts"]["default_engine"] == "chatterbox"
    assert data["tts"]["fallback_engine"] == "piper"
    assert data["tts"]["primary_revision"] == "0.1.7"
    assert data["tts"]["primary_package_sha256"] == "83782500e3ad4e7c919132e9d7eb8755f29f57c5bde5ec48c655ca23a4eb113c"
    assert data["tts"]["fallback_revision"] == "unselected"
    assert data["tts"]["max_active_requests"] == 1
    assert data["tts"]["max_queue_size"] == 4
    assert data["tts"]["cache_dir"] == ".cache/speech"


def test_metrics_returns_prometheus_text() -> None:
    client = TestClient(create_app(_stub_settings()))
    client.get("/speech/v1/health/live")

    response = client.get("/speech/v1/metrics")

    assert response.status_code == 200
    text = response.text
    assert "speech_gateway_uptime_seconds" in text
    assert "speech_gateway_active_requests" in text
    assert "speech_gateway_requests_total" in text


def test_local_vite_origin_is_allowed_by_cors() -> None:
    client = TestClient(create_app(_stub_settings()))

    response = client.options(
        "/speech/v1/capabilities",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "GET",
        },
    )

    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "http://localhost:5173"


def test_gateway_origin_is_not_allowlisted_by_cors() -> None:
    client = TestClient(create_app(_stub_settings()))

    response = client.options(
        "/speech/v1/capabilities",
        headers={
            "Origin": "http://localhost:8088",
            "Access-Control-Request-Method": "GET",
        },
    )

    assert "access-control-allow-origin" not in response.headers


def test_stt_transcription_defaults_to_auto_language_detection() -> None:
    worker = FakeASRWorker()
    client = TestClient(create_app(_stub_settings(), asr_worker=worker))

    response = client.post(
        "/speech/v1/stt/transcriptions",
        data={"mode": "final", "request_id": "req_client"},
        files={"audio": ("sample.wav", b"fake-audio", "audio/wav")},
    )

    assert response.status_code == 200
    assert response.json()["text"] == "hello world"
    assert response.json()["language"] == "en"
    assert worker.items[0].language is None
    assert worker.items[0].content_type == "audio/wav"
    assert worker.items[0].request_id == "req_client"


def test_stt_transcription_allows_explicit_language_override() -> None:
    worker = FakeASRWorker()
    client = TestClient(create_app(_stub_settings(), asr_worker=worker))

    response = client.post(
        "/speech/v1/stt/transcriptions",
        data={"language": "sv", "mode": "final"},
        files={"audio": ("sample.wav", b"fake-audio", "audio/wav")},
    )

    assert response.status_code == 200
    assert response.json()["language"] == "sv"
    assert worker.items[0].language == "sv"


def test_stt_transcription_treats_auto_language_as_omitted() -> None:
    worker = FakeASRWorker()
    client = TestClient(create_app(_stub_settings(), asr_worker=worker))

    response = client.post(
        "/speech/v1/stt/transcriptions",
        data={"language": "auto", "mode": "final"},
        files={"audio": ("sample.wav", b"fake-audio", "audio/wav")},
    )

    assert response.status_code == 200
    assert worker.items[0].language is None


def test_stt_transcription_rejects_unsupported_language() -> None:
    client = TestClient(create_app(_stub_settings(), asr_worker=FakeASRWorker()))

    response = client.post(
        "/speech/v1/stt/transcriptions",
        data={"language": "de", "mode": "final"},
        files={"audio": ("sample.wav", b"fake-audio", "audio/wav")},
    )

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "unsupported_language"


def test_stt_transcription_maps_asr_worker_error() -> None:
    worker = FakeASRWorker(
        error=SpeechServiceError(
            status_code=429,
            code="queue_full",
            message="Speech recognition is busy. Please try again.",
            retry_after_ms=2000,
        )
    )
    client = TestClient(create_app(_stub_settings(), asr_worker=worker))

    response = client.post(
        "/speech/v1/stt/transcriptions",
        data={"language": "en", "mode": "final"},
        files={"audio": ("sample.wav", b"fake-audio", "audio/wav")},
    )

    assert response.status_code == 429
    assert response.json()["error"]["code"] == "queue_full"
    assert response.json()["error"]["retry_after_ms"] == 2000


def test_settings_read_environment_at_instantiation(monkeypatch) -> None:
    monkeypatch.setenv("SPEECH_PORT", "8099")
    monkeypatch.setenv("SPEECH_TTS_PRIMARY_ENGINE", "test-engine")

    settings = Settings()

    assert settings.port == 8099
    assert settings.tts_primary_engine == "test-engine"
