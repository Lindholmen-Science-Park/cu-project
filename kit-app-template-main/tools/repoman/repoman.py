# SPDX-FileCopyrightText: Copyright (c) 2019-2024 NVIDIA CORPORATION & AFFILIATES. All rights reserved.
# SPDX-License-Identifier: MIT
#

import contextlib
import io
import json
import os
import sys
import warnings
from pathlib import Path

import packmanapi
from repoman_bootstrapper import repoman_bootstrap

REPO_ROOT = os.path.join(os.path.dirname(os.path.normpath(__file__)), "../..")
REPO_DEPS_FILE = Path(REPO_ROOT) / "tools/deps/repo-deps.packman.xml"
OPT_DEPS_FILE = Path(REPO_ROOT) / "tools/deps/repo-deps-nv.packman.xml"
REPO_CACHE_FILE = os.path.join(REPO_ROOT, "repo-cache.json")


def bootstrap():
    """
    Bootstrap all omni.repo modules.

    Pull with packman from repo.packman.xml and add them all to python sys.path to enable importing.
    """
    with contextlib.redirect_stdout(io.StringIO()):
        for file in [REPO_DEPS_FILE, OPT_DEPS_FILE]:
            if file.is_file():
                deps = packmanapi.pull(file.as_posix())

                for dep_path in deps.values():
                    if dep_path not in sys.path:
                        sys.path.append(dep_path)


def _preseed_kit_tools_deps_with_pip():
    """Install repo_kit_tools Python deps with pip before uv can run.

    repo_man 2.9+ uses uv, which writes Windows PE trampolines AV/EDR often
    locks (os error -2147024786). pip uses a different wrapper. If the
    packman target already has charset_normalizer, uv later no-ops.
    """
    if os.name != "nt":
        return

    req = None
    for path in sys.path:
        root = Path(path)
        if (root / "omni" / "repo" / "kit_tools" / "__init__.py").is_file() and (root / "requirements.txt").is_file():
            req = root / "requirements.txt"
            break
    if req is None:
        return

    try:
        from omni.repo.man.deps import packman_host_arch_vendor_dir_path
    except ImportError:
        return

    target = packman_host_arch_vendor_dir_path("repo_kit_tools", req)
    if target is None or (target / "charset_normalizer").is_dir():
        return

    import subprocess

    target.mkdir(parents=True, exist_ok=True)
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "pip",
            "install",
            "--no-input",
            f"--target={target}",
            f"--requirement={req}",
            "--require-hashes",
            "--no-deps",
            "--disable-pip-version-check",
        ],
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        sys.stderr.write(
            "pip preseed of repo_kit_tools deps failed; uv may hit the Windows AV trampoline error.\n"
        )
        if result.stderr:
            sys.stderr.write(result.stderr)


if __name__ == "__main__":
    repoman_bootstrap()
    bootstrap()

    with warnings.catch_warnings(record=True):
        # Ignore repo_changelog missing warnings associated with
        # repo_kit_tools. repo_kit_tools will warn if changelog is missing
        # but we do not use changelog functionality in kit-app-template.
        warnings.filterwarnings("ignore", message=r".*repo_changelog.*")
        import omni.repo.man

        _preseed_kit_tools_deps_with_pip()
        omni.repo.man.main(REPO_ROOT)
