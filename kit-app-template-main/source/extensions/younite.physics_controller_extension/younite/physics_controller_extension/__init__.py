"""
Younite Physics Controller Extension
Modular physics controller for first-person movement
"""

from .extension import PhysicsControllerExtension
from .physics_api import get_physics_api

__all__ = ["PhysicsControllerExtension", "get_physics_api"]
