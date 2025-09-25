"""
Unit tests for LOD Management Extension
"""

import unittest
import asyncio
from unittest.mock import Mock, patch, MagicMock
import sys
import os

# Add the extension path to sys.path for testing
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..'))

from extension import LODManager, LODManagementExtension

class TestLODManager(unittest.TestCase):
    """Test cases for LODManager class"""
    
    def setUp(self):
        """Set up test fixtures"""
        self.lod_manager = LODManager()
        
    def test_initialization(self):
        """Test LOD manager initialization"""
        # Mock the USD context and stage
        with patch('omni.usd.get_context') as mock_context:
            mock_stage = Mock()
            mock_context.return_value.get_stage.return_value = mock_stage
            
            # Mock camera finding
            with patch.object(self.lod_manager, '_find_camera') as mock_find_camera:
                mock_camera = Mock()
                mock_find_camera.return_value = mock_camera
                
                result = self.lod_manager.initialize()
                self.assertTrue(result)
                self.assertEqual(self.lod_manager.stage, mock_stage)
                self.assertEqual(self.lod_manager.camera_prim, mock_camera)
    
    def test_lod_distance_determination(self):
        """Test LOD level determination based on distance"""
        # Test LOD0 (high detail)
        lod = self.lod_manager._determine_lod_level(500.0)
        self.assertEqual(lod, "LOD0")
        
        # Test LOD1 (medium detail)
        lod = self.lod_manager._determine_lod_level(2000.0)
        self.assertEqual(lod, "LOD1")
        
        # Test LOD2 (low detail)
        lod = self.lod_manager._determine_lod_level(5000.0)
        self.assertEqual(lod, "LOD2")
        
        # Test edge cases
        lod = self.lod_manager._determine_lod_level(1000.0)  # Exactly LOD0 threshold
        self.assertEqual(lod, "LOD0")
        
        lod = self.lod_manager._determine_lod_level(3000.0)  # Exactly LOD1 threshold
        self.assertEqual(lod, "LOD1")
    
    def test_custom_lod_distances(self):
        """Test setting custom LOD distances"""
        # Set custom distances
        self.lod_manager.set_lod_distances(800.0, 2000.0, 5000.0)
        
        # Verify distances were set
        expected_distances = {
            "LOD0": 800.0,
            "LOD1": 2000.0,
            "LOD2": 5000.0
        }
        self.assertEqual(self.lod_manager.lod_distances, expected_distances)
        
        # Test LOD determination with new distances
        lod = self.lod_manager._determine_lod_level(900.0)
        self.assertEqual(lod, "LOD0")
        
        lod = self.lod_manager._determine_lod_level(1500.0)
        self.assertEqual(lod, "LOD1")
        
        lod = self.lod_manager._determine_lod_level(3000.0)
        self.assertEqual(lod, "LOD2")
    
    def test_lod_info_retrieval(self):
        """Test getting current LOD information"""
        # Mock some LOD objects
        mock_prim = Mock()
        mock_variant_set = Mock()
        
        self.lod_manager.lod_objects = {
            "/test/object1": {
                "prim": mock_prim,
                "current_lod": "LOD1",
                "variant_set": mock_variant_set
            },
            "/test/object2": {
                "prim": mock_prim,
                "current_lod": "LOD0",
                "variant_set": mock_variant_set
            }
        }
        
        info = self.lod_manager.get_current_lod_info()
        
        expected_info = {
            "/test/object1": {
                "current_lod": "LOD1",
                "available_lods": ["LOD0", "LOD1", "LOD2"]
            },
            "/test/object2": {
                "current_lod": "LOD0",
                "available_lods": ["LOD0", "LOD1", "LOD2"]
            }
        }
        
        self.assertEqual(info, expected_info)

class TestLODManagementExtension(unittest.TestCase):
    """Test cases for LODManagementExtension class"""
    
    def setUp(self):
        """Set up test fixtures"""
        self.extension = LODManagementExtension()
        
    def test_extension_initialization(self):
        """Test extension initialization"""
        # Mock the LOD manager
        with patch.object(self.extension, '_lod_manager') as mock_lod_manager:
            mock_lod_manager.initialize.return_value = True
            
            # Mock ext_id
            self.extension.on_startup("test_ext_id")
            
            # Verify initialization was called
            mock_lod_manager.initialize.assert_called_once()
            mock_lod_manager.start_lod_updates.assert_called_once()
    
    def test_extension_shutdown(self):
        """Test extension shutdown"""
        # Mock the LOD manager
        with patch.object(self.extension, '_lod_manager') as mock_lod_manager:
            self.extension.on_shutdown()
            
            # Verify shutdown was called
            mock_lod_manager.stop_lod_updates.assert_called_once()
    
    def test_get_lod_manager(self):
        """Test getting LOD manager instance"""
        mock_lod_manager = Mock()
        self.extension._lod_manager = mock_lod_manager
        
        result = self.extension.get_lod_manager()
        self.assertEqual(result, mock_lod_manager)

if __name__ == '__main__':
    # Run the tests
    unittest.main()
