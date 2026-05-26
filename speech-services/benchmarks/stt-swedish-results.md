# Swedish STT Benchmark Results

This file collects durable summary results for Swedish STT model evaluation.
Raw JSON reports, dataset caches, recordings, and model artifacts stay in
ignored local directories.

## FLEURS Swedish Test

Run date: 2026-05-26

Dataset:

- Name: `google/fleurs`
- Config: `sv_se`
- Split: `test`
- Samples: 759
- Reference text: FLEURS normalized `transcription`

Evaluation setup:

- Gateway endpoint: `/speech/v1/stt/transcriptions`
- Language mode: forced Swedish hint, `language=sv`
- Audio was submitted through the same public gateway path used by the browser
  STT flow.
- Latency and throughput should not be used for model selection from this run;
  the workstation had other heavy workloads active. WER and CER are the useful
  signals.

| Model | Engine | Successful samples | Failed samples | WER | CER |
| --- | --- | ---: | ---: | ---: | ---: |
| KB-Whisper medium | `whisper` | 759 | 0 | 6.49% | 2.21% |
| Whisper large-v3-turbo | `whisper` | 759 | 0 | 8.43% | 2.52% |
| Qwen3-ASR 1.7B | `primary` | 759 | 0 | 19.59% | 6.64% |
| Qwen3-ASR 0.6B | `primary` | 759 | 0 | 35.51% | 12.59% |

Local report files:

- `reports/local/fleurs-sv-kb-whisper-medium.json`
- `reports/local/fleurs-sv-whisper-large-v3-turbo.json`
- `reports/local/fleurs-sv-qwen3-asr-1.7b.json`
- `reports/local/fleurs-sv-qwen3-asr-0.6b.json`

Notes:

- KB-Whisper medium is the strongest Swedish STT candidate in this run.
- Whisper large-v3-turbo is also substantially better than both Qwen3-ASR
  candidates on Swedish FLEURS, but trails KB-Whisper medium on WER and CER.
- Qwen3-ASR 1.7B is much better than Qwen3-ASR 0.6B, but neither Qwen result is
  competitive with the Whisper-family Swedish results on this dataset.
- This run measures Swedish transcription quality with a forced language hint,
  not automatic language detection behavior.

## Why Common Voice

Mozilla Common Voice Swedish has now been evaluated through the accessible
Hugging Face parquet mirror `fixie-ai/common_voice_17_0`.

- FLEURS is clean read speech and is useful for a controlled first comparison.
- Common Voice Swedish adds broader speaker, microphone, accent, and recording
  variation, which is closer to browser microphone input.
- Running both datasets reduces the risk of choosing a model that only performs
  well on one corpus style.

## Common Voice Swedish Test

Run date: 2026-05-26

Dataset:

- Name: `fixie-ai/common_voice_17_0`
- Config: `sv-SE`
- Split: `test`
- Samples: 5259
- Reference text: `sentence`
- Total reference audio duration: 23812.29 seconds

Evaluation setup:

- Gateway endpoint: `/speech/v1/stt/transcriptions`
- Full split language mode: forced Swedish hint, `language=sv`
- Smaller language-detection pass: omitted language hint, 500 samples
- The language-detection pass measures each preselected benchmark model with
  the `language` form field omitted. It does not measure automatic model
  routing between KB-Whisper and Whisper large-v3-turbo.
- Latency and throughput are valid for this run; the workstation was no longer
  running other heavy workloads.
- WSL/NVIDIA reported per-process VRAM as `N/A`, so VRAM below is measured as
  total GPU `memory.used` delta from the baseline captured before starting each
  ASR worker.

Forced Swedish full split:

| Model | Engine | Samples | Failed | WER | CER | p50 latency | p95 latency | Throughput | RSS peak | RSS HWM | VRAM delta peak |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| KB-Whisper medium | `whisper` | 5259 | 0 | 5.35% | 2.13% | 269 ms | 413 ms | 14.78x realtime | 1046 MiB | 1683 MiB | 2199 MiB |
| Whisper large-v3-turbo | `whisper` | 5259 | 0 | 10.49% | 3.81% | 182 ms | 238 ms | 21.41x realtime | 945 MiB | 1769 MiB | 2371 MiB |
| Qwen3-ASR 1.7B | `primary` | 5259 | 0 | 22.56% | 8.93% | 384 ms | 694 ms | 10.46x realtime | 2439 MiB | 5229 MiB | 5087 MiB |
| Qwen3-ASR 0.6B | `primary` | 5259 | 0 | 37.68% | 15.55% | 360 ms | 652 ms | 11.07x realtime | 2430 MiB | 2987 MiB | 2118 MiB |

Automatic language detection, first 500 samples:

| Model | Engine | Samples | Failed | WER | CER | p50 latency | p95 latency | Throughput | RSS peak | VRAM delta peak |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| KB-Whisper medium | `whisper` | 500 | 0 | 6.65% | 2.61% | 373 ms | 538 ms | 12.41x realtime | 1019 MiB | 2290 MiB |
| Whisper large-v3-turbo | `whisper` | 500 | 0 | 15.66% | 6.09% | 302 ms | 371 ms | 15.30x realtime | 858 MiB | 2414 MiB |

