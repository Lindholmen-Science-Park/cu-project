# Speech Benchmarks

Use `scripts/stt_compare.py` for local STT model comparisons through the
public gateway API. It can run the same samples through the default Whisper
route and explicit Qwen/KB-Whisper evaluation routes.

Use `scripts/speech_capacity.py` for local STT/TTS capacity checks through the
same public gateway. It records raw JSON reports under ignored `reports/local/`
and the durable summary belongs in
[`speech-capacity-results.md`](speech-capacity-results.md).

Swedish benchmark summaries are collected in
[`stt-swedish-results.md`](stt-swedish-results.md).

Do not commit microphone recordings, generated audio, downloaded model
artifacts, or raw benchmark media. Keep those under ignored local folders.
