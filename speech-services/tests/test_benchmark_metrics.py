from __future__ import annotations

from scripts.stt_eval_utils import char_error_stats, normalize_text, word_error_stats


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
