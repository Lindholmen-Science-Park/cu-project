"""Resolve CMS API connection settings from Carb settings and environment."""
from __future__ import annotations

import os
from dataclasses import dataclass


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
