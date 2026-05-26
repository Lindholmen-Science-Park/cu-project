from __future__ import annotations

import pytest

from asr.languages import normalize_api_language, to_api_language, to_qwen_language


def test_language_auto_inputs_normalize_to_none() -> None:
    assert normalize_api_language(None) is None
    assert normalize_api_language("") is None
    assert normalize_api_language("auto") is None
    assert to_qwen_language(None) is None
    assert to_qwen_language("auto") is None


def test_explicit_language_maps_to_qwen_language() -> None:
    assert normalize_api_language("SV") == "sv"
    assert to_qwen_language("sv") == "Swedish"


def test_detected_qwen_language_maps_to_api_language() -> None:
    assert to_api_language("Swedish") == "sv"
    assert to_api_language("English,Swedish") == "en"
    assert to_api_language("German,swedish") == "sv"
    assert to_api_language("sv") == "sv"
    assert to_api_language("fr-FR") == "fr"
    assert to_api_language("", fallback="fr") == "fr"
    assert to_api_language("") == "und"


def test_unsupported_explicit_language_is_rejected() -> None:
    with pytest.raises(ValueError, match="de"):
        normalize_api_language("de")
