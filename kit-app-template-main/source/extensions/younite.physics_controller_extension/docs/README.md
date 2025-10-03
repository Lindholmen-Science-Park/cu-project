# Younite Physics Controller Extension

Modular physics controller for first-person movement using USD Physics.

## Features

- USD Physics integration for realistic physics simulation
- First-person movement with gravity and collision detection
- Clean API interface for other extensions
- Modular architecture for easy maintenance

## Usage

This extension provides a physics API that can be used by other extensions:

```python
from younite.physics_controller_extension import get_physics_api

physics_api = get_physics_api()
if physics_api.is_initialized():
    physics_api.apply_movement(direction, speed)
    physics_api.apply_jump()
    physics_api.update_physics()
```

## Dependencies

- omni.usd
- omni.kit.viewport.utility
