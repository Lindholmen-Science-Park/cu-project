from __future__ import annotations

from asr.whisper_worker import FasterWhisperASRWorker
from shared.config import Settings


def test_whisper_worker_uses_turbo_as_production_default_for_all_languages() -> None:
    settings = Settings()
    worker = FasterWhisperASRWorker(settings)

    for requested_language in (None, "en", "sv", "fr", "es"):
        language, model, revision = worker.target_model(requested_language)

        assert language == "en"
        assert model == "mobiuslabsgmbh/faster-whisper-large-v3-turbo"
        assert revision == "0a363e9161cbc7ed1431c9597a8ceaf0c4f78fcf"


def test_whisper_worker_can_enable_language_specific_benchmark_models() -> None:
    settings = Settings(asr_whisper_use_language_models=True)
    worker = FasterWhisperASRWorker(settings)

    assert worker.target_model("sv")[1] == "KBLab/kb-whisper-medium"
    assert worker.target_model("en")[1] == "mobiuslabsgmbh/faster-whisper-large-v3-turbo"
    assert worker.target_model(None)[1] == "mobiuslabsgmbh/faster-whisper-large-v3-turbo"


def test_whisper_worker_metric_model_id_matches_requested_language() -> None:
    settings = Settings()
    worker = FasterWhisperASRWorker(settings)

    assert worker.metric_model_id("sv") == "mobiuslabsgmbh/faster-whisper-large-v3-turbo"
    assert worker.metric_model_id("en") == "mobiuslabsgmbh/faster-whisper-large-v3-turbo"
