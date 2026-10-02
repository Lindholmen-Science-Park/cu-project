/*
 * Bird-eye overview map gestures (Google Maps-style).
 *
 * One finger / mouse: grab-the-world pan.
 * Two fingers: centroid pan + pinch zoom + twist rotate (with unlock thresholds).
 * Wheel / trackpad: zoom. Middle-mouse or Shift+LMB: yaw.
 *
 * Web sends pointer NDC for world-locked pan (the grab point stays under the
 * cursor). Analog ``touchLookDelta`` is only used for programmatic pans
 * (cluster-tap). Kit TouchLookHandler look signs stay grab-the-world for those.
 * Do not invert here (see player_input_controller).
 */
import type { NavTourStep } from '../cu/overlays/onboarding/navTour/navTourConstants';
import { pulseBirdEyeOverviewMotion } from './birdEyeOverviewMotionStore';
import { sendMessage } from './messaging';
import {
    sendWorldGrabEnd,
    sendWorldGrabMove,
    sendWorldGrabStart,
    setWorldGrabCursor,
    WORLD_GRAB_DRAG_THRESHOLD_PX,
} from './worldGrabGestures';

export const BIRD_EYE_ZOOM_MIN = 1.0;
export const BIRD_EYE_ZOOM_MAX = 4.0;
const ZOOM_MIN = BIRD_EYE_ZOOM_MIN;
const ZOOM_MAX = BIRD_EYE_ZOOM_MAX;

/** Shared with cluster-tap zoom so pinch / wheel / pan-speed stay in sync. */
let zoomLevel = ZOOM_MIN;

export function getBirdEyeZoomLevel(): number {
    return zoomLevel;
}

export function syncBirdEyeZoomLevel(level: number): number {
    zoomLevel = Math.max(ZOOM_MIN, Math.min(ZOOM_MAX, level));
    return zoomLevel;
}

/** Cluster-tap zoom drive — long enough to read as a push-in, not a cut. */
export const BIRD_EYE_CLUSTER_ZOOM_ANIM_MS = 1200;

let zoomAnimTimer: ReturnType<typeof setTimeout> | 0 = 0;
let zoomAnimGen = 0;

function smootherstep01(t: number): number {
    const x = Math.max(0, Math.min(1, t));
    return x * x * x * (x * (x * 6 - 15) + 10);
}

export function cancelBirdEyeZoomAnim(): void {
    zoomAnimGen += 1;
    if (zoomAnimTimer) {
        clearTimeout(zoomAnimTimer);
        zoomAnimTimer = 0;
    }
}

export type BirdEyeClusterFocusPanPx = { dx: number; dy: number };

/**
 * Ease bird-eye zoom (and optional grab-the-world pan) with spaced Kit snaps.
 * Gesture re-attach must not cancel this (pin updates rebind listeners).
 * Pinch / wheel still call {@link cancelBirdEyeZoomAnim}.
 *
 * ``panPx`` is the total pointer drag that would slide the cluster to the
 * stream-content center (``center - cluster``). Applied in the same eased
 * steps as zoom so the view drives in rather than dollies in one frame.
 */
export function animateBirdEyeZoomTo(
    targetLevel: number,
    durationMs: number = BIRD_EYE_CLUSTER_ZOOM_ANIM_MS,
    panPx?: BirdEyeClusterFocusPanPx,
): void {
    const to = Math.max(ZOOM_MIN, Math.min(ZOOM_MAX, targetLevel));
    const from = zoomLevel;
    const panDx = Number.isFinite(panPx?.dx) ? Number(panPx?.dx) : 0;
    const panDy = Number.isFinite(panPx?.dy) ? Number(panPx?.dy) : 0;
    const hasPan = Math.abs(panDx) > 1 || Math.abs(panDy) > 1;
    const hasZoom = Math.abs(to - from) >= 0.01;
    if (durationMs <= 0 || (!hasZoom && !hasPan)) {
        cancelBirdEyeZoomAnim();
        zoomLevel = to;
        sendMessage('birdEyeZoomLevel', { level: to });
        if (hasPan) {
            const speed = 1 / Math.max(from, ZOOM_MIN);
            sendMessage('touchLookDelta', { dx: panDx * speed, dy: panDy * speed });
        }
        pulseBirdEyeOverviewMotion();
        return;
    }
    cancelBirdEyeZoomAnim();
    const gen = zoomAnimGen;
    const steps = Math.max(10, Math.round(durationMs / 100));
    const stepMs = durationMs / steps;
    let i = 0;
    const tick = () => {
        if (gen !== zoomAnimGen) return;
        i += 1;
        const e0 = smootherstep01((i - 1) / steps);
        const e1 = smootherstep01(i / steps);
        const de = e1 - e0;
        const level = from + (to - from) * e1;
        zoomLevel = i >= steps ? to : level;
        if (hasZoom || i >= steps) {
            sendMessage('birdEyeZoomLevel', { level: zoomLevel });
        }
        if (hasPan && de !== 0) {
            const panSpeed = 1 / Math.max(from, ZOOM_MIN);
            sendMessage('touchLookDelta', { dx: panDx * de * panSpeed, dy: panDy * de * panSpeed });
        }
        pulseBirdEyeOverviewMotion();
        if (i < steps) {
            zoomAnimTimer = setTimeout(tick, stepMs);
        } else {
            zoomAnimTimer = 0;
        }
    };
    zoomAnimTimer = setTimeout(tick, stepMs);
}

