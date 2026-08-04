"""Live transit overlay — modular package."""

from .service import TransitOverlayService
from .vasttrafik import vasttrafik_env_creds_ok

# Backward-compatible alias used by extension.py
_vasttrafik_env_creds_ok = vasttrafik_env_creds_ok

__all__ = [
    "TransitOverlayService",
    "vasttrafik_env_creds_ok",
    "_vasttrafik_env_creds_ok",
]
