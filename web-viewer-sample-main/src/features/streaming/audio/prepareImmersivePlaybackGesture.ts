import { unlockSharedAudioContext } from './sharedAudioContext';
import {
    isDeviceOrientationSupported,
    requestOrientationPermission,
} from '../hooks/useDeviceOrientation';

/**
 * Call from a real pointer/click handler (pill tap, intro tap) — never from
 * a `useEffect` or `setTimeout`. Unlocks the shared AudioContext and, on
 * phones, asks for DeviceOrientation permission so those steps are done
 * *before* unmuted `play()`. Do not `await` this from the play path;
 * awaiting the iOS permission dialog drops the user-activation token.
 */
export function prepareImmersivePlaybackGesture(): void {
    void unlockSharedAudioContext();
    if (isDeviceOrientationSupported()) {
        void requestOrientationPermission();
    }
}
