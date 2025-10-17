"""
Distance Culling Extension
Culls distant objects based on camera distance for performance optimization
"""

from .extension import DistanceCullingExtension
from .optimized_culling_manager import OptimizedDistanceCullingManager

__all__ = ["DistanceCullingExtension", "OptimizedDistanceCullingManager"]
