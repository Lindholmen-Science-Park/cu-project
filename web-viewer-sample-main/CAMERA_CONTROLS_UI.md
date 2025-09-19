# Camera Controls UI

## Overview
This document describes the camera controls UI that has been added to the web viewer for switching between different camera views.

## Components

### CameraControls.tsx
A React component that provides a user interface for switching between different camera views.

**Features:**
- Two camera view options: First Person and Bird's Eye
- Visual icons for each camera type
- Active state indication
- Responsive design for mobile and desktop
- Hover effects and smooth transitions

**Props:**
- `currentCamera`: The currently active camera type
- `onCameraChange`: Callback function when camera selection changes
- `isVisible`: Controls whether the controls are shown

### CameraControls.css
Styling for the camera controls component with:
- Modern glass-morphism design
- NVIDIA green accent color (#76b900)
- Responsive layout
- Smooth animations and transitions

## Camera Types

1. **First Person** (👤)
   - USD Path: `/World/Player/first_person_camera`
   - Description: Player's first-person view camera

2. **Bird's Eye** (🦅)
   - USD Path: `/World/Player/bird_eye_camera`
   - Description: Top-down view camera positioned high above the scene

## Integration

The camera controls are integrated into the `StreamOnlyWindow` component and:
- Only appear when the stream is ready
- Are positioned in the top-left corner
- Maintain state of the currently selected camera
- Send real-time camera switch messages to the USD Viewer
- Handle and log camera switch responses

## Implementation Status

✅ **UI Complete**: Camera controls interface is fully implemented  
✅ **Functionality Complete**: Camera switching is now fully functional  
✅ **Extension Updated**: Existing messaging extension handles camera switching  
✅ **Messaging**: Web viewer sends messages to USD Viewer application  
✅ **Response Handling**: Camera switch responses are processed and logged  

### How It Works

1. **User Interaction**: User clicks a camera button in the web viewer
2. **Message Sending**: Web viewer sends a `cameraViewSwitchRequest` message via AppStreamer
3. **Extension Processing**: Omniverse Kit messaging extension receives and processes the message
4. **Camera Switching**: Extension switches the active viewport camera using viewport interface
5. **Response**: Extension sends back a `cameraViewSwitchResponse` with success/error status
6. **UI Feedback**: Web viewer logs the response for debugging

### Message Format

**Outgoing Message (Web → Kit):**
```javascript
{
  event_type: 'cameraViewSwitchRequest',
  payload: { 
    viewType: 'firstPerson' // or 'birdEye'
  }
}
```

**Incoming Response (Kit → Web):**
```javascript
{
  event_type: 'cameraViewSwitchResponse',
  payload: { 
    result: 'success', // or 'error'
    error: 'Error message if failed'
  }
}
```

## Usage

```tsx
<CameraControls
    currentCamera={currentCamera}
    onCameraChange={handleCameraChange}
    isVisible={streamReady}
/>
```
