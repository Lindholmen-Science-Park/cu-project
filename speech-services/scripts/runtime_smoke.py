from __future__ import annotations

import importlib
import json
import sys
from typing import Any


def _import_module(name: str) -> dict[str, Any]:
    try:
        module = importlib.import_module(name)
    except Exception as exc:
        return {
            "ok": False,
            "module": name,
            "error": type(exc).__name__,
            "detail": str(exc),
        }
    return {
        "ok": True,
        "module": name,
        "version": getattr(module, "__version__", None),
    }


def _torch_cuda() -> dict[str, Any]:
    imported = _import_module("torch")
    if not imported["ok"]:
        return imported

    import torch

    result: dict[str, Any] = {
        "ok": False,
        "module": "torch",
        "version": torch.__version__,
        "torch_cuda_version": torch.version.cuda,
        "cuda_built": bool(torch.backends.cuda.is_built()),
        "cuda_available": bool(torch.cuda.is_available()),
        "device_count": int(torch.cuda.device_count()),
    }

    if not torch.cuda.is_available():
        return result

    tensor = torch.tensor([1.0, 2.0, 3.0], device="cuda:0")
    result.update(
        {
            "ok": tensor.sum().item() == 6.0,
            "device_name": torch.cuda.get_device_properties(0).name,
        }
    )
    return result


def _ctranslate2_cuda() -> dict[str, Any]:
    imported = _import_module("ctranslate2")
    if not imported["ok"]:
        return imported

    import ctranslate2

    return {
        "ok": ctranslate2.get_cuda_device_count() > 0,
        "module": "ctranslate2",
        "version": ctranslate2.__version__,
        "cuda_device_count": ctranslate2.get_cuda_device_count(),
    }


def main() -> int:
    if len(sys.argv) != 2:
        print(
            "usage: runtime_smoke.py <cuda-smoke|asr-qwen|asr-qwen-vllm|asr-whisper|tts-chatterbox>",
            file=sys.stderr,
        )
        return 2

    profile = sys.argv[1]
    checks: list[dict[str, Any]]
    if profile == "cuda-smoke":
        checks = [_torch_cuda()]
    elif profile == "asr-qwen":
        checks = [
            _torch_cuda(),
            _import_module("qwen_asr"),
            _import_module("qwen_omni_utils"),
            _import_module("transformers"),
            _import_module("silero_vad"),
            _import_module("onnxruntime"),
            _import_module("datasets"),
        ]
    elif profile == "asr-qwen-vllm":
        checks = [
            _torch_cuda(),
            _import_module("vllm"),
        ]
    elif profile == "asr-whisper":
        checks = [
            _ctranslate2_cuda(),
            _import_module("faster_whisper"),
            _import_module("fastapi"),
            _import_module("uvicorn"),
        ]
    elif profile == "tts-chatterbox":
        checks = [
            _torch_cuda(),
            _import_module("chatterbox"),
            _import_module("chatterbox.mtl_tts"),
        ]
    else:
        print(f"unknown runtime profile: {profile}", file=sys.stderr)
        return 2

    result = {
        "profile": profile,
        "ok": all(check.get("ok") for check in checks),
        "checks": checks,
    }
    print(json.dumps(result, indent=2, default=str))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
