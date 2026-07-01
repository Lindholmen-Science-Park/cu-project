from __future__ import annotations

import pytest

from asr.engines import normalize_asr_engine


def test_engine_defaults_to_whisper() -> None:
    assert normalize_asr_engine(None) == "whisper"
    assert normalize_asr_engine("") == "whisper"


def test_whisper_engine_is_explicit() -> None:
    assert normalize_asr_engine("whisper") == "whisper"


def test_unsupported_engine_is_rejected() -> None:
    with pytest.raises(ValueError, match="made-up-engine"):
        normalize_asr_engine("made-up-engine")
