from __future__ import annotations

from pathlib import Path
from typing import Any

from scripts import run_local_stack, speech_roundtrip_smoke


def test_chatterbox_runtime_uses_pinned_github_v3_source() -> None:
    requirements = Path("requirements/tts-chatterbox.lock.txt")
    text = requirements.read_text(encoding="utf-8")

    assert (
        "chatterbox-tts @ git+https://github.com/resemble-ai/chatterbox.git"
        "@65b18437192794391a0308a8f705b1e33e633948"
    ) in text
    assert "chatterbox-tts==0.1.7" not in text


def test_default_local_stack_uses_whisper_chatterbox_and_gateway() -> None:
    services = run_local_stack.default_services()

    assert [service.name for service in services] == ["asr-whisper", "tts-chatterbox", "gateway"]
    commands = [" ".join(service.command) for service in services]
    assert "scripts/run_asr_whisper.sh" in commands[0]
    assert "scripts/run_tts_chatterbox.sh" in commands[1]
    assert "scripts/run_gateway.sh" in commands[2]
    assert all("piper" not in command for command in commands)


def test_local_stack_readiness_url_normalization() -> None:
    assert (
        run_local_stack.readiness_url("http://127.0.0.1:8088/", "/speech/v1/health/ready")
        == "http://127.0.0.1:8088/speech/v1/health/ready"
    )


def test_roundtrip_smoke_tts_request_omits_engine(monkeypatch) -> None:
    calls: list[dict[str, Any]] = []

    class FakeResponse:
        def raise_for_status(self) -> None:
            return None

        def json(self) -> dict[str, str]:
            return {"engine": "chatterbox", "audio_url": "/speech/v1/tts/cache/test.wav"}

    def fake_post(url: str, **kwargs) -> FakeResponse:
        calls.append({"url": url, **kwargs})
        return FakeResponse()

    monkeypatch.setattr(speech_roundtrip_smoke.httpx, "post", fake_post)

    result = speech_roundtrip_smoke.synthesize_default_tts(
        gateway_url="http://127.0.0.1:8088",
        text="Hello",
        language="en-US",
        voice_id="en-US-guide-chatterbox",
        audio_format="wav",
        timeout_s=180,
    )

    assert result["engine"] == "chatterbox"
    assert calls[0]["url"] == "http://127.0.0.1:8088/speech/v1/tts"
    assert calls[0]["json"] == {
        "text": "Hello",
        "language": "en-US",
        "format": "wav",
        "voice_id": "en-US-guide-chatterbox",
    }
