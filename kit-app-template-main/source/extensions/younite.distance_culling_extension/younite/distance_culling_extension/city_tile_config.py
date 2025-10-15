"""
City Tile Configuration
Configuration settings for the city tile management system
"""

class CityTileConfig:
    """Configuration class for city tile management"""
    
    # Tile dimensions
    TILE_SIZE = 200.0  # 200m x 200m tiles
    
    # Loading distances (in meters)
    LOAD_DISTANCE = 400.0      # Load tiles within 400m of camera
    UNLOAD_DISTANCE = 600.0    # Unload tiles beyond 600m of camera
    PRELOAD_DISTANCE = 300.0   # Start preloading at this distance
    
    # Performance limits
    MAX_LOADED_TILES = 9       # Maximum 3x3 grid of loaded tiles
    MAX_LOADED_TILES_LOW_END = 4  # Maximum 2x2 grid for low-end systems
    
    # Update intervals (in seconds)
    TILE_UPDATE_INTERVAL = 1.0  # Check tile loading every second
    OBJECT_UPDATE_INTERVAL = 0.2  # Check object culling every 0.2 seconds
    
    # Memory management
    ENABLE_MEMORY_MANAGEMENT = True
    FORCE_UNLOAD_DISTANCE = 1000.0  # Force unload beyond this distance
    
    # Debug settings
    ENABLE_DEBUG_LOGGING = True
    LOG_TILE_LOADING = True
    LOG_TILE_UNLOADING = True
    
    @classmethod
    def get_load_distance_for_system(cls, is_low_end=False):
        """Get appropriate load distance based on system capabilities"""
        if is_low_end:
            return cls.LOAD_DISTANCE * 0.7  # Reduce distance for low-end systems
        return cls.LOAD_DISTANCE
    
    @classmethod
    def get_max_tiles_for_system(cls, is_low_end=False):
        """Get appropriate max tiles based on system capabilities"""
        if is_low_end:
            return cls.MAX_LOADED_TILES_LOW_END
        return cls.MAX_LOADED_TILES
    
    @classmethod
    def get_tile_grid_size(cls, max_tiles):
        """Calculate grid size from max tiles"""
        import math
        grid_size = int(math.sqrt(max_tiles))
        return grid_size, grid_size