Local report files:

- `reports/local/common-voice-sv-kb-whisper-medium.json`
- `reports/local/common-voice-sv-whisper-large-v3-turbo.json`
- `reports/local/common-voice-sv-qwen3-asr-1.7b.json`
- `reports/local/common-voice-sv-qwen3-asr-0.6b.json`
- `reports/local/common-voice-sv-kb-whisper-medium-auto-500.json`
- `reports/local/common-voice-sv-whisper-large-v3-turbo-auto-500.json`

Notes:

- KB-Whisper medium is the best Swedish model on Common Voice by a clear
  margin.
- Whisper large-v3-turbo is faster than KB-Whisper medium, but the quality gap
  is large on Swedish: about 10.49% WER vs 5.35% WER on the full forced-language
  split.
- The current production default is still Whisper large-v3-turbo because it is
  the simplest multilingual path for unknown-language browser input. KB-Whisper
  remains a Swedish-specialized evaluation route rather than automatic routing.
- Qwen3-ASR 1.7B improves substantially over Qwen3-ASR 0.6B, but remains well
  behind the Whisper-family models while using the most VRAM.
- KB-Whisper medium handled omitted language hints well when that model was
  preselected for the 500-sample auto pass. Whisper large-v3-turbo degraded
  notably without the Swedish hint.

## Public Cross-Language Reference Metrics

The tables below collect public reference WER numbers for the other currently
supported STT languages: English, French, and Spanish.

Sources:

- Hugging Face Open ASR Leaderboard README:
  <https://github.com/huggingface/open_asr_leaderboard>
- English short-form CSV snapshot:
  <https://raw.githubusercontent.com/huggingface/open_asr_leaderboard/main/scripts/data/en_shortform.csv>
- Multilingual CSV snapshot:
  <https://raw.githubusercontent.com/huggingface/open_asr_leaderboard/main/scripts/data/multilingual.csv>

Caveats:

- These are public reference numbers, not local Goteverse gateway runs.
- The Open ASR Leaderboard publishes WER and RTFx, but not CER. CER is marked
  as not publicly reported below.
- The `openai/whisper-large-v3-turbo` row is used as the public reference for
  the Whisper large-v3-turbo model family. Our local benchmark sidecar uses the
  CTranslate2/faster-whisper conversion
  `mobiuslabsgmbh/faster-whisper-large-v3-turbo`, so local validation remains
  the source of truth for production decisions.
- KB-Whisper medium is Swedish-specific in our current benchmark routing, so it
  is not included for English, French, or Spanish.

English, Open ASR Leaderboard short-form suite:

| Model | Avg WER | AMI WER | Earnings22 WER | GigaSpeech WER | LibriSpeech clean WER | LibriSpeech other WER | SPGISpeech WER | TED-LIUM WER | VoxPopuli WER | CER |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| Qwen3-ASR 1.7B | 5.76% | 10.56% | 10.25% | 8.74% | 1.63% | 3.40% | 2.84% | 2.28% | 6.35% | Not reported |
| Qwen3-ASR 0.6B | 6.42% | 11.66% | 11.06% | 9.14% | 2.13% | 4.45% | 3.03% | 2.85% | 7.07% | Not reported |
| Whisper large-v3-turbo | 7.83% | 16.13% | 11.63% | 10.14% | 2.10% | 4.24% | 2.97% | 3.57% | 11.87% | Not reported |

French and Spanish, Open ASR Leaderboard multilingual suite:

| Language | Model | CoVoST WER | MLS WER | FLEURS WER | CER |
| --- | --- | ---: | ---: | ---: | --- |
| French | Qwen3-ASR 1.7B | 7.97% | 5.09% | 4.17% | Not reported |
| French | Qwen3-ASR 0.6B | 10.85% | 8.52% | 7.07% | Not reported |
| French | Whisper large-v3-turbo | 11.40% | 4.27% | 5.04% | Not reported |
| Spanish | Qwen3-ASR 1.7B | 4.13% | 4.48% | 3.00% | Not reported |
| Spanish | Qwen3-ASR 0.6B | 6.56% | 6.98% | 4.46% | Not reported |
| Spanish | Whisper large-v3-turbo | 6.35% | 3.96% | 2.70% | Not reported |

Reference observations:

- Public English short-form WER favors Qwen3-ASR 1.7B among the three current
  candidates, with Qwen3-ASR 0.6B close behind and Whisper large-v3-turbo
  behind on the suite average.
- Public French WER is mixed: Qwen3-ASR 1.7B is better on CoVoST and FLEURS,
  while Whisper large-v3-turbo is better on MLS.
- Public Spanish WER favors Whisper large-v3-turbo on MLS and FLEURS, while
  Qwen3-ASR 1.7B is better on CoVoST.
- Because public CER is not available from these leaderboard snapshots, local
  Goteverse evaluations are still needed if CER parity across all supported
  languages becomes a selection requirement.
