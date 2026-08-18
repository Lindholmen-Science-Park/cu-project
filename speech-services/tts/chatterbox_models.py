from __future__ import annotations

from pathlib import Path

_T3_MODEL_FILES = {
    "v2": "t3_mtl23ls_v2.safetensors",
    "v3": "t3_mtl23ls_v3.safetensors",
}

CHATTERBOX_BASE_MODEL_FILES = (
    "ve.pt",
    "s3gen.pt",
    "grapheme_mtl_merged_expanded_v1.json",
    "conds.pt",
    "Cangjie5_TC.json",
)


def required_chatterbox_model_files(t3_model: str) -> tuple[str, ...]:
    t3_filename = _T3_MODEL_FILES.get(t3_model, t3_model)
    if not t3_filename.endswith(".safetensors"):
        supported = ", ".join(sorted(_T3_MODEL_FILES))
        raise ValueError(
            f"Unsupported Chatterbox T3 model {t3_model!r}; expected {supported} or a .safetensors filename."
        )
    return ("ve.pt", t3_filename, *CHATTERBOX_BASE_MODEL_FILES[1:])


def missing_chatterbox_model_files(model_dir: str | Path, t3_model: str) -> list[str]:
    root = Path(model_dir).expanduser()
    return [
        filename
        for filename in required_chatterbox_model_files(t3_model)
        if not (root / filename).is_file() or (root / filename).stat().st_size <= 0
    ]


def validate_chatterbox_model_dir(model_dir: str | Path, t3_model: str) -> Path:
    root = Path(model_dir).expanduser().resolve()
    missing = missing_chatterbox_model_files(root, t3_model)
    if missing:
        names = ", ".join(missing)
        raise FileNotFoundError(f"Chatterbox model directory {root} is incomplete; missing or empty: {names}")
    return root
