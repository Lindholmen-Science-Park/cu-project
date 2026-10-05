from __future__ import annotations

import pytest

from tts.cache import cache_filename, normalize_tts_format, normalize_tts_text, safe_cache_path
from tts.engines import normalize_tts_engine
from tts.languages import normalize_tts_language, to_model_language


def test_tts_language_normalization_accepts_supported_base_or_region_tags() -> None:
    assert normalize_tts_language("en") == "en-US"
    assert normalize_tts_language("sv_se") == "sv-SE"
    assert normalize_tts_language("fr-FR") == "fr-FR"
    assert normalize_tts_language("es-ES") == "es-ES"
    assert to_model_language("sv-SE") == "sv"


def test_tts_language_normalization_rejects_unsupported_language() -> None:
    with pytest.raises(ValueError, match="de-DE"):
        normalize_tts_language("de-DE")


def test_tts_engine_auto_defaults_to_chatterbox() -> None:
    assert normalize_tts_engine(None) == "chatterbox"
    assert normalize_tts_engine("auto") == "chatterbox"
    assert normalize_tts_engine("piper") == "piper"
    with pytest.raises(ValueError, match="made-up-engine"):
        normalize_tts_engine("auto", default="made-up-engine")


def test_tts_cache_filename_is_stable_and_path_safe(tmp_path) -> None:
    first = cache_filename("chatterbox", "voice", "en-US", "ogg_opus", " Hello   world ")
    second = cache_filename("chatterbox", "voice", "en-US", "ogg-opus", "Hello world")
    changed_runtime = cache_filename(
        "chatterbox",
        "voice",
        "en-US",
        "ogg_opus",
        "Hello world",
        cache_key_parts=("voice-sha256",),
    )

    assert first == second
    assert changed_runtime != first
    assert first.endswith(".ogg")
    assert safe_cache_path(tmp_path, first) == tmp_path / first


def test_tts_cache_rejects_unsafe_filename(tmp_path) -> None:
    with pytest.raises(ValueError, match=r"\.\./audio\.wav"):
        safe_cache_path(tmp_path, "../audio.wav")


def test_tts_format_and_text_normalization() -> None:
    assert normalize_tts_format("ogg-opus") == "ogg_opus"
    assert normalize_tts_format("wav") == "wav"
    assert normalize_tts_text(" one\n  two ") == "one two"