const ZOOM_WHEEL_STEP = 0.12;
/** Mouse / Shift+LMB yaw at zoom 1. Scaled by ``1/zoom`` in ``sendYaw``. */
const ROTATE_DEG_PER_PX = 0.10;
const PINCH_ZOOM_UNLOCK_RATIO = 0.10;
const TWIST_UNLOCK_DEG = 12;

/** Narrower FOV at higher zoom makes the same yaw sweep more of the screen. */
function birdEyeYawZoomScale(level: number): number {
    return 1 / Math.max(level, ZOOM_MIN);
}
const PIN_OVERLAY_ROOT = '.ibox-overlay-root';

type Send = (eventType: string, payload: Record<string, unknown>) => void;
type Pt = { x: number; y: number; startX: number; startY: number };

export type BirdEyeMapGestureOptions = {
    video: HTMLVideoElement;
    sendCustomMessage: Send;
    onTap: (clientX: number, clientY: number) => void;
    vertexDragActive: boolean;
    activeFixedCamera: string | null;
    navTourStep?: NavTourStep | null;
    onNavTourLookDrag?: () => void;
    onNavTourLookEnd?: () => void;
    onNavTourMoveTap?: () => void;
};

const isTouchLike = (evt: PointerEvent) =>
    evt.pointerType === 'touch' || evt.pointerType === 'pen';

const hypot = (dx: number, dy: number) => Math.sqrt(dx * dx + dy * dy);

const centroidOf = (a: { x: number; y: number }, b: { x: number; y: number }) => ({
    x: (a.x + b.x) * 0.5,
    y: (a.y + b.y) * 0.5,
});

/** Screen CCW-positive (Y flipped). */
const angleBetweenRad = (a: { x: number; y: number }, b: { x: number; y: number }) =>
    Math.atan2(-(b.y - a.y), b.x - a.x);

const wrapAngle = (a: number) => {
    while (a > Math.PI) a -= 2 * Math.PI;
    while (a < -Math.PI) a += 2 * Math.PI;
    return a;
};

const isRotateMouseButton = (evt: PointerEvent) =>
    evt.pointerType === 'mouse'
    && (evt.button === 1 || (evt.button === 0 && evt.shiftKey));

/**
 * Attach bird-eye map listeners. Returns the effect cleanup.
 */
