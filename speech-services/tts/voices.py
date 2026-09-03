from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .engines import normalize_tts_engine
from .languages import normalize_tts_language


@dataclass(frozen=True)
class VoiceSpec:
    id: str
    language: str
    engine: str
    model_path: Path | None = None
    config_path: Path | None = None
    reference_audio_path: Path | None = None
    package_sha256: str | None = None

    def capability(self) -> dict[str, str]:
        payload = {
            "id": self.id,
            "language": self.language,
            "engine": self.engine,
        }
        if self.package_sha256:
            payload["package_sha256"] = self.package_sha256
        return payload


class VoiceCatalog:
    def __init__(self, voices: list[VoiceSpec], manifest_path: Path | None = None):
        self.voices = voices
        self.manifest_path = manifest_path

    @classmethod
    def load(cls, manifest_path: str | Path) -> VoiceCatalog:
        path = Path(manifest_path)
        if not path.exists():
            return cls([], path)

        payload = json.loads(path.read_text(encoding="utf-8"))
        raw_voices = payload.get("voices", payload) if isinstance(payload, dict) else payload
        if not isinstance(raw_voices, list):
            raise ValueError("voice manifest must contain a voices list")

        base_dir = path.parent
        voices = [_voice_from_manifest_item(item, base_dir) for item in raw_voices]
        return cls(voices, path)

    def for_engine(self, engine: str) -> list[VoiceSpec]:
        normalized_engine = normalize_tts_engine(engine)
        return [voice for voice in self.voices if voice.engine == normalized_engine]

    def with_voices(self, voices: list[VoiceSpec]) -> VoiceCatalog:
        existing_ids = {voice.id for voice in self.voices}
        merged = [*self.voices, *(voice for voice in voices if voice.id not in existing_ids)]
        return VoiceCatalog(merged, self.manifest_path)

    def capabilities(self) -> list[dict[str, str]]:
        return [voice.capability() for voice in self.voices]

    def resolve(self, engine: str, language: str, voice_id: str | None = None) -> VoiceSpec:
        normalized_engine = normalize_tts_engine(engine)
        normalized_language = normalize_tts_language(language)
        candidates = [
            voice
            for voice in self.voices
            if voice.engine == normalized_engine and voice.language == normalized_language
        ]
        if voice_id:
            candidates = [voice for voice in candidates if voice.id == voice_id]
        if not candidates:
            raise KeyError(voice_id or normalized_language)
        return candidates[0]


def _voice_from_manifest_item(item: Any, base_dir: Path) -> VoiceSpec:
    if not isinstance(item, dict):
        raise ValueError("voice manifest entries must be objects")
    return VoiceSpec(
        id=str(item["id"]).strip(),
        language=normalize_tts_language(str(item["language"])),
        engine=normalize_tts_engine(str(item["engine"])),
        model_path=_manifest_path(item.get("model_path"), base_dir),
        config_path=_manifest_path(item.get("config_path"), base_dir),
        reference_audio_path=_manifest_path(item.get("reference_audio_path"), base_dir),
        package_sha256=_optional_string(item.get("package_sha256")),
    )


def _manifest_path(value: Any, base_dir: Path) -> Path | None:
    if value is None or not str(value).strip():
        return None
    path = Path(str(value))
    if path.is_absolute():
        return path
    return base_dir / path


def _optional_string(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None
