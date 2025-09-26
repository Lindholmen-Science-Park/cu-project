"""
Tests for Distance Culling Extension
"""

import unittest
from unittest.mock import Mock, patch
import asyncio

class TestDistanceCullingManager(unittest.TestCase):
    """Test cases for DistanceCullingManager"""
    
    def setUp(self):
        """Set up test fixtures"""
        from ..extension import DistanceCullingManager
        self.manager = DistanceCullingManager()
    
    def test_initialization(self):
        """Test manager initialization"""
        self.assertIsNone(self.manager.stage)
        self.assertEqual(len(self.manager.cullable_objects), 0)
        self.assertFalse(self.manager.is_running)
        self.assertEqual(self.manager.default_cull_distance, 100000.0)
    
    def test_set_cull_distance(self):
        """Test setting cull distance"""
        new_distance = 50000.0
        self.manager.set_cull_distance(new_distance)
        self.assertEqual(self.manager.default_cull_distance, new_distance)
    
    def test_get_culling_info(self):
        """Test getting culling information"""
        info = self.manager.get_culling_info()
        self.assertIn("default_cull_distance", info)
        self.assertIn("objects", info)
        self.assertEqual(info["default_cull_distance"], 100000.0)
        self.assertEqual(len(info["objects"]), 0)

class TestDistanceCullingExtension(unittest.TestCase):
    """Test cases for DistanceCullingExtension"""
    
    def setUp(self):
        """Set up test fixtures"""
        from ..extension import DistanceCullingExtension
        self.extension = DistanceCullingExtension()
    
    def test_extension_creation(self):
        """Test extension creation"""
        self.assertIsNotNone(self.extension)
        self.assertIsNone(getattr(self.extension, '_culling_manager', None))

if __name__ == '__main__':
    unittest.main()
