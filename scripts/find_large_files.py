#!/usr/bin/env python3
"""List project source files whose line count exceeds a threshold.

Skips build/cache/vendor dirs, binaries, and large data formats (JSON, USDA, MDL, …).

Usage (from repo root or scripts/):
    python scripts/find_large_files.py
    python scripts/find_large_files.py 1000
    python scripts/find_large_files.py -1000
"""

from __future__ import annotations

import os
import re
import sys
from pathlib import Path

SKIP_DIR_NAMES = frozenset(
    {
        ".git",
        ".cursor",
        "node_modules",
        "dist",
        "dist-ssr",
        "__pycache__",
        "extscache",
        ".venv",
        "venv",
        "logs",
        "nucleus",
    }
)

SKIP_DIR_PREFIXES = ("_build", "_tmp_", "_repo", "_testoutput")

SKIP_EXTENSIONS = frozenset(
    {
        ".json",
        ".usda",
        ".mdl",
        ".png",
        ".jpg",
        ".jpeg",
        ".gif",
        ".webp",
        ".ico",
        ".bmp",
        ".tif",
        ".tiff",
        ".usdc",
        ".usdz",
        ".wav",
        ".mp3",
        ".mp4",
        ".webm",
        ".ogg",
        ".zip",
        ".gz",
        ".7z",
        ".rar",
        ".exe",
        ".dll",
        ".pyd",
        ".so",
        ".dylib",
        ".bin",
        ".pak",
        ".woff",
        ".woff2",
        ".ttf",
        ".otf",
        ".eot",
        ".pdf",
        ".etli",
        ".dxf",
        ".pem",
        ".log",
        ".lock",
    }
)

DEFAULT_MIN_LINES = 1000


def repo_root() -> Path:
    return Path(__file__).resolve().parent.parent


def parse_min_lines(argv: list[str]) -> int:
    """First argument may be ``1000`` or ``-1000`` (minimum line threshold)."""
    if not argv:
        return DEFAULT_MIN_LINES
    raw = argv[0].strip()
    if not re.fullmatch(r"-?\d+", raw):
        print(f"error: expected line threshold (e.g. 1000), got {raw!r}", file=sys.stderr)
        raise SystemExit(2)
    return max(1, abs(int(raw)))


def should_skip_dir(path: Path) -> bool:
    for part in path.parts:
        if part in SKIP_DIR_NAMES:
            return True
        if any(part.startswith(prefix) for prefix in SKIP_DIR_PREFIXES):
            return True
    return False


def should_skip_file(path: Path) -> bool:
    if path.suffix.lower() in SKIP_EXTENSIONS:
        return True
    try:
        with path.open("rb") as handle:
            chunk = handle.read(8192)
    except OSError:
        return True
    return b"\0" in chunk


def count_lines(path: Path) -> int:
    count = 0
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            count += chunk.count(b"\n")
    return count


def find_large_files(root: Path, min_lines: int) -> list[tuple[int, Path]]:
    hits: list[tuple[int, Path]] = []
    for dirpath, dirnames, filenames in os.walk(root):
        current = Path(dirpath)
        if should_skip_dir(current):
            dirnames.clear()
            continue
        dirnames[:] = [
            name
            for name in dirnames
            if name not in SKIP_DIR_NAMES
            and not any(name.startswith(prefix) for prefix in SKIP_DIR_PREFIXES)
        ]
        for name in filenames:
            path = current / name
            if should_skip_file(path):
                continue
            try:
                lines = count_lines(path)
            except OSError as exc:
                print(f"warning: could not read {path}: {exc}", file=sys.stderr)
                continue
            if lines >= min_lines:
                hits.append((lines, path))
    hits.sort(key=lambda item: (-item[0], str(item[1]).lower()))
    return hits


def main() -> int:
    min_lines = parse_min_lines(sys.argv[1:])
    root = repo_root()

    hits = find_large_files(root, min_lines)
    rel_root = repo_root()

    print(f"Scan: {root}")
    print(f"Threshold: >= {min_lines} lines")
    print(f"Skipped extensions: {', '.join(sorted(SKIP_EXTENSIONS))}")
    print()

    if not hits:
        print(f"No matching files ({min_lines}+ lines).")
        return 0

    total_lines = 0
    for lines, path in hits:
        try:
            display = path.relative_to(rel_root).as_posix()
        except ValueError:
            display = path.as_posix()
        print(f"{lines:>7} lines  {display}")
        total_lines += lines

    print()
    print(
        f"Summary: {len(hits)} file(s), "
        f"{total_lines:,} lines total, "
        f"largest {hits[0][0]:,} lines"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
