/*
 * SPDX-FileCopyrightText: Copyright (c) 2024 NVIDIA CORPORATION & AFFILIATES. All rights reserved.
 * SPDX-License-Identifier: LicenseRef-NvidiaProprietary
 *
 * NVIDIA CORPORATION, its affiliates and licensors retain all intellectual
 * property and proprietary rights in and to this material, related
 * documentation and any modifications thereto. Any use, reproduction,
 * disclosure or distribution of this material and related documentation
 * without an express license agreement from NVIDIA CORPORATION or
 * its affiliates is strictly prohibited.
 */

import React, { useEffect, useRef, useState } from 'react';
import { AppStreamer } from '@nvidia/omniverse-webrtc-streaming-library';

interface MovementState {
  forward: boolean;
  backward: boolean;
  left: boolean;
  right: boolean;
  up: boolean;
  down: boolean;
  rotateLeft: boolean;
  rotateRight: boolean;
  speed?: number;
}

interface MovementControlsProps {
  isActive: boolean;
  onMovement?: (movement: MovementState) => void;
  onMouseLook?: (deltaX: number, deltaY: number) => void;
}

const MovementControls: React.FC<MovementControlsProps> = ({
  isActive,
  onMovement,
  onMouseLook
}) => {
  
  const [keys, setKeys] = useState<MovementState>({
    forward: false,
    backward: false,
    left: false,
    right: false,
    up: false,
    down: false,
    rotateLeft: false,
    rotateRight: false
  });

  const [isMouseDown, setIsMouseDown] = useState(false);
  const [previousMousePosition, setPreviousMousePosition] = useState({ x: 0, y: 0 });
  const animationIdRef = useRef<number | null>(null);
  const keysRef = useRef<MovementState>(keys);

  // Update ref when keys change
  useEffect(() => {
    keysRef.current = keys;
  }, [keys]);

  // Handle keyboard events
  useEffect(() => {
    if (!isActive) return;

    const handleKeyDown = (event: KeyboardEvent) => {
      const key = event.key.toLowerCase();

      // Prevent default for movement keys
      if (['w', 'a', 's', 'd', ' ', 'q', 'e'].includes(key)) {
        event.preventDefault();
      }

      setKeys(prevKeys => {
        const newKeys = { ...prevKeys };

        switch (key) {
          case 'w':
            newKeys.forward = true;
            break;
          case 's':
            newKeys.backward = true;
            break;
          case 'a':
            newKeys.left = true;
            break;
          case 'd':
            newKeys.right = true;
            break;
          case ' ':
            newKeys.up = true;
            break;
          case 'shift':
            newKeys.down = true;
            break;
          case 'q':
            newKeys.rotateLeft = true;
            break;
          case 'e':
            newKeys.rotateRight = true;
            break;
        }

        return newKeys;
      });
    };

    const handleKeyUp = (event: KeyboardEvent) => {
      const key = event.key.toLowerCase();
      
      setKeys(prevKeys => {
        const newKeys = { ...prevKeys };
        
        switch (key) {
          case 'w':
            newKeys.forward = false;
            break;
          case 's':
            newKeys.backward = false;
            break;
          case 'a':
            newKeys.left = false;
            break;
          case 'd':
            newKeys.right = false;
            break;
          case ' ':
            newKeys.up = false;
            break;
          case 'shift':
            newKeys.down = false;
            break;
          case 'q':
            newKeys.rotateLeft = false;
            break;
          case 'e':
            newKeys.rotateRight = false;
            break;
        }
        
        return newKeys;
      });
    };

    window.addEventListener('keydown', handleKeyDown);
    window.addEventListener('keyup', handleKeyUp);

    return () => {
      window.removeEventListener('keydown', handleKeyDown);
      window.removeEventListener('keyup', handleKeyUp);
    };
  }, [isActive]);

  // Mouse look functionality disabled - only WASD movement
  // useEffect(() => {
  //   // Mouse look code removed to prevent cursor capture
  // }, []);

  // Animation loop for movement
  useEffect(() => {
    if (!isActive) return;

    const animate = () => {
      const currentKeys = keysRef.current;
      
      // Check if any movement key is pressed
      const isMoving = Object.values(currentKeys).some(key => key);
      
      if (isMoving && onMovement) {
        onMovement({
          ...currentKeys,
          speed: 0.1 // Base movement speed
        });
      }

      animationIdRef.current = requestAnimationFrame(animate);
    };

    animationIdRef.current = requestAnimationFrame(animate);

    return () => {
      if (animationIdRef.current) {
        cancelAnimationFrame(animationIdRef.current);
      }
    };
  }, [isActive, onMovement]);

  // Send movement commands to the streaming application
  useEffect(() => {
    if (!isActive) return;

    const sendMovementCommand = (movement: MovementState) => {
      try {
        // Send movement command to the streaming application
        const message = {
          event_type: 'movement',
          payload: {
            forward: movement.forward,
            backward: movement.backward,
            left: movement.left,
            right: movement.right,
            up: movement.up,
            down: movement.down,
            speed: movement.speed || 0.1
          }
        };

        // Use AppStreamer to send the message
        if (window.AppStreamer && typeof (window.AppStreamer as any).sendMessage === 'function') {
          (window.AppStreamer as any).sendMessage(JSON.stringify(message));
        } else {
          console.warn('AppStreamer not available for movement commands');
        }
      } catch (error) {
        console.warn('Failed to send movement command:', error);
      }
    };

    // Send movement commands when keys change
    const isMoving = Object.values(keys).some(key => key);
    if (isMoving) {
      sendMovementCommand(keys);
    }
  }, [keys, isActive]);

  // This component doesn't render anything visible
  return null;
};

export default MovementControls;
