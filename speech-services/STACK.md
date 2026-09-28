Goteverse Speech Stack

Goteverse uses a centralized GPU-accelerated speech stack for text-to-speech (TTS) and speech-to-text (STT).

The stack consists of a FastAPI gateway (/speech/v1) and two independent GPU services: Chatterbox Multilingual v3 for speech synthesis and Faster Whisper large-v3-turbo for transcription.

The speech services are designed to run independently from Omniverse Kit streaming workers. Running speech inference and Omniverse Kit on the same GPU has caused CUDA resource contention and instability. A production deployment therefore requires dedicated GPU capacity for the speech stack.

Text-to-Speech
Component	Specification
Engine	Chatterbox Multilingual v3 (Resemble AI)
Model repository	ResembleAI/chatterbox
T3 checkpoint	v3 (t3_mtl23ls_v3.safetensors)
Pinned model snapshot	5bb1f6ee58e50c3b8d408bc82a6d3740c2db6e18
Pinned package commit	github-65b18437192794391a0308a8f705b1e33e633948
Package SHA-256	83782500e3ad4e7c919132e9d7eb8755f29f57c5bde5ec48c655ca23a4eb113c
Runtime	Python 3.14, CUDA
Supported API languages	English, Swedish, French, Spanish (en-US, sv-SE, fr-FR, es-ES)
Voices	Chatterbox built-in guide voices
Maximum input	1,200 characters per request
Synthesis concurrency	1 active synthesis request at a time, with a small request queue

Model weights are not stored in the application repository. The pinned model snapshot is downloaded separately and loaded from local storage at runtime.

Speech-to-Text
Component	Specification
Engine	Faster Whisper large-v3-turbo
Model repository	mobiuslabsgmbh/faster-whisper-large-v3-turbo
Pinned model snapshot	0a363e9161cbc7ed1431c9597a8ceaf0c4f78fcf
Runtime	Python 3.12, CUDA, float16
Supported API languages	English, Swedish, French, Spanish (en, sv, fr, es)
Language detection	Automatic detection supported
Architecture

The speech stack exposes a browser-facing FastAPI gateway under /speech/v1. The gateway provides speech capabilities, transcription and speech synthesis through separate Whisper and Chatterbox GPU services.

The speech stack is independent of the Omniverse Kit runtime. There is no direct dependency or communication between Kit and the speech services.

The API layer is host-agnostic, allowing the speech stack to be deployed as a centralized service and shared by multiple clients or streaming workers.

Infrastructure Requirements

The speech stack requires dedicated NVIDIA GPU capacity with CUDA support.

The GPU must provide sufficient VRAM to run Chatterbox Multilingual v3 and Faster Whisper large-v3-turbo without competing with Omniverse Kit or other GPU-intensive workloads.

The host also requires local storage for the pinned model snapshots, Python environments, CUDA dependencies and associated runtime components. The complete installation should be provisioned with tens of gigabytes of available disk capacity.

For production use, the speech workload should be isolated from Omniverse Kit GPU workloads. Sharing the same GPU between speech inference and Kit streaming is not considered a supported production configuration due to observed CUDA resource contention and runtime instability.