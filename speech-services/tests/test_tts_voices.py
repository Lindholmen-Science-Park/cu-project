from __future__ import annotations

import json
import sys
import types

from shared.config import Settings
from tts import chatterbox_worker
from tts.chatterbox_worker import ChatterboxTTSWorker
from tts.piper_worker import PiperTTSWorker
from tts.voices import VoiceCatalog, VoiceSpec
from tts.worker import SynthesisInput


def test_voice_catalog_loads_manifest_and_resolves_relative_paths(tmp_path) -> None:
    manifest = tmp_path / "voices.local.json"
    manifest.write_text(
        json.dumps(
            {
                "voices": [
                    {
                        "id": "sv-piper",
                        "language": "sv",
                        "engine": "piper",
                        "model_path": "piper/sv.onnx",
                        "config_path": "piper/sv.onnx.json",
                    }
                ]
            }
        ),
        encoding="utf-8",
    )

    catalog = VoiceCatalog.load(manifest)
    voice = catalog.resolve("piper", "sv-SE")

    assert voice.id == "sv-piper"
    assert voice.language == "sv-SE"
    assert voice.model_path == tmp_path / "piper/sv.onnx"
    assert voice.config_path == tmp_path / "piper/sv.onnx.json"
    assert catalog.capabilities() == [{"id": "sv-piper", "language": "sv-SE", "engine": "piper"}]


def test_voice_catalog_merges_default_voices_without_overwriting_manifest_entries(tmp_path) -> None:
    custom_voice = VoiceSpec(
        id="en-US-guide-chatterbox",
        language="en-US",
        engine="chatterbox",
        reference_audio_path=tmp_path / "custom.wav",
    )
    catalog = VoiceCatalog([custom_voice], manifest_path=tmp_path / "voices.local.json")

    merged = catalog.with_voices(
        [
            VoiceSpec(id="en-US-guide-chatterbox", language="en-US", engine="chatterbox"),
            VoiceSpec(id="sv-SE-guide-chatterbox", language="sv-SE", engine="chatterbox"),
        ]
    )

    assert merged.manifest_path == catalog.manifest_path
    assert merged.resolve("chatterbox", "en-US").reference_audio_path == tmp_path / "custom.wav"
    assert merged.resolve("chatterbox", "sv-SE").reference_audio_path is None


def test_piper_worker_reports_malformed_manifest_as_unavailable(tmp_path) -> None:
    manifest = tmp_path / "voices.local.json"
    manifest.write_text("{not json", encoding="utf-8")
    worker = PiperTTSWorker(Settings(tts_voice_manifest=str(manifest)))

    status = worker.status()

    assert status.status == "unavailable"
    assert status.accepting_requests is False
    assert status.details["voice_manifest_error"].startswith("JSONDecodeError")


def test_chatterbox_worker_reports_built_in_voices_ready_without_manifest(monkeypatch, tmp_path) -> None:
    monkeypatch.setattr(chatterbox_worker.importlib.util, "find_spec", lambda _name: object())
    worker = ChatterboxTTSWorker(
        Settings(tts_voice_manifest=str(tmp_path / "missing.json"), tts_load_model_on_startup=False)
    )

    status = worker.status()

    assert status.status == "ready"
    assert status.accepting_requests is True
    assert status.details["voice_count"] == 4
    assert status.details["missing_reference_voices"] == []


def test_chatterbox_builtin_voice_omits_audio_prompt(monkeypatch, tmp_path) -> None:
    class FakeModel:
        def __init__(self):
            self.calls = []

        def generate(self, text, **kwargs):
            self.calls.append({"text": text, **kwargs})
            return [0]

    fake_model = FakeModel()
    worker = ChatterboxTTSWorker(
        Settings(tts_cache_dir=str(tmp_path / "cache"), tts_voice_manifest=str(tmp_path / "missing.json"))
    )
    worker._model = fake_model
    worker._sample_rate = 24000

    def fake_write_wav(path, _samples, _sample_rate):
        path.write_bytes(b"wav")

    def fake_convert_wav(_source, destination, _audio_format):
        destination.write_bytes(b"audio")

    monkeypatch.setattr(chatterbox_worker, "write_wav", fake_write_wav)
    monkeypatch.setattr(chatterbox_worker, "convert_wav", fake_convert_wav)
    monkeypatch.setattr(chatterbox_worker, "probe_duration_ms", lambda _path: 1234)

    result = worker._synthesize_sync(
        SynthesisInput(text="Hello from Goteverse", language="en-US", format="wav")
    )

    assert result.voice_id == "en-US-guide-chatterbox"
    assert fake_model.calls == [{"text": "Hello from Goteverse", "language_id": "en"}]


def test_chatterbox_load_uses_configured_t3_model_when_supported(monkeypatch, tmp_path) -> None:
    calls = []

    torch_module = types.ModuleType("torch")
    torch_module.device = lambda value: f"device:{value}"
    mtl_module = types.ModuleType("chatterbox.mtl_tts")

    class FakeChatterboxMultilingualTTS:
        @classmethod
        def from_pretrained(cls, device, t3_model=None):
            calls.append({"device": device, "t3_model": t3_model})
            return types.SimpleNamespace(sr=24000)

    mtl_module.ChatterboxMultilingualTTS = FakeChatterboxMultilingualTTS
    monkeypatch.setitem(sys.modules, "torch", torch_module)
    monkeypatch.setitem(sys.modules, "chatterbox.mtl_tts", mtl_module)
    worker = ChatterboxTTSWorker(
        Settings(
            tts_chatterbox_device="cuda",
            tts_chatterbox_t3_model="v3",
            tts_voice_manifest=str(tmp_path / "missing.json"),
        )
    )

    worker._load_sync()

    assert calls == [{"device": "device:cuda", "t3_model": "v3"}]
    assert worker._sample_rate == 24000
