# Movement System

This folder contains the movement control system for the web viewer application.

## Files

- `movementControls.ts` - TypeScript implementation of WASD movement controls
- `movementSystem.usda` - USD definition for the movement system
- `README.md` - This documentation file

## Features

### Keyboard Controls
- **W** - Move forward
- **S** - Move backward  
- **A** - Strafe left
- **D** - Strafe right
- **Space** - Move up (jump)
- **Shift** - Move down (crouch)
- **Ctrl** - Sprint (if enabled)

### Mouse Controls
- **Left Click + Drag** - Look around (mouse look)
- **Right Click** - Context menu (disabled to prevent interference)

### Configuration Options
- Movement speed
- Mouse sensitivity
- Sprint multiplier
- Mouse look enable/disable
- Sprint enable/disable

## Usage

The movement controller is designed to be integrated with the web viewer application. It provides callbacks for movement and mouse look events that can be connected to your 3D scene camera.

## Integration

To integrate with the web viewer:

1. Import the MovementController
2. Initialize it with your desired configuration
3. Set up callbacks to handle movement and mouse look events
4. Connect the callbacks to your 3D scene camera or player object

## Example Integration

```typescript
import MovementController from './movementControls';

const movementController = new MovementController({
  speed: 0.1,
  mouseSensitivity: 0.002,
  enableMouseLook: true,
  enableSprint: true,
  sprintMultiplier: 2.0
});

// Set up movement callback
movementController.setMovementCallback((movement) => {
  // Handle movement in your 3D scene
  console.log('Movement:', movement);
});

// Set up mouse look callback
movementController.setMouseLookCallback((deltaX, deltaY) => {
  // Handle mouse look in your 3D scene
  console.log('Mouse look:', deltaX, deltaY);
});

// Initialize the controller
movementController.initialize();
```
