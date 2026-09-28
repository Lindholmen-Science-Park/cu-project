#!/usr/bin/env python3
"""Ensure find_data_dir discovers packaged /opt/goteverse/app/source/data.

The unpatched worker paths.py already contains
``(probe / "source" / "data").is_dir()`` behind a
``probe.name == "kit-app-template-main"`` check, so that substring is not a
valid "already patched" marker. The packaged layout lives under ``app/``,
whose name is ``app``, not ``kit-app-template-main``.
"""
from pathlib import Path
import re

NEW_FN = """def find_data_dir(start: Optional[Path] = None) -> Optional[Path]:
    \"\"\"Return ``source/data`` if discoverable (dev tree or packaged ``app/`` layout).\"\"\"
    try:
        probe = (start or Path(__file__).resolve())
        for _ in range(16):
            if probe.is_file():
                probe = probe.parent
            # Packaged worker: /opt/goteverse/app/source/data (exts live under app/exts/)
            if (probe / "source" / "data").is_dir():
                return (probe / "source" / "data").resolve()
            if probe.name.lower() == "source" and (probe / "data").is_dir():
                return (probe / "data").resolve()
            if probe.name.lower() == "kit-app-template-main" and (probe / "source" / "data").is_dir():
                return (probe / "source" / "data").resolve()
            if probe.parent == probe:
                break
            probe = probe.parent
    except Exception:
        pass
    return None"""

SEARCH_ROOTS = [
    Path("/opt/goteverse/app/exts"),
    Path("/opt/goteverse/app/_build"),
    Path("/opt/goteverse/app/source/extensions"),
]


def _already_patched(text: str) -> bool:
    return "Packaged worker:" in text


def _patch_file(path: Path) -> str:
    text = path.read_text(encoding="utf-8")
    if _already_patched(text):
        status = f"already patched {path}"
    else:
        replaced, n = re.subn(
            r"def find_data_dir\(start: Optional\[Path\] = None\) -> Optional\[Path\]:.*?return None",
            NEW_FN,
            text,
            count=1,
            flags=re.S,
        )
        if n != 1:
            raise SystemExit(f"{path}: find_data_dir shape unexpected; manual AMI fix required")
        path.write_text(replaced, encoding="utf-8")
        status = f"patched {path}"
    for stale in path.parent.glob("__pycache__/paths*.pyc"):
        stale.unlink(missing_ok=True)
    return status


def _discover() -> list[Path]:
    found: list[Path] = []
    seen: set[Path] = set()
    for root in SEARCH_ROOTS:
        if not root.is_dir():
            continue
        for path in root.rglob("config_loader/paths.py"):
            resolved = path.resolve()
            if resolved in seen:
                continue
            seen.add(resolved)
            found.append(resolved)
    default = Path(
        "/opt/goteverse/app/exts/younite.interactions_extension/"
        "younite/interactions_extension/services/kit_services/config_loader/paths.py"
    )
    if default.is_file():
        resolved = default.resolve()
        if resolved not in seen:
            found.insert(0, resolved)
    return found


def main() -> None:
    paths = _discover()
    if not paths:
        raise SystemExit("paths.py missing under /opt/goteverse/app")
    for path in paths:
        print(_patch_file(path))


if __name__ == "__main__":
    main()
