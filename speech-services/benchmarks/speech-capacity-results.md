# Speech Capacity Results

Track summarized STT/TTS capacity results here. Raw JSON reports belong under
`reports/local/` and are intentionally ignored.

## Local RTX 5070 Ti

Environment:

- WSL2/Linux on RTX 5070 Ti 16 GB VRAM.
- Gateway, ASR, and TTS services ran as separate local processes.
- STT used the default Whisper large-v3-turbo path.
- Piper and Chatterbox TTS measurements used local ignored voice artifacts under
  `voice-assets/`.
- TTS rows used uncached text inputs. Raw response reports verified
  `cached: false`.
- WSL did not expose reliable per-process VRAM via `nvidia-smi` for these runs,
  so VRAM values below are total GPU memory used by the system during the sample.
- The idle rerun wrote all raw reports before WSL restarted uncleanly. The Linux
  journal did not show an in-guest OOM kill.

### Idle Rerun

This is the preferred local RTX 5070 Ti reference run. The machine was not
running the unrelated heavy workloads that affected the earlier measurement.

| Date | Scenario | Engines | Requests | Concurrency | p50 latency | p95 latency | Total VRAM peak |
|---|---|---|---:|---:|---:|---:|---:|
| 2026-06-01 | STT only | Whisper large-v3-turbo | 4 STT | 2 | 1185 ms | 1461 ms | 5132 MiB |
| 2026-06-01 | TTS only | Piper | 4 TTS | 1 | 1138 ms | 1433 ms | 5132 MiB |
| 2026-06-01 | Mixed | Whisper large-v3-turbo + Piper | 4 STT, 4 TTS | 2 | 1289 ms | 1939 ms | 5132 MiB |
| 2026-06-01 | TTS only | Chatterbox Multilingual | 2 TTS | 1 | 2888 ms | 5258 ms | 8906 MiB |
| 2026-06-01 | Mixed | Whisper large-v3-turbo + Chatterbox Multilingual | 2 STT, 2 TTS | 2 | 3473 ms | 5824 ms | 8907 MiB |

Detailed notes:

- STT only: ASR RSS peak 818 MiB, ASR VmHWM 1769 MiB. Source report:
  `reports/local/capacity-stt-whisper-idle-20260601.json`. English and Swedish
  local smoke samples.
- Piper only: Piper RSS 51 MiB, Piper VmHWM 51 MiB. Source report:
  `reports/local/capacity-tts-piper-idle-20260601.json`. Chatterbox was not
  resident.
- Mixed Whisper + Piper: STT p50/p95 303/380 ms; TTS p50/p95 1838/1939 ms.
  ASR RSS 818 MiB, ASR VmHWM 1769 MiB; Piper RSS 51 MiB, Piper VmHWM 51 MiB.
  Source report: `reports/local/capacity-mixed-whisper-piper-idle-20260601.json`.
  This is the lightweight low-resource path.
- Chatterbox only: Chatterbox RSS peak 3177 MiB, Chatterbox VmHWM 5206 MiB.
  Source report: `reports/local/capacity-tts-chatterbox-idle-20260601.json`.
  Reference clips were generated locally from Piper.
- Mixed Whisper + Chatterbox: STT p50/p95 332/371 ms; TTS p50/p95
  3473/5824 ms. ASR RSS 818 MiB, ASR VmHWM 1769 MiB; Chatterbox RSS
  3177 MiB, Chatterbox VmHWM 5206 MiB. Source report:
  `reports/local/capacity-mixed-whisper-chatterbox-idle-20260601.json`.
  Chatterbox latency improved compared with the earlier busy-machine run, but
  remains within the RTX 5070 Ti capacity target and is the preferred default
  after side-by-side quality comparison.

### Earlier Run

This run is retained for comparison, but the idle rerun above should be used
for local capacity decisions.

| Date | Scenario | Engines | Requests | Concurrency | p50 latency | p95 latency | Total VRAM peak |
|---|---|---|---:|---:|---:|---:|---:|
| 2026-06-01 | STT only | Whisper large-v3-turbo | 4 STT | 2 | 2256 ms | 2263 ms | 9797 MiB |
| 2026-06-01 | TTS only | Piper | 4 TTS | 1 | 1492 ms | 1606 ms | 9879 MiB |
| 2026-06-01 | Mixed | Whisper large-v3-turbo + Piper | 4 STT, 4 TTS | 2 | 1506 ms | 1611 ms | 10160 MiB |
| 2026-06-01 | TTS only | Chatterbox Multilingual | 2 TTS | 1 | 5137 ms | 5489 ms | 12519 MiB |
| 2026-06-01 | Mixed | Whisper large-v3-turbo + Chatterbox Multilingual | 2 STT, 2 TTS | 2 | 5045 ms | 17605 ms | 13530 MiB |

Earlier-run notes:

- STT only: ASR RSS 816 MiB, ASR VmHWM 1772 MiB. Source report:
  `reports/local/capacity-stt-whisper-current.json`. English and Swedish local
  smoke samples.
- Piper only: Piper RSS 51 MiB, Piper VmHWM 51 MiB. Source report:
  `reports/local/capacity-tts-piper-current.json`. Chatterbox was not resident.
- Mixed Whisper + Piper: STT p50/p95 1147/1423 ms; TTS p50/p95 1591/1611 ms.
  ASR RSS 816 MiB, ASR VmHWM 1772 MiB; Piper RSS 51 MiB, Piper VmHWM 51 MiB.
  Source report: `reports/local/capacity-mixed-whisper-piper-current.json`.
  This was the default path at the time of the earlier run.
- Chatterbox only: Chatterbox RSS 3210 MiB, Chatterbox VmHWM 5226 MiB. Source
  report: `reports/local/capacity-tts-chatterbox-uncached.json`. Reference
  clips were generated locally from Piper.
- Mixed Whisper + Chatterbox: STT p50/p95 367/391 ms; TTS p50/p95
  5045/17605 ms. ASR RSS 816 MiB, ASR VmHWM 1772 MiB; Chatterbox RSS
  3223 MiB, Chatterbox VmHWM 5226 MiB. Source report:
  `reports/local/capacity-mixed-whisper-chatterbox-uncached2.json`. One
  concurrent Chatterbox generation took 17.6 s while the machine had other
  workload pressure, so prefer the idle rerun above for current decisions.
