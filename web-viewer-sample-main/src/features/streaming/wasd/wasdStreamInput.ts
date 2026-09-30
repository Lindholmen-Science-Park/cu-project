/**
 * Dev WASD on the stream: keyboard focus, pointer lock, and FPS look deltas.
 *
 * The stream runs with `cursor: 'free'`, so the WebRTC client never locks the
 * pointer itself. WASD look locks `#remote-video` here and sends `movementX/Y`
 * as `wasdLookDelta`. Grab-the-world gestures stay off for this mode (`wasdLookEnabled`).
 */
import { useEffect } from 'react';
import { sendMessage } from '../messaging';

export const REMOTE_VIDEO_ID = 'remote-video';

type Lockable = HTMLVideoElement & {
    requestPointerLock?: (options?: { unadjustedMovement?: boolean }) => Promise<void> | void;
};

export function remoteVideo(): Lockable | null {
    return document.getElementById(REMOTE_VIDEO_ID) as Lockable | null;
}

/**
 * Call from the control-mode click so the browser still has user activation.
 *
 * Raw movement (`unadjustedMovement`) is required: Chrome on Windows otherwise
 * reports its cursor re-centering as screen-sized `movementX/Y` spikes on fast moves.
 */
export function requestWasdPointerLock(): void {
    const video = remoteVideo();
    if (!video?.requestPointerLock) return;
    if (document.pointerLockElement === video) return;
    const lockPlain = () => {
        try {
            void Promise.resolve(video.requestPointerLock?.()).catch(() => {});
        } catch { /* no lock */ }
    };
    try {
        void Promise.resolve(video.requestPointerLock({ unadjustedMovement: true })).catch(lockPlain);
    } catch {
        lockPlain();
    }
}

export function releaseWasdPointerLock(): void {
    const video = remoteVideo();
    if (video && document.pointerLockElement === video) {
        document.exitPointerLock();
    }
}

/**
 * Focus the stream for WASD / fly keys. While `wasd` is on, lock the pointer
 * on press and forward movement to Kit.
 */
export function useWasdStreamInput(streamReady: boolean, wasd: boolean, flyKeys: boolean): void {
    useEffect(() => {
        if (!streamReady || (!wasd && !flyKeys)) return;
        const video = remoteVideo();
        if (!video) return;

        video.tabIndex = 0;
        video.focus();
        const refocus = (e: FocusEvent) => {
            // Tab/Shift+Tab sets relatedTarget — do not steal focus back to the stream.
            if (e.relatedTarget) return;
            requestAnimationFrame(() => video.focus());
        };
        video.addEventListener('blur', refocus);

        if (!wasd) {
            return () => video.removeEventListener('blur', refocus);
        }

        let pendingDx = 0;
        let pendingDy = 0;
        let lookRaf = 0;
        const flushLook = () => {
            lookRaf = 0;
            if (pendingDx === 0 && pendingDy === 0) return;
            const dx = pendingDx;
            const dy = pendingDy;
            pendingDx = 0;
            pendingDy = 0;
            try { sendMessage('wasdLookDelta', { dx, dy }); } catch { /* stream not ready */ }
        };
        const onMouseMove = (e: MouseEvent) => {
            if (document.pointerLockElement !== video) return;
            if (!e.movementX && !e.movementY) return;
            pendingDx += e.movementX;
            pendingDy += e.movementY;
            if (!lookRaf) lookRaf = window.requestAnimationFrame(flushLook);
        };
        const onPointerDown = () => requestWasdPointerLock();

        video.addEventListener('pointerdown', onPointerDown);
        document.addEventListener('mousemove', onMouseMove);
        return () => {
            video.removeEventListener('blur', refocus);
            video.removeEventListener('pointerdown', onPointerDown);
            document.removeEventListener('mousemove', onMouseMove);
            if (lookRaf) window.cancelAnimationFrame(lookRaf);
            releaseWasdPointerLock();
        };
    }, [streamReady, wasd, flyKeys]);
}
