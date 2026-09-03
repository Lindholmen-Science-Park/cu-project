from __future__ import annotations

import shutil
import subprocess
import wave
from pathlib import Path
from typing import Any

from .cache import normalize_tts_format


def ffmpeg_available() -> bool:
    return shutil.which("ffmpeg") is not None


def ffprobe_available() -> bool:
    return shutil.which("ffprobe") is not None


def write_wav(path: str | Path, samples: Any, sample_rate: int) -> None:
    output_path = Path(path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    array = _to_audio_array(samples)
    try:
        import soundfile as sf

        sf.write(str(output_path), array, sample_rate)
    except ImportError:
        _write_wav_with_stdlib(output_path, array, sample_rate)


def convert_wav(wav_path: str | Path, output_path: str | Path, audio_format: str) -> None:
    source = Path(wav_path)
    destination = Path(output_path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    normalized_format = normalize_tts_format(audio_format)
    if normalized_format == "wav":
        source.replace(destination)
        return

    if not ffmpeg_available():
        raise RuntimeError("ffmpeg is required for ogg_opus TTS output")

    result = subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-hide_banner",
            "-loglevel",
            "error",
            "-i",
            str(source),
            "-c:a",
            "libopus",
            "-b:a",
            "48k",
            str(destination),
        ],
        check=False,
        capture_output=True,
        text=True,
        timeout=60,
    )
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or "ffmpeg TTS conversion failed")


def probe_duration_ms(path: str | Path) -> int | None:
    audio_path = Path(path)
    if audio_path.suffix.lower() == ".wav":
        try:
            with wave.open(str(audio_path), "rb") as wav_file:
                return round(wav_file.getnframes() / wav_file.getframerate() * 1000)
        except (OSError, wave.Error, ZeroDivisionError):
            return None

    if not ffprobe_available():
        return None
    try:
        result = subprocess.run(
            [
                "ffprobe",
                "-v",
                "error",
                "-show_entries",
                "format=duration",
                "-of",
                "default=noprint_wrappers=1:nokey=1",
                str(audio_path),
            ],
            check=False,
            capture_output=True,
            text=True,
            timeout=10,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    if result.returncode != 0:
        return None
    try:
        return round(float(result.stdout.strip()) * 1000)
    except ValueError:
        return None


def _to_audio_array(samples: Any) -> Any:
    if hasattr(samples, "detach"):
        samples = samples.detach().cpu().numpy()
    elif hasattr(samples, "cpu") and hasattr(samples.cpu(), "numpy"):
        samples = samples.cpu().numpy()
    try:
        import numpy as np

        array = np.asarray(samples)
        return np.squeeze(array)
    except ImportError:
        return samples


def _write_wav_with_stdlib(path: Path, samples: Any, sample_rate: int) -> None:
    import numpy as np

    array = np.asarray(samples)
    array = np.squeeze(array)
    if array.dtype.kind == "f":
        array = np.clip(array, -1.0, 1.0)
        array = (array * 32767).astype(np.int16)
    else:
        array = array.astype(np.int16)

    with wave.open(str(path), "wb") as wav_file:
        wav_file.setnchannels(1 if array.ndim == 1 else array.shape[1])
        wav_file.setsampwidth(2)
        wav_file.setframerate(sample_rate)
        wav_file.writeframes(array.tobytes())
