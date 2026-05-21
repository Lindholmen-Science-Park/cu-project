from __future__ import annotations

from fastapi.testclient import TestClient

from gateway.app import create_app
from shared.config import Settings


def test_live_health_returns_service_status() -> None:
    client = TestClient(create_app())

    response = client.get("/speech/v1/health/live")

    assert response.status_code == 200
    assert response.json() == {
        "status": "live",
        "service": "goteverse-speech-services",
        "version": "0.1.0",
    }
    assert response.headers["X-Request-ID"].startswith("req_")


def test_ready_health_reports_stub_workers() -> None:
    client = TestClient(create_app())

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
    client = TestClient(create_app())

    response = client.get("/speech/v1/capabilities")

    assert response.status_code == 200
    data = response.json()
    assert data["stt"]["languages"] == ["en", "sv", "fr", "es"]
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
    client = TestClient(create_app())
    client.get("/speech/v1/health/live")

    response = client.get("/speech/v1/metrics")

    assert response.status_code == 200
    text = response.text
    assert "speech_gateway_uptime_seconds" in text
    assert "speech_gateway_active_requests" in text
    assert "speech_gateway_requests_total" in text


def test_local_vite_origin_is_allowed_by_cors() -> None:
    client = TestClient(create_app())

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
    client = TestClient(create_app())

    response = client.options(
        "/speech/v1/capabilities",
        headers={
            "Origin": "http://localhost:8088",
            "Access-Control-Request-Method": "GET",
        },
    )

    assert "access-control-allow-origin" not in response.headers


def test_settings_read_environment_at_instantiation(monkeypatch) -> None:
    monkeypatch.setenv("SPEECH_PORT", "8099")
    monkeypatch.setenv("SPEECH_TTS_PRIMARY_ENGINE", "test-engine")

    settings = Settings()

    assert settings.port == 8099
    assert settings.tts_primary_engine == "test-engine"
