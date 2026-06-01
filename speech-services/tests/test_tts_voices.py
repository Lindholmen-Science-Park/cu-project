from __future__ import annotations

import json

from shared.config import Settings
from tts.piper_worker import PiperTTSWorker
from tts.voices import VoiceCatalog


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


def test_piper_worker_reports_malformed_manifest_as_unavailable(tmp_path) -> None:
    manifest = tmp_path / "voices.local.json"
    manifest.write_text("{not json", encoding="utf-8")
    worker = PiperTTSWorker(Settings(tts_voice_manifest=str(manifest)))

    status = worker.status()

    assert status.status == "unavailable"
    assert status.accepting_requests is False
    assert status.details["voice_manifest_error"].startswith("JSONDecodeError")
