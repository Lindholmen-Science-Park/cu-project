# LOD Management Extension

This extension provides automatic Level of Detail (LOD) switching for USD objects based on camera distance. It's designed to improve performance by showing high-detail models when the camera is close and lower-detail models when the camera is far away.

## Features

- **Automatic LOD Switching**: Automatically switches between LOD0 (high detail), LOD1 (medium detail), and LOD2 (low detail) based on camera distance
- **Configurable Distance Thresholds**: Customizable distance thresholds for each LOD level
- **Real-time Updates**: Continuously monitors camera position and updates LOD levels as needed
- **Multi-object Support**: Can manage LOD for multiple objects in the scene
- **Performance Optimized**: Uses efficient distance calculations and async updates

## How It Works

The extension:

1. **Monitors Camera Position**: Tracks the position of the active camera (first-person or bird's eye)
2. **Calculates Distances**: Computes the distance between the camera and each LOD-enabled object
3. **Switches LOD Levels**: Automatically switches to the appropriate LOD level based on distance thresholds:
   - **LOD0** (High Detail): Distance ≤ 1000 units
   - **LOD1** (Medium Detail): Distance 1000-3000 units  
   - **LOD2** (Low Detail): Distance > 3000 units

## Configuration

### Default Distance Thresholds

```python
lod_distances = {
    "LOD0": 1000.0,  # High detail - closest
    "LOD1": 3000.0,  # Medium detail
    "LOD2": 10000.0  # Low detail - farthest
}
```

### Customizing Thresholds

You can customize the distance thresholds by accessing the LOD manager:

```python
# Get the extension instance
ext = omni.kit.app.get_app().get_extension("younite.lod_management_extension")
lod_manager = ext.get_lod_manager()

# Set custom distances
lod_manager.set_lod_distances(500.0, 1500.0, 5000.0)
```

## Supported Objects

Currently supports objects with LOD variant sets. The extension automatically detects and manages:

- **Restaurant Objects**: Located in city blocks (e.g., `/main_scene/city_block_01/Restaurant`) with LOD0, LOD1, and LOD2 variants

## Integration

The extension integrates with the existing movement system and automatically starts when the USD viewer is active. It works with both first-person and bird's eye camera views.

## Performance

- **Update Frequency**: 10 Hz (0.1 second intervals)
- **Efficient Calculations**: Uses optimized distance calculations
- **Async Updates**: Non-blocking LOD switching
- **Memory Efficient**: Minimal memory footprint

## Troubleshooting

### LOD Not Switching

1. Ensure the object has LOD variant sets defined
2. Check that the camera is properly detected
3. Verify the object path is correct in the scene

### Performance Issues

1. Adjust the update frequency by modifying `update_interval`
2. Increase distance thresholds to reduce switching frequency
3. Check for multiple LOD objects causing excessive updates

## API Reference

### LODManager Class

#### Methods

- `initialize()`: Initialize the LOD manager
- `start_lod_updates()`: Start the LOD update loop
- `stop_lod_updates()`: Stop the LOD update loop
- `set_lod_distances(lod0, lod1, lod2)`: Set custom distance thresholds
- `get_current_lod_info()`: Get current LOD state information

#### Properties

- `lod_distances`: Dictionary of distance thresholds
- `update_interval`: Update frequency in seconds
- `is_running`: Whether the update loop is active

## Example Usage

```python
# Access the LOD manager
ext = omni.kit.app.get_app().get_extension("younite.lod_management_extension")
lod_manager = ext.get_lod_manager()

# Get current LOD information
lod_info = lod_manager.get_current_lod_info()
print(f"Current LOD states: {lod_info}")

# Set custom distance thresholds
lod_manager.set_lod_distances(800.0, 2000.0, 6000.0)
```

## Requirements

- Omniverse Kit
- USD Python bindings
- Objects with LOD variant sets
- Active camera in the scene
