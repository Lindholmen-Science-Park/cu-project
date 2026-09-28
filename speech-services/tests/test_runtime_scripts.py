from __future__ import annotations

import json
import sys
import types
from pathlib import Path
from typing import Any

from scripts import download_chatterbox_model, run_local_stack, speech_roundtrip_smoke
from shared.config import CHATTERBOX_MODEL_ID, CHATTERBOX_MODEL_REVISION
from tts.chatterbox_models import required_chatterbox_model_files


def test_chatterbox_runtime_uses_pinned_github_v3_source() -> None:
    override = Path("requirements/tts-chatterbox.overrides.txt").read_text(encoding="utf-8")
    assert "resemble-perth @ git+https://github.com/resemble-ai/Perth.git@ce86c49d029f42272c1902eccb675556b9ed2330" in override
    requirements = Path("requirements/tts-chatterbox.lock.txt")
    text = requirements.read_text(encoding="utf-8")

    assert (
        "chatterbox-tts @ git+https://github.com/resemble-ai/chatterbox.git@65b18437192794391a0308a8f705b1e33e633948"
    ) in text
    assert "chatterbox-tts==0.1.7" not in text


def test_colocated_env_example_stays_loopback_cuda() -> None:
    text = Path("config/speech.colocated.env.example").read_text(encoding="utf-8")

    assert "SPEECH_HOST=127.0.0.1" in text
    assert "SPEECH_PORT=8088" in text
    assert "SPEECH_ASR_WHISPER_DEVICE=cuda" in text
    assert "SPEECH_TTS_CHATTERBOX_DEVICE=cuda" in text
    assert "0.0.0.0" not in text


def test_default_local_stack_uses_whisper_chatterbox_and_gateway() -> None:
    services = run_local_stack.default_services()

    assert [service.name for service in services] == ["asr-whisper", "tts-chatterbox", "gateway"]
    commands = [" ".join(service.command) for service in services]
    assert "scripts/run_asr_whisper.sh" in commands[0]
    assert "scripts/run_tts_chatterbox.sh" in commands[1]
    assert "scripts/run_gateway.sh" in commands[2]


def test_chatterbox_download_uses_pinned_snapshot_and_verifies_files(monkeypatch, tmp_path, capsys) -> None:
    calls: list[dict[str, Any]] = []
    huggingface_module = types.ModuleType("huggingface_hub")

    def fake_snapshot_download(**kwargs):
        calls.append(kwargs)
        output_dir = Path(kwargs["local_dir"])
        for filename in kwargs["allow_patterns"]:
            destination = output_dir / filename
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(b"model-data")
        return str(output_dir)

    huggingface_module.snapshot_download = fake_snapshot_download
    monkeypatch.setitem(sys.modules, "huggingface_hub", huggingface_module)
    output_dir = tmp_path / "chatterbox-model"
    monkeypatch.setattr(sys, "argv", ["download_chatterbox_model.py", "--output-dir", str(output_dir)])

    result = download_chatterbox_model.main()
    payload = json.loads(capsys.readouterr().out)

    assert result == 0
    assert calls == [
        {
            "repo_id": CHATTERBOX_MODEL_ID,
            "revision": CHATTERBOX_MODEL_REVISION,
            "local_dir": output_dir,
            "allow_patterns": required_chatterbox_model_files("v3"),
        }
    ]
    assert payload["ok"] is True
    assert payload["operation"] == "pinned-download"
    assert payload["configured_revision"] == CHATTERBOX_MODEL_REVISION
    assert Path(payload["path"]) == output_dir.resolve()


def test_chatterbox_verify_only_checks_existing_artifacts_without_download(monkeypatch, tmp_path, capsys) -> None:
    output_dir = tmp_path / "existing-chatterbox-model"
    output_dir.mkdir()
    for filename in required_chatterbox_model_files("v3"):
        (output_dir / filename).write_bytes(b"model-data")
    monkeypatch.setattr(
        sys,
        "argv",
        ["download_chatterbox_model.py", "--output-dir", str(output_dir), "--verify-only"],
    )

    result = download_chatterbox_model.main()
    payload = json.loads(capsys.readouterr().out)

    assert result == 0
    assert payload["operation"] == "artifact-check"
    assert payload["configured_revision"] == CHATTERBOX_MODEL_REVISION
    assert Path(payload["path"]) == output_dir.resolve()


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
