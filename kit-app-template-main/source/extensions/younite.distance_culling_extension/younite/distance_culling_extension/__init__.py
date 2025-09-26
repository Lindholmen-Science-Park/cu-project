"""
Distance Culling Extension
Culls distant objects based on camera distance for performance optimization
"""

from .extension import DistanceCullingExtension, DistanceCullingManager

__all__ = ["DistanceCullingExtension", "DistanceCullingManager"]
