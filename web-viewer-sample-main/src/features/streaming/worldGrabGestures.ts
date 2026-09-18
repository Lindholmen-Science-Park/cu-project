import { clientPointToStreamNdc } from './overlays/overlayUtils';

type Send = (eventType: string, payload: Record<string, unknown>) => void;

/** Ignore sub-threshold motion so taps stay picks / overlay chrome. */
export const WORLD_GRAB_DRAG_THRESHOLD_PX = 8;

export function setWorldGrabCursor(video: HTMLVideoElement, active: boolean): void {
    if (active) {
        video.dataset.worldGrab = 'true';
        return;
    }
    try {
        delete video.dataset.worldGrab;
    } catch {
        /* dataset may be frozen */
    }
}

export function sendWorldGrabStart(
    send: Send,
    video: HTMLVideoElement,
    clientX: number,
    clientY: number,
): boolean {
    const ndc = clientPointToStreamNdc(video, clientX, clientY);
    if (!ndc) return false;
    send('worldGrabStart', ndc);
    return true;
}

export function sendWorldGrabMove(
    send: Send,
    video: HTMLVideoElement,
    clientX: number,
    clientY: number,
): boolean {
    const ndc = clientPointToStreamNdc(video, clientX, clientY);
    if (!ndc) return false;
    send('worldGrabMove', ndc);
    return true;
}

export function sendWorldGrabEnd(send: Send, coast?: boolean): void {
    const reduced =
        typeof window !== 'undefined'
        && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    send('worldGrabEnd', { coast: coast ?? !reduced });
}
