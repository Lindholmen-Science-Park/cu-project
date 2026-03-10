"""
Stage core: stage loading, stage management, readiness state, and init timing.
"""

from .extension import StageCoreExtension
from .services.core_services.geo_coordinate_service import get_geo_coordinate_service

__all__ = ["StageCoreExtension", "get_geo_coordinate_service"]

