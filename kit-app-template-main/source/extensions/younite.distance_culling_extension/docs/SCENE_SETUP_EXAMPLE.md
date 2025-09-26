# Scene Setup Example for Distance Culling Extension

This document shows how to configure your USD scene to use the Distance Culling Extension effectively.

## Dynamic Culling (Recommended)

The extension now works **dynamically** without hardcoded paths. It automatically detects and culls appropriate objects while intelligently excluding ground objects, cameras, lights, and other system objects.

## Example Scene Configuration

Here's how to modify your `main_scene.usda` file to configure distance culling:

```usda
#usda 1.0
(
    defaultPrim = "World"
    metersPerUnit = 0.01
    upAxis = "Y"
)

def Xform "World"
{
    # Scene-level culling configuration
    custom bool app:cull:enabled = true        # Enable/disable culling globally
    custom double app:cull:distance = 80000.0  # Default cull distance for all objects
    
    def "Player" (
        prepend references = @../Player/player.usda@
    )
    {
        # Player objects are automatically excluded from culling
        # No configuration needed - the extension automatically detects "player" in the name/path
        
        double3 xformOp:rotateXYZ = (0, -94.87598439868077, 0)
        double3 xformOp:scale = (1, 1, 1)
        double3 xformOp:translate = (-8554.033146148504, 1605.3071168763931, 3952.4868120776027)
        uniform token[] xformOpOrder = ["xformOp:translate", "xformOp:rotateXYZ", "xformOp:scale"]
        
        # ... camera definitions ...
    }

    def "ground_asset" (
        prepend references = @../Assets/ground_asset/ground_asset.usda@
    )
    {
        # Ground objects are automatically excluded from culling
        # No configuration needed - the extension automatically detects "ground" in the name
        
        double xformOp:rotateX:unitsResolve = 0
        float3 xformOp:rotateXYZ = (0, 0, 0)
        float3 xformOp:scale = (1, 1, 1)
        double3 xformOp:translate = (0, 0, 0)
        uniform token[] xformOpOrder = ["xformOp:translate", "xformOp:rotateXYZ", "xformOp:scale", "xformOp:rotateX:unitsResolve"]
    }

    def "Restaurant" (
        prepend references = @../Assets/Restaurant/Restaurant.usda@
    )
    {
        # Restaurant will be automatically culled (uses scene default distance)
        # Optional: Set custom cull distance for this specific object
        custom double app:cull:distance = 60000.0  # 60km cull distance
        
        double xformOp:rotateX:unitsResolve = 0
        float3 xformOp:rotateXYZ = (0, 0, 0)
        float3 xformOp:scale = (1, 1, 1)
        double3 xformOp:translate = (0, 0, 0)
        uniform token[] xformOpOrder = ["xformOp:translate", "xformOp:rotateXYZ", "xformOp:scale", "xformOp:rotateX:unitsResolve"]
    }

    def "Skandinavium" (
        prepend references = @../Assets/Skandinavium/Skandinavium.usda@
    )
    {
        # Stadium will be automatically culled (uses scene default distance)
        # Optional: Set custom cull distance for this specific object
        custom double app:cull:distance = 70000.0  # 70km cull distance
        
        double xformOp:rotateX:unitsResolve = 0
        float3 xformOp:rotateXYZ = (0, 0, 0)
        float3 xformOp:scale = (1, 1, 1)
        double3 xformOp:translate = (0, 0, 0)
        uniform token[] xformOpOrder = ["xformOp:translate", "xformOp:rotateXYZ", "xformOp:scale", "xformOp:rotateX:unitsResolve"]
    }

    def "Gothia_towers" (
        prepend references = @../Assets/Gothia_towers/Gothia_towers.usda@
    )
    {
        # Towers will be automatically culled (uses scene default distance)
        # No custom distance specified, will use scene default (80km)
        
        double xformOp:rotateX:unitsResolve = 0.0
        float3 xformOp:rotateXYZ = (0.0, 0.0, 0.0)
        float3 xformOp:scale = (1.0, 1.0, 1.0)
        double3 xformOp:translate = (0.0, 0.0, 0.0)
        uniform token[] xformOpOrder = ["xformOp:translate", "xformOp:rotateXYZ", "xformOp:scale", "xformOp:rotateX:unitsResolve"]
    }

    # Lighting objects are automatically excluded from culling
    def "lighting_2" (
        prepend payload = @../lighting/lighting_2.usda@
    )
    {
        # No configuration needed - the extension automatically detects "lighting" in the name/path
        
        float3 xformOp:rotateXYZ = (0, 0, 0)
        float3 xformOp:scale = (1, 1, 1)
        double3 xformOp:translate = (-839.1267700195312, -0.000540891895070672, -3696.77099609375)
        uniform token[] xformOpOrder = ["xformOp:translate", "xformOp:rotateXYZ", "xformOp:scale"]
    }
}
```

## Configuration Attributes

### Scene-Level Attributes

- `app:cull:enabled` - Enable/disable culling globally for the entire scene
  - `true` - Culling is enabled (default)
  - `false` - Culling is disabled for the entire scene
- `app:cull:distance` - Default cull distance for all objects in the scene (in world units)

### Object-Level Attributes

- `app:cull:enabled` - Explicitly enable/disable culling for this specific object
  - `true` - Object will be culled when beyond its cull distance
  - `false` - Object will never be culled (always visible)
- `app:cull:disabled` - Alternative way to disable culling for this specific object
  - `true` - Object will never be culled (always visible)
  - `false` - Object follows automatic culling rules
- `app:cull:distance` - Custom cull distance for this specific object (overrides scene default)

## Best Practices

### Objects That Should Be Culled

- **Large Buildings**: Restaurants, stadiums, towers
- **Distant Landmarks**: Monuments, large structures
- **Background Elements**: Mountains, distant cityscapes
- **Decorative Objects**: Large props, vehicles, furniture

### Objects That Should NOT Be Culled

- **Player/Camera**: Always keep player objects visible
- **Ground/Terrain**: Base terrain should always be visible
- **Lighting**: Lights should never be culled
- **UI Elements**: Any UI-related geometry
- **Small Props**: Objects that are always close to the player

### Distance Guidelines

- **Close Objects** (0-20km): Buildings, vehicles, characters
- **Medium Objects** (20-50km): Large buildings, landmarks
- **Far Objects** (50-100km): Distant cityscapes, mountains
- **Very Far Objects** (100km+): Background elements, skyboxes

## Performance Tuning

1. **Start Conservative**: Begin with larger cull distances and reduce as needed
2. **Test Different Distances**: Use the debug functions to test various distances
3. **Monitor Performance**: Check frame rates with and without culling
4. **Consider LOD Integration**: Use culling alongside LOD management for optimal performance

## Debug Commands

You can test your culling setup using these Python commands in the Kit console:

```python
# Get the culling manager
ext = omni.kit.app.get_app().get_extension("younite.distance_culling_extension")
culling_manager = ext.get_culling_manager()

# Check current culling info
info = culling_manager.get_culling_info()
print("Culling Info:", info)

# Force all objects visible (disable culling temporarily)
culling_manager.force_show_all_objects()

# Force all objects hidden (test culling)
culling_manager.force_hide_all_objects()

# Set custom cull distance
culling_manager.set_cull_distance(50000.0)  # 50km

# Set custom distance for specific object
culling_manager.set_object_cull_distance("/main_scene/city_block_01/Restaurant", 30000.0)
```
