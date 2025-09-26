# Distance Culling Extension

This extension provides automatic object culling based on camera distance to improve performance by hiding objects that are too far away to be seen. It's designed to work alongside the LOD Management Extension for optimal performance.

## Features

- **Automatic Object Culling**: Automatically hides objects when they are beyond a specified distance from the camera
- **Configurable Cull Distance**: Customizable distance thresholds for each object or globally
- **Real-time Updates**: Continuously monitors camera position and updates object visibility as needed
- **Multi-object Support**: Can manage culling for multiple objects in the scene
- **Performance Optimized**: Uses efficient distance calculations and async updates
- **Scene-level Configuration**: Objects can be configured with custom cull distances via USD attributes

## How It Works

The extension:

1. **Monitors Camera Position**: Tracks the position of the active camera (first-person or bird's eye)
2. **Calculates Distances**: Computes the distance between the camera and each cullable object
3. **Updates Visibility**: Automatically hides/shows objects based on distance thresholds:
   - **Visible**: Distance ≤ cull distance
   - **Hidden**: Distance > cull distance

## Configuration

### Default Cull Distance

```python
default_cull_distance = 100000.0  # 100km default
```

### Object-specific Configuration

Objects can be configured with custom cull distances using USD attributes:

```usda
# Set custom cull distance for an object
def "MyObject" (
    app:cull:distance = 50000.0  # 50km cull distance
    app:cull:enabled = true      # Enable culling for this object
)
{
    # Object definition...
}
```

### Runtime Configuration

You can customize the cull distance at runtime:

```python
# Get the extension instance
ext = omni.kit.app.get_app().get_extension("younite.distance_culling_extension")
culling_manager = ext.get_culling_manager()

# Set global cull distance
culling_manager.set_cull_distance(75000.0)

# Set cull distance for specific object (now in city blocks)
culling_manager.set_object_cull_distance("/main_scene/city_block_01/Restaurant", 60000.0)
```

## Supported Objects

The extension automatically manages culling for:

- **Auto-detected Objects**: Automatically detects and culls buildings, props, and large objects
- **Explicitly Enabled Objects**: Any object with `app:cull:enabled = true` attribute
- **Scene-level Control**: Global culling can be enabled/disabled at the scene level

### Automatic Detection Rules

The extension automatically culls objects that are:
- **Geometry Objects**: Meshes, Xforms, and PointInstancers that represent buildings, props, or large objects
- **Not System Objects**: Excludes cameras, lights, materials, and shaders
- **Not Ground Objects**: Excludes objects with names/paths containing: ground, terrain, floor, base, player, camera, light, lighting, ui, hud, sky, skybox, environment
- **Not Deep Hierarchy**: Excludes objects deeper than 4 levels in the hierarchy (likely detailed sub-objects)

## Performance Benefits

- **Reduced Rendering Load**: Hides distant objects that would otherwise consume rendering resources
- **Improved Frame Rates**: Especially beneficial in large open worlds
- **Memory Efficiency**: Reduces GPU memory usage for distant geometry
- **Scalable**: Works well with varying scene sizes and complexity

## Integration with LOD System

This extension works alongside the LOD Management Extension:

1. **LOD Extension**: Switches between different detail levels based on distance
2. **Culling Extension**: Completely hides objects beyond maximum useful distance
3. **Combined Effect**: Optimal performance with smooth transitions

## Debugging

The extension provides debugging utilities:

```python
# Force all objects to be visible (disable culling)
culling_manager.force_show_all_objects()

# Force all objects to be hidden (test culling)
culling_manager.force_hide_all_objects()

# Get current culling information
info = culling_manager.get_culling_info()
print(f"Default cull distance: {info['default_cull_distance']}")
for obj_path, obj_info in info['objects'].items():
    print(f"{obj_path}: visible={obj_info['is_visible']}, cull_distance={obj_info['cull_distance']}")
```

## Scene Setup

To enable culling for objects in your scene:

1. **Add Cull Attributes**: Set `app:cull:enabled = true` on objects you want to cull
2. **Set Custom Distances**: Optionally set `app:cull:distance` for object-specific thresholds
3. **Test and Tune**: Adjust distances based on your scene's scale and performance needs

## Example Scene Configuration

```usda
def "main_scene" (
    app:cull:distance = 80000.0  # Scene-level default
)
{
    def "Restaurant" (
        app:cull:enabled = true
        app:cull:distance = 60000.0  # Custom distance for restaurant
    )
    {
        # Restaurant geometry...
    }
    
    def "Gothia_towers" (
        app:cull:enabled = true
        # Uses scene default distance
    )
    {
        # Tower geometry...
    }
}
```
