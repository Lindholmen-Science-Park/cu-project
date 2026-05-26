# Speech Benchmarks

Use `scripts/stt_compare.py` for local STT model comparisons through the
public gateway API. It can run the same samples through the primary Qwen route
and the explicit Whisper benchmark route.

Swedish benchmark summaries are collected in
[`stt-swedish-results.md`](stt-swedish-results.md).

Do not commit microphone recordings, generated audio, downloaded model
artifacts, or raw benchmark media. Keep those under ignored local folders.