export function attachBirdEyeMapGestures(opts: BirdEyeMapGestureOptions): () => void {
    const {
        video,
        sendCustomMessage,
        onTap,
        vertexDragActive,
        activeFixedCamera,
        navTourStep = null,
        onNavTourLookDrag,
        onNavTourLookEnd,
        onNavTourMoveTap,
    } = opts;

    let activePointerId: number | null = null;
    let startX = 0;
    let startY = 0;
    let lastX = 0;
    let lastY = 0;
    let isDragging = false;
    let isRotateDrag = false;
    let worldGrabActive = false;

    const pinchPointers = new Map<number, Pt>();
    let twoFingerActive = false;
    let pinchStartDist = 1;
    let pinchStartLevel = 1;
    let twistLastAngleRad: number | null = null;
    let twistMoved = false;
    let lastCentroid: { x: number; y: number } | null = null;
    let pinchZoomUnlocked = false;
    let twistUnlocked = false;
    let twistAccumDeg = 0;

    const pulse = () => pulseBirdEyeOverviewMotion();

    const endWorldGrab = (coast?: boolean) => {
        if (!worldGrabActive) {
            setWorldGrabCursor(video, false);
            return;
        }
        worldGrabActive = false;
        setWorldGrabCursor(video, false);
        sendWorldGrabEnd(sendCustomMessage, coast);
        pulse();
    };

    const moveWorldGrab = (clientX: number, clientY: number) => {
        if (vertexDragActive || activeFixedCamera) return;
        if (navTourStep === 'move' || navTourStep === 'interact') return;
        if (navTourStep === 'look') onNavTourLookDrag?.();
        if (!worldGrabActive) {
            setWorldGrabCursor(video, true);
            sendWorldGrabStart(sendCustomMessage, video, clientX, clientY);
            worldGrabActive = true;
        } else {
            sendWorldGrabMove(sendCustomMessage, video, clientX, clientY);
        }
        pulse();
    };

    const sendSpecialDragDelta = (dx: number, dy: number) => {
        if (vertexDragActive) {
            sendCustomMessage('usdEdit.dragVertex', { dx, dy });
            return;
        }
        if (!activeFixedCamera?.startsWith('placed_cam_')) return;
        sendCustomMessage('placedCameraRotate', {
            cameraId: activeFixedCamera,
            deltaYaw: -dx * 0.15,
            deltaPitch: -dy * 0.15,
        });
    };

    const panOrGrab = (dx: number, dy: number, clientX: number, clientY: number) => {
        if (vertexDragActive || activeFixedCamera?.startsWith('placed_cam_')) {
            sendSpecialDragDelta(dx, dy);
            return;
        }
        moveWorldGrab(clientX, clientY);
    };

    const sendZoom = (level: number) => {
        cancelBirdEyeZoomAnim();
        const clamped = Math.max(ZOOM_MIN, Math.min(ZOOM_MAX, level));
        if (Math.abs(clamped - zoomLevel) < 0.01) return;
        zoomLevel = clamped;
        try {
            sendCustomMessage('birdEyeZoomLevel', { level: clamped });
            pulse();
        } catch { /* data channel may be down */ }
    };

    const sendYaw = (deltaDeg: number) => {
        if (!Number.isFinite(deltaDeg) || Math.abs(deltaDeg) < 0.05) return;
        const scaled = deltaDeg * birdEyeYawZoomScale(zoomLevel);
        if (!Number.isFinite(scaled) || Math.abs(scaled) < 1e-6) return;
        try {
            sendCustomMessage('birdEyeYawDelta', { deltaDeg: scaled });
            twistMoved = true;
            pulse();
        } catch { /* data channel may be down */ }
    };

    const twoFingerPts = () => Array.from(pinchPointers.values()).slice(0, 2);

    const beginTwoFinger = () => {
        if (activePointerId !== null) {
            try { video.releasePointerCapture(activePointerId); } catch { /* not captured */ }
            activePointerId = null;
            isDragging = false;
            isRotateDrag = false;
        }
        twoFingerActive = true;
        const pts = twoFingerPts();
        if (pts.length < 2) return;
        const dx = pts[0].x - pts[1].x;
        const dy = pts[0].y - pts[1].y;
        pinchStartDist = Math.max(1, Math.hypot(dx, dy));
        pinchStartLevel = zoomLevel;
        twistLastAngleRad = angleBetweenRad(pts[0], pts[1]);
        twistMoved = false;
        lastCentroid = centroidOf(pts[0], pts[1]);
        pinchZoomUnlocked = false;
        twistUnlocked = false;
        twistAccumDeg = 0;
        endWorldGrab(false);
        moveWorldGrab(lastCentroid.x, lastCentroid.y);
        pulse();
    };

    const tickTwoFinger = () => {
        const pts = twoFingerPts();
        if (pts.length < 2) return;
        const dx = pts[0].x - pts[1].x;
        const dy = pts[0].y - pts[1].y;
        const dist = Math.max(1, Math.hypot(dx, dy));
        const centroid = centroidOf(pts[0], pts[1]);
        if (lastCentroid) {
            panOrGrab(
                centroid.x - lastCentroid.x,
                centroid.y - lastCentroid.y,
                centroid.x,
                centroid.y,
            );
        }
        lastCentroid = centroid;

        const ratio = dist / pinchStartDist;
        if (!pinchZoomUnlocked) {
            if (Math.abs(ratio - 1) >= PINCH_ZOOM_UNLOCK_RATIO) {
                pinchZoomUnlocked = true;
                pinchStartDist = dist;
                pinchStartLevel = zoomLevel;
            }
        } else {
            sendZoom(pinchStartLevel * (dist / pinchStartDist));
        }

        const angle = angleBetweenRad(pts[0], pts[1]);
        if (twistLastAngleRad !== null) {
            const dRad = wrapAngle(angle - twistLastAngleRad);
            // CCW-positive dRad → negate so clockwise fingers rotate the map clockwise.
            const dDeg = -(dRad * 180) / Math.PI;
            if (!twistUnlocked) {
                twistAccumDeg += dDeg;
                if (Math.abs(twistAccumDeg) >= TWIST_UNLOCK_DEG) twistUnlocked = true;
            } else {
                sendYaw(dDeg);
            }
        }
        twistLastAngleRad = angle;
    };

    const continueAsOneFinger = (id: number, pt: Pt) => {
        pinchPointers.set(id, { ...pt, startX: pt.x, startY: pt.y });
        activePointerId = id;
        startX = lastX = pt.x;
        startY = lastY = pt.y;
        isDragging = true;
        isRotateDrag = false;
        endWorldGrab(false);
        moveWorldGrab(pt.x, pt.y);
    };

    const endTwoFinger = () => {
        if (twistMoved) {
            sendCustomMessage('birdEyeYawEnd', {});
        }
        twistMoved = false;
        lastCentroid = null;
        pinchZoomUnlocked = false;
        twistUnlocked = false;
        twistAccumDeg = 0;
        if (pinchPointers.size === 1) {
            const entry = pinchPointers.entries().next().value;
            if (entry) continueAsOneFinger(entry[0], entry[1]);
        } else {
            endWorldGrab();
        }
    };

    const trackPointer = (id: number, x: number, y: number, startX0: number, startY0: number) => {
        pinchPointers.set(id, { x, y, startX: startX0, startY: startY0 });
    };

    const onVideoPointerDown = (evt: PointerEvent) => {
        if (isRotateMouseButton(evt)) {
            if (activePointerId !== null) return;
            evt.preventDefault();
            activePointerId = evt.pointerId;
            startX = lastX = evt.clientX;
            startY = lastY = evt.clientY;
            isDragging = true;
            isRotateDrag = true;
            pulse();
            try { video.setPointerCapture(evt.pointerId); } catch { /* optional */ }
            return;
        }
        if (evt.button !== 0) return;

        if (isTouchLike(evt)) {
            evt.preventDefault();
            if (activePointerId !== null && !pinchPointers.has(activePointerId)) {
                trackPointer(activePointerId, lastX, lastY, startX, startY);
            }
            trackPointer(evt.pointerId, evt.clientX, evt.clientY, evt.clientX, evt.clientY);
            if (pinchPointers.size >= 2) beginTwoFinger();
            return;
        }

        if (activePointerId !== null) return;
        evt.preventDefault();
        activePointerId = evt.pointerId;
        startX = lastX = evt.clientX;
        startY = lastY = evt.clientY;
        isDragging = false;
        isRotateDrag = false;
        try { video.setPointerCapture(evt.pointerId); } catch { /* optional */ }
    };

    const onExtraFingerDown = (evt: PointerEvent) => {
        if (!isTouchLike(evt) || evt.button !== 0) return;
        if (pinchPointers.size < 1 || pinchPointers.has(evt.pointerId)) return;
        const target = evt.target;
        if (target instanceof Node && (video === target || video.contains(target))) return;
        const overlay = document.querySelector(PIN_OVERLAY_ROOT);
        if (!overlay || !(target instanceof Node) || !overlay.contains(target)) return;
        evt.preventDefault();
        evt.stopPropagation();
        trackPointer(evt.pointerId, evt.clientX, evt.clientY, evt.clientX, evt.clientY);
        if (pinchPointers.size >= 2) beginTwoFinger();
    };

    const onPendingTouchMove = (evt: PointerEvent): boolean => {
        if (
            twoFingerActive
            || pinchPointers.size !== 1
            || !pinchPointers.has(evt.pointerId)
            || activePointerId !== null
        ) {
            return false;
        }
        const pt = pinchPointers.get(evt.pointerId)!;
        pinchPointers.set(evt.pointerId, { ...pt, x: evt.clientX, y: evt.clientY });
        if (hypot(evt.clientX - pt.startX, evt.clientY - pt.startY) <= WORLD_GRAB_DRAG_THRESHOLD_PX) {
            return true;
        }
        activePointerId = evt.pointerId;
        startX = pt.startX;
        startY = pt.startY;
        lastX = pt.x;
        lastY = pt.y;
        isDragging = true;
        evt.preventDefault();
        moveWorldGrab(startX, startY);
        panOrGrab(evt.clientX - lastX, evt.clientY - lastY, evt.clientX, evt.clientY);
        lastX = evt.clientX;
        lastY = evt.clientY;
        return true;
    };

    const onPointerMove = (evt: PointerEvent) => {
        if (twoFingerActive && pinchPointers.has(evt.pointerId)) {
            const prev = pinchPointers.get(evt.pointerId)!;
            pinchPointers.set(evt.pointerId, { ...prev, x: evt.clientX, y: evt.clientY });
            if (pinchPointers.size >= 2) {
                tickTwoFinger();
                evt.preventDefault();
            }
            return;
        }
        if (onPendingTouchMove(evt)) return;
        if (evt.pointerId !== activePointerId) return;
        evt.preventDefault();

        const dx = evt.clientX - lastX;
        const dy = evt.clientY - lastY;
        lastX = evt.clientX;
        lastY = evt.clientY;
        const tracked = pinchPointers.get(evt.pointerId);
        if (tracked) {
            pinchPointers.set(evt.pointerId, { ...tracked, x: evt.clientX, y: evt.clientY });
        }

        if (isRotateDrag) {
            sendYaw(dx * ROTATE_DEG_PER_PX);
            return;
        }
        if (!isDragging) {
            if (hypot(evt.clientX - startX, evt.clientY - startY) <= WORLD_GRAB_DRAG_THRESHOLD_PX) return;
            isDragging = true;
            moveWorldGrab(startX, startY);
        }
        panOrGrab(dx, dy, evt.clientX, evt.clientY);
    };

    const onPointerUp = (evt: PointerEvent) => {
        const pendingPt = pinchPointers.get(evt.pointerId);
        const wasTracked = pinchPointers.delete(evt.pointerId);
        const endedTwoFinger = wasTracked && twoFingerActive;
        if (pinchPointers.size < 2) {
            twoFingerActive = false;
            twistLastAngleRad = null;
        }
        if (endedTwoFinger) {
            endTwoFinger();
            return;
        }
        if (wasTracked && !twoFingerActive && activePointerId === null && pendingPt) {
            if (hypot(evt.clientX - pendingPt.startX, evt.clientY - pendingPt.startY) <= WORLD_GRAB_DRAG_THRESHOLD_PX) {
                onTap(pendingPt.startX, pendingPt.startY);
            }
            return;
        }
        if (evt.pointerId !== activePointerId) return;
        const wasDragging = isDragging;
        const wasRotate = isRotateDrag;
        activePointerId = null;
        isDragging = false;
        isRotateDrag = false;
        try { video.releasePointerCapture(evt.pointerId); } catch { /* optional */ }

        if (wasRotate) {
            sendCustomMessage('birdEyeYawEnd', {});
            return;
        }
        if (navTourStep === 'move') {
            onNavTourMoveTap?.();
            return;
        }
        if (wasDragging) {
            if (!activeFixedCamera?.startsWith('placed_cam_') && !vertexDragActive) {
                endWorldGrab();
            }
            pulse();
            if (navTourStep === 'look') onNavTourLookEnd?.();
            return;
        }
        if (navTourStep === 'look') return;
        onTap(startX, startY);
    };

    const onPointerCancel = (evt: PointerEvent) => {
        pinchPointers.delete(evt.pointerId);
        if (pinchPointers.size < 2) {
            twoFingerActive = false;
            twistLastAngleRad = null;
            lastCentroid = null;
        }
        if (evt.pointerId !== activePointerId) return;
        activePointerId = null;
        isDragging = false;
        isRotateDrag = false;
        endWorldGrab(false);
        try { video.releasePointerCapture(evt.pointerId); } catch { /* optional */ }
    };

    const onWheel = (evt: WheelEvent) => {
        evt.preventDefault();
        const stepScale = evt.ctrlKey ? 0.4 : 1.0;
        const sign = evt.deltaY < 0 ? 1 : -1;
        sendZoom(zoomLevel + sign * ZOOM_WHEEL_STEP * stepScale);
    };

    video.addEventListener('pointerdown', onVideoPointerDown, { passive: false });
    window.addEventListener('pointerdown', onExtraFingerDown, { capture: true, passive: false });
    window.addEventListener('pointermove', onPointerMove, { capture: true, passive: false });
    window.addEventListener('pointerup', onPointerUp, { capture: true });
    window.addEventListener('pointercancel', onPointerCancel, { capture: true });
    video.addEventListener('wheel', onWheel, { passive: false });

    return () => {
        endWorldGrab(false);
        video.removeEventListener('pointerdown', onVideoPointerDown);
        window.removeEventListener('pointerdown', onExtraFingerDown, { capture: true });
        window.removeEventListener('pointermove', onPointerMove, { capture: true });
        window.removeEventListener('pointerup', onPointerUp, { capture: true });
        window.removeEventListener('pointercancel', onPointerCancel, { capture: true });
        video.removeEventListener('wheel', onWheel);
    };
}
