/**
 * Point-and-click / WASD / joystick share one Kit message.
 * `autoMove` is the point-and-click walker; WASD and joystick drive the CCT.
 */
import { sendMessage } from './messaging';
import type { ControlMode } from './types';

export function publishControlMode(mode: ControlMode): void {
    const movementMode = mode === 'joystick' ? 'mobileJoystick' : mode;
    try {
        sendMessage('navigationStateSet', {
            movementMode,
            navigationEnabled: true,
            drawPath: false,
            autoMove: mode === 'pointClick',
            routeId: 'player',
        });
    } catch {
        /* stream not ready */
    }
}
