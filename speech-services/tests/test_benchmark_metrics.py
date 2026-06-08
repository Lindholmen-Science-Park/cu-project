from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

from scripts.stt_eval_utils import char_error_stats, normalize_text, word_error_stats


def _load_speech_capacity_module():
    scripts_dir = Path(__file__).resolve().parents[1] / "scripts"
    sys.path.insert(0, str(scripts_dir))
    try:
        spec = importlib.util.spec_from_file_location("speech_capacity_under_test", scripts_dir / "speech_capacity.py")
        assert spec is not None
        assert spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module
    finally:
        sys.path.remove(str(scripts_dir))


def test_swedish_benchmark_text_normalization_preserves_letters() -> None:
    assert normalize_text("Hur kommer jag till restaurangen?") == "hur kommer jag till restaurangen"
    assert normalize_text("Månens yta, blågröna öar!") == "månens yta blågröna öar"


def test_word_error_stats_count_substitution() -> None:
    errors, total = word_error_stats("hur kommer jag dit", "hur hittar jag dit")

    assert errors == 1
    assert total == 4


def test_char_error_stats_ignore_spaces_and_punctuation() -> None:
    errors, total = char_error_stats("hej då!", "hejda")

    assert errors == 1
    assert total == 5


def test_capacity_tts_only_defaults_to_chatterbox() -> None:
    module = _load_speech_capacity_module()

    args = module.build_parser().parse_args(["--scenario", "tts-only"])

    assert args.tts_engine == "chatterbox"
