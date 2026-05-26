from __future__ import annotations

import pytest

from asr.engines import normalize_asr_engine


def test_engine_defaults_to_whisper() -> None:
    assert normalize_asr_engine(None) == "whisper"
    assert normalize_asr_engine("") == "whisper"


def test_primary_engine_is_explicit_qwen_route() -> None:
    assert normalize_asr_engine("primary") == "primary"
    assert normalize_asr_engine("qwen") == "primary"


def test_whisper_engine_is_explicit() -> None:
    assert normalize_asr_engine("whisper") == "whisper"


def test_unsupported_engine_is_rejected() -> None:
    with pytest.raises(ValueError, match="fallback"):
        normalize_asr_engine("fallback")
