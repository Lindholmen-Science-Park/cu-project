"""Resolve CMS API connection settings from Carb settings and repo-root ``.env``."""
from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Dict, Optional


SETTINGS_BASE_URL_KEY = "/exts/younite.cms_extension/cms_api_base_url"
SETTINGS_TIMEOUT_KEY = "/exts/younite.cms_extension/cms_api_timeout_sec"
SETTINGS_SKIP_SESSION_MOUNT_KEY = "/exts/younite.cms_extension/skipSessionMount"
ENV_BASE_URL_KEY = "CMS_API_BASE_URL"
ENV_TIMEOUT_KEY = "CMS_API_TIMEOUT_SEC"


def skip_cms_session_mount(settings=None) -> bool:
    """True when CMS session trees (CmsPlacements / pick colliders) must not be authored."""
    try:
        if settings is None:
            import carb

            settings = carb.settings.get_settings()
        return bool(settings.get(SETTINGS_SKIP_SESSION_MOUNT_KEY))
    except Exception:
        return False


@dataclass(frozen=True)
class CmsApiSettings:
    base_url: str
    timeout_sec: float
    enabled: bool


def repo_dotenv_assignment(key: str) -> Optional[str]:
    """Return the uncommented repo-root ``.env`` value for ``key``.

    ``None`` — no ``.env`` file (caller may fall back to ``os.environ``).
    ``""`` — ``.env`` exists but the key is missing, commented, or empty.
    """
    env_path = _find_repo_dotenv()
    if not env_path:
        return None
    values = _active_dotenv_assignments(env_path)
    if key not in values:
        return ""
    return str(values.get(key) or "").strip()


def _find_repo_dotenv() -> Optional[str]:
    """Locate repo-root ``.env`` (sibling of ``kit-app-template-main``)."""
    current = os.path.dirname(os.path.abspath(__file__))
    for _ in range(10):
        if os.path.isdir(os.path.join(current, "kit-app-template-main")):
            candidate = os.path.join(current, ".env")
            if os.path.isfile(candidate):
                return candidate
        parent = os.path.dirname(current)
        if parent == current:
            break
        current = parent
    return None


def _active_dotenv_assignments(env_path: str) -> Dict[str, str]:
    """Parse uncommented ``KEY=value`` rows. ``#`` comments and blanks are ignored."""
    values: Dict[str, str] = {}
    try:
        with open(env_path, encoding="utf-8-sig") as handle:
            for raw in handle:
                line = raw.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, _, val = line.partition("=")
                key = key.strip()
                if not key or key.startswith("#"):
                    continue
                values[key] = val.strip().strip('"').strip("'")
    except OSError as exc:
        print(f"[cms] WARNING: could not read {env_path}: {exc}")
    return values


def _base_url_from_dotenv() -> Optional[str]:
    """Return active ``CMS_API_BASE_URL`` from ``.env``, or ``None`` if the file is missing.

    When ``.env`` exists, a missing / commented / empty key disables CMS and clears a
    leftover process or Windows value so launchers cannot keep fetching after comment-out.
    """
    env_path = _find_repo_dotenv()
    if not env_path:
        return None
    values = _active_dotenv_assignments(env_path)
    raw = str(values.get(ENV_BASE_URL_KEY) or "").strip()
    if raw:
        os.environ[ENV_BASE_URL_KEY] = raw
        timeout = str(values.get(ENV_TIMEOUT_KEY) or "").strip()
        if timeout:
            os.environ[ENV_TIMEOUT_KEY] = timeout
        return raw
    os.environ.pop(ENV_BASE_URL_KEY, None)
    return ""


def resolve_cms_api_settings(settings=None) -> CmsApiSettings:
    """Return CMS API settings. ``enabled`` is false when base URL is unset."""
    base_url = ""
    timeout_sec = 30.0

    try:
        if settings:
            base_url = str(settings.get(SETTINGS_BASE_URL_KEY) or "").strip()
            raw_timeout = settings.get(SETTINGS_TIMEOUT_KEY)
            if raw_timeout is not None:
                timeout_sec = float(raw_timeout)
    except Exception:
        pass

    if not base_url:
        dotenv_url = _base_url_from_dotenv()
        if dotenv_url is not None:
            base_url = dotenv_url
        else:
            base_url = str(os.getenv(ENV_BASE_URL_KEY) or "").strip()

    raw_env_timeout = str(os.getenv(ENV_TIMEOUT_KEY) or "").strip()
    if raw_env_timeout:
        try:
            timeout_sec = float(raw_env_timeout)
        except (TypeError, ValueError):
            pass

    if timeout_sec <= 0:
        timeout_sec = 30.0

    base_url = base_url.rstrip("/")
    return CmsApiSettings(
        base_url=base_url,
        timeout_sec=timeout_sec,
        enabled=bool(base_url),
    )
