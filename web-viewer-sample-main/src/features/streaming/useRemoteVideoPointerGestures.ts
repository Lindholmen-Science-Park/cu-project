/*
 * SPDX-FileCopyrightText: Copyright (c) 2024 NVIDIA CORPORATION & AFFILIATES. All rights reserved.
 * SPDX-License-Identifier: LicenseRef-NvidiaProprietary
 */
import { useEffect } from 'react';
import type { NavTourStep } from '../cu/overlays/onboarding/navTour/navTourConstants';
import { pulseBirdEyeOverviewMotion } from './birdEyeOverviewMotionStore';
import { clientPointToNdc, computeVideoContentRect } from './overlays/overlayUtils';
import { dispatchStreamPickAtNdc } from './streamPickAtNdc';
import {
    TOUCH_LOOK_ZONE_SPEED_DEFAULTS,
    touchLookZoneSpeedFromClientY,
    type TouchLookZoneSpeeds,
} from './touchLookZoneSpeed';

export interface RemoteVideoPointerGesturesParams {
    streamReady: boolean;
    isViewer: boolean;
    sendCustomMessage: (eventType: string, payload: any) => void;
    nextClickPlacesMarker: boolean;
    nextClickPlacesIncident: boolean;
    nextClickPlacesCamera: boolean;
    incidentSizePreset: '1x1' | '2x2' | '2x1';
    incidentShape: 'cube' | 'cone' | 'torus';
    onMarkerClickConsumed?: () => void;
    onIncidentClickConsumed?: () => void;
    onCameraClickConsumed?: () => void;
    pointClickEnabled: boolean;
    osmNavigateActive: boolean;
    osmRouteOverlayActive: boolean;
    isBirdEye: boolean;
    birdEyeRouteActive: boolean;
    activeFixedCamera: string | null;
    invertTouchLook: boolean;
    /** Session-only first-person swipe look speed per screen band. Bird-eye uses its own sliders. */
    touchLookZoneSpeeds?: TouchLookZoneSpeeds;
    usdEditIntent: string | null;
    copyLocationCoordinatesIntent?: string | null;
    vertexDragActive: boolean;
    /** When true, detach stream drag-look so immersive overlays own pointer gestures. */
    immersiveMediaOverlayOpen?: boolean;
    /** Dev accessible pointer — keyboard cursor replaces touch/mouse on the stream. */
    pointerGesturesDisabled?: boolean;
    /** Guided nav tour — gates pick vs look per step. */
    navTourStep?: NavTourStep | null;
    onNavTourLookDrag?: () => void;
    onNavTourLookEnd?: () => void;
    /** Idle first-person point-and-click — hold then swipe up/down to nudge on NavMesh. */
    positionAdjustEnabled?: boolean;
    /** Localized hint while position-adjust mode is active (WCAG status). */
    positionAdjustHint?: string;
}

/**
 * Pointer gestures on `#remote-video`: tap → pick, drag → touch look / USD vertex drag /
 * bird-eye pinch-zoom + twist + wheel zoom.
 */
export function useRemoteVideoPointerGestures(p: RemoteVideoPointerGesturesParams): void {
    const {
        streamReady,
        isViewer,
        sendCustomMessage,
        nextClickPlacesMarker,
        nextClickPlacesIncident,
        nextClickPlacesCamera,
        incidentSizePreset,
        incidentShape,
        onMarkerClickConsumed,
        onIncidentClickConsumed,
        onCameraClickConsumed,
        pointClickEnabled,
        osmNavigateActive,
        osmRouteOverlayActive,
        isBirdEye,
        birdEyeRouteActive,
        activeFixedCamera,
        invertTouchLook,
        touchLookZoneSpeeds = TOUCH_LOOK_ZONE_SPEED_DEFAULTS,
        usdEditIntent,
        copyLocationCoordinatesIntent = null,
        vertexDragActive,
        immersiveMediaOverlayOpen = false,
        pointerGesturesDisabled = false,
        navTourStep,
        onNavTourLookDrag,
        onNavTourLookEnd,
        positionAdjustEnabled = false,
        positionAdjustHint = '',
    } = p;

    const pulseBirdEyeMotion = () => {
        if (isBirdEye) pulseBirdEyeOverviewMotion();
    };

    useEffect(() => {
        if (!streamReady || isViewer || immersiveMediaOverlayOpen || pointerGesturesDisabled) return;

        const video = document.getElementById('remote-video') as HTMLVideoElement | null;
        if (!video) return;

        const DRAG_THRESHOLD_PX = 8;
        const POSITION_ADJUST_HOLD_MS = 450;
        /** World metres per vertical pointer pixel (swipe up = forward). */
        const NUDGE_M_PER_PX = 0.0055;
        const ZOOM_MIN = 1.0;
        const ZOOM_MAX = 4.0;
        const ZOOM_WHEEL_STEP = 0.12;
        // Tuned default: half of legacy 0.4°/px (runtime tune via birdEyeYawSpeedTune).
        const ROTATE_DEG_PER_PX = 0.2;
        /** Ignore pinch-zoom until scale changes enough (Google Maps rotation/zoom lock). */
        const PINCH_ZOOM_UNLOCK_RATIO = 0.10;
        /** Ignore two-finger twist until the pair has rotated this far. */
        const TWIST_UNLOCK_DEG = 12;
        let activePointerId: number | null = null;
        let startX = 0;
        let startY = 0;
        let lastX = 0;
        let lastY = 0;
        /** FP look band from pointer-down Y (top fastest, bottom slowest). */
        let lookZoneSpeed = 1;
        let isDragging = false;
        let isRotateDrag = false;
        let holdTimer: ReturnType<typeof setTimeout> | null = null;
        let isPositionAdjustMode = false;
        let adjustHintEl: HTMLDivElement | null = null;

        const pinchPointers = new Map<number, { x: number; y: number; startX: number; startY: number }>();
        let pinchActive = false;
        let pinchStartDist = 0;
        let pinchStartLevel = 1.0;
        let zoomLevel = 1.0;
        let twistLastAngleRad: number | null = null;
        let twistActiveInPinch = false;
        let pinchLastCentroid: { x: number; y: number } | null = null;
        let pinchZoomUnlocked = false;
        let twistUnlocked = false;
        let twistAccumDeg = 0;

        const clearHoldTimer = () => {
            if (holdTimer !== null) {
                clearTimeout(holdTimer);
                holdTimer = null;
            }
        };

        const hidePositionAdjustHint = () => {
            if (adjustHintEl) adjustHintEl.hidden = true;
            try { delete video.dataset.positionAdjust; } catch {}
        };

        const showPositionAdjustHint = () => {
            if (!positionAdjustHint) return;
            if (!adjustHintEl) {
                adjustHintEl = document.createElement('div');
                adjustHintEl.className = 'cu-pill-btn stream-position-adjust-hint';
                adjustHintEl.setAttribute('role', 'status');
                adjustHintEl.setAttribute('aria-live', 'polite');
                video.parentElement?.appendChild(adjustHintEl);
            }
            adjustHintEl.textContent = positionAdjustHint;
            adjustHintEl.hidden = false;
            video.dataset.positionAdjust = 'true';
            try { navigator.vibrate?.(12); } catch {}
        };

        const exitPositionAdjustMode = () => {
            if (!isPositionAdjustMode) return;
            isPositionAdjustMode = false;
            hidePositionAdjustHint();
        };

        const enterPositionAdjustMode = () => {
            if (isPositionAdjustMode) return;
            isPositionAdjustMode = true;
            showPositionAdjustHint();
        };

        const sendPositionNudge = (dy: number) => {
            if (!Number.isFinite(dy) || Math.abs(dy) < 0.25) return;
            try {
                sendCustomMessage('playerPositionNudge', { deltaCm: -dy * NUDGE_M_PER_PX });
            } catch (error) {
                console.warn('Failed to send position nudge:', error);
            }
        };

        const maybeStartHoldTimer = () => {
            clearHoldTimer();
            if (!positionAdjustEnabled || navTourStep) return;
            holdTimer = setTimeout(() => {
                holdTimer = null;
                if (activePointerId === null || isDragging || isRotateDrag || pinchActive) return;
                const moved = Math.hypot(lastX - startX, lastY - startY);
                if (moved <= DRAG_THRESHOLD_PX) {
                    enterPositionAdjustMode();
                }
            }, POSITION_ADJUST_HOLD_MS);
        };

        const twoFingerCentroid = (
            a: { x: number; y: number },
            b: { x: number; y: number },
        ) => ({ x: (a.x + b.x) * 0.5, y: (a.y + b.y) * 0.5 });

        const beginPinchGesture = () => {
            clearHoldTimer();
            exitPositionAdjustMode();
            if (activePointerId !== null) {
                try { video.releasePointerCapture(activePointerId); } catch {}
                // Do not send touchLookEnd here — that arms pan coast under the pinch.
                activePointerId = null;
                isDragging = false;
                isRotateDrag = false;
            }
            pinchActive = true;
            const pts = Array.from(pinchPointers.values()).slice(0, 2);
            const dx = pts[0].x - pts[1].x;
            const dy = pts[0].y - pts[1].y;
            pinchStartDist = Math.max(1, Math.hypot(dx, dy));
            pinchStartLevel = zoomLevel;
            twistLastAngleRad = angleBetweenRad(pts[0], pts[1]);
            twistActiveInPinch = false;
            pinchLastCentroid = twoFingerCentroid(pts[0], pts[1]);
            pinchZoomUnlocked = false;
            twistUnlocked = false;
            twistAccumDeg = 0;
            pulseBirdEyeMotion();
        };

        const sendPanDelta = (dx: number, dy: number) => {
            if (vertexDragActive) {
                sendCustomMessage('usdEdit.dragVertex', { dx, dy });
                return;
            }

            // Bird-eye is always grab-the-world (independent of FP invert toggle)
            // and slower when zoomed in so a finger still drags about one screen-pixel
            // of map per pixel of motion.
            const lookSpeed = isBirdEye ? 1 / Math.max(zoomLevel, ZOOM_MIN) : lookZoneSpeed;
            const panInvert = isBirdEye ? true : invertTouchLook;
            const sx = (panInvert ? -dx : dx) * lookSpeed;
            const sy = (panInvert ? -dy : dy) * lookSpeed;

            if (activeFixedCamera && activeFixedCamera.startsWith('placed_cam_')) {
                sendCustomMessage('placedCameraRotate', { cameraId: activeFixedCamera, deltaYaw: -sx * 0.15, deltaPitch: -sy * 0.15 });
                return;
            }

            if (activeFixedCamera) return;

            if (navTourStep === 'move' || navTourStep === 'interact') {
                return;
            }

            if (navTourStep === 'look') {
                onNavTourLookDrag?.();
            }

            sendCustomMessage('touchLookDelta', { dx: sx, dy: sy });
            pulseBirdEyeMotion();
        };

        const sendZoomLevel = (level: number) => {
            const clamped = Math.max(ZOOM_MIN, Math.min(ZOOM_MAX, level));
            if (Math.abs(clamped - zoomLevel) < 0.01) return;
            zoomLevel = clamped;
            try {
                sendCustomMessage('birdEyeZoomLevel', { level: clamped });
                pulseBirdEyeMotion();
            } catch {}
        };

        const sendYawDelta = (deltaDeg: number) => {
            if (!isBirdEye) return;
            if (!isFinite(deltaDeg) || Math.abs(deltaDeg) < 0.05) return;
            try {
                sendCustomMessage('birdEyeYawDelta', { deltaDeg });
                twistActiveInPinch = true;
                pulseBirdEyeMotion();
            } catch {}
        };

        const angleBetweenRad = (
            a: { x: number; y: number },
            b: { x: number; y: number },
        ) => Math.atan2(-(b.y - a.y), b.x - a.x);

        const wrapAngle = (a: number) => {
            while (a > Math.PI) a -= 2 * Math.PI;
            while (a < -Math.PI) a += 2 * Math.PI;
            return a;
        };

        const handlePointerDown = (evt: PointerEvent) => {
            const isRotateButton =
                isBirdEye &&
                evt.pointerType === 'mouse' &&
                (evt.button === 1 || (evt.button === 0 && evt.shiftKey));
            if (isRotateButton) {
                if (activePointerId !== null) return;
                evt.preventDefault();
                activePointerId = evt.pointerId;
                startX = lastX = evt.clientX;
                startY = lastY = evt.clientY;
                lookZoneSpeed = 1;
                isDragging = true;
                isRotateDrag = true;
                pulseBirdEyeMotion();
                try { video.setPointerCapture(evt.pointerId); } catch {}
                return;
            }

            if (evt.button !== 0) return;
            if (isBirdEye && (evt.pointerType === 'touch' || evt.pointerType === 'pen')) {
                evt.preventDefault();
                // Hide pins immediately so a second finger hits the stream, not a marker.
                pulseBirdEyeMotion();
                // Ongoing single-finger pan stays in pinchPointers so a second finger
                // can enter pinch+twist without pointer-capture eating the event.
                if (activePointerId !== null && !pinchPointers.has(activePointerId)) {
                    pinchPointers.set(activePointerId, {
                        x: lastX,
                        y: lastY,
                        startX,
                        startY,
                    });
                }
                pinchPointers.set(evt.pointerId, {
                    x: evt.clientX,
                    y: evt.clientY,
                    startX: evt.clientX,
                    startY: evt.clientY,
                });
                if (pinchPointers.size >= 2) {
                    beginPinchGesture();
                }
                return;
            }
            if (activePointerId !== null) return;
            evt.preventDefault();
            activePointerId = evt.pointerId;
            startX = lastX = evt.clientX;
            startY = lastY = evt.clientY;
            lookZoneSpeed = isBirdEye
                ? 1
                : touchLookZoneSpeedFromClientY(evt.clientY, video, touchLookZoneSpeeds);
            isDragging = false;
            isRotateDrag = false;
            video.setPointerCapture(evt.pointerId);
            maybeStartHoldTimer();
        };

        const handlePointerMove = (evt: PointerEvent) => {
            if (pinchActive && pinchPointers.has(evt.pointerId)) {
                pinchPointers.set(evt.pointerId, {
                    ...pinchPointers.get(evt.pointerId)!,
                    x: evt.clientX,
                    y: evt.clientY,
                });
                if (pinchPointers.size >= 2) {
                    const pts = Array.from(pinchPointers.values()).slice(0, 2);
                    const dx = pts[0].x - pts[1].x;
                    const dy = pts[0].y - pts[1].y;
                    const dist = Math.max(1, Math.hypot(dx, dy));
                    const centroid = twoFingerCentroid(pts[0], pts[1]);
                    if (pinchLastCentroid) {
                        sendPanDelta(
                            centroid.x - pinchLastCentroid.x,
                            centroid.y - pinchLastCentroid.y,
                        );
                    }
                    pinchLastCentroid = centroid;

                    const ratio = dist / pinchStartDist;
                    if (!pinchZoomUnlocked) {
                        if (Math.abs(ratio - 1) >= PINCH_ZOOM_UNLOCK_RATIO) {
                            pinchZoomUnlocked = true;
                            pinchStartDist = dist;
                            pinchStartLevel = zoomLevel;
                        }
                    } else {
                        sendZoomLevel(pinchStartLevel * (dist / pinchStartDist));
                    }

                    const angle = angleBetweenRad(pts[0], pts[1]);
                    if (twistLastAngleRad !== null) {
                        const dRad = wrapAngle(angle - twistLastAngleRad);
                        // CCW-positive dRad; negate so clockwise fingers rotate the
                        // map clockwise (Google Maps / grab-the-world).
                        const dDeg = -(dRad * 180) / Math.PI;
                        if (!twistUnlocked) {
                            twistAccumDeg += dDeg;
                            if (Math.abs(twistAccumDeg) >= TWIST_UNLOCK_DEG) {
                                twistUnlocked = true;
                            }
                        } else {
                            sendYawDelta(dDeg);
                        }
                    }
                    twistLastAngleRad = angle;
                    evt.preventDefault();
                }
                return;
            }

            // Bird-eye touch: wait for drag threshold before single-finger pan so
            // placing a second finger for twist does not jerk the map first.
            if (
                isBirdEye
                && !pinchActive
                && pinchPointers.size === 1
                && pinchPointers.has(evt.pointerId)
                && activePointerId === null
            ) {
                const pt = pinchPointers.get(evt.pointerId)!;
                pinchPointers.set(evt.pointerId, { ...pt, x: evt.clientX, y: evt.clientY });
                const totalDx = evt.clientX - pt.startX;
                const totalDy = evt.clientY - pt.startY;
                if (Math.sqrt(totalDx * totalDx + totalDy * totalDy) <= DRAG_THRESHOLD_PX) {
                    return;
                }
                // Keep this pointer in pinchPointers (no setPointerCapture) so a
                // second finger can still land for pinch + twist.
                activePointerId = evt.pointerId;
                startX = pt.startX;
                startY = pt.startY;
                lastX = pt.x;
                lastY = pt.y;
                isDragging = true;
                evt.preventDefault();
                sendPanDelta(evt.clientX - lastX, evt.clientY - lastY);
                lastX = evt.clientX;
                lastY = evt.clientY;
                return;
            }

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
                sendYawDelta(dx * ROTATE_DEG_PER_PX);
                return;
            }

            if (isPositionAdjustMode) {
                sendPositionNudge(dy);
                return;
            }

            if (!isDragging) {
                const totalDx = evt.clientX - startX;
                const totalDy = evt.clientY - startY;
                if (Math.sqrt(totalDx * totalDx + totalDy * totalDy) > DRAG_THRESHOLD_PX) {
                    clearHoldTimer();
                    exitPositionAdjustMode();
                    isDragging = true;
                } else {
                    return;
                }
            }

            sendPanDelta(dx, dy);
        };

        const handlePointerUp = (evt: PointerEvent) => {
            const pendingPt = pinchPointers.get(evt.pointerId);
            const wasTrackedForPinch = pinchPointers.delete(evt.pointerId);
            const endedPinch = wasTrackedForPinch && pinchActive;
            if (pinchPointers.size < 2) {
                pinchActive = false;
                twistLastAngleRad = null;
            }
            if (endedPinch) {
                if (isBirdEye && twistActiveInPinch) {
                    sendCustomMessage('birdEyeYawEnd', {});
                }
                twistActiveInPinch = false;
                pinchLastCentroid = null;
                pinchZoomUnlocked = false;
                twistUnlocked = false;
                twistAccumDeg = 0;
                // Remaining finger continues as a 1:1 pan from its current position
                // (do not use the original pointerdown, or the map jumps).
                if (pinchPointers.size === 1) {
                    const [remainId, remainPt] = pinchPointers.entries().next().value!;
                    pinchPointers.set(remainId, {
                        ...remainPt,
                        startX: remainPt.x,
                        startY: remainPt.y,
                    });
                    activePointerId = remainId;
                    startX = lastX = remainPt.x;
                    startY = lastY = remainPt.y;
                    isDragging = true;
                    isRotateDrag = false;
                }
                return;
            }
            // Touch lifted before single-finger pan started — treat as tap if still.
            if (
                wasTrackedForPinch
                && !pinchActive
                && activePointerId === null
                && pendingPt
            ) {
                const moved = Math.hypot(evt.clientX - pendingPt.startX, evt.clientY - pendingPt.startY);
                if (moved <= DRAG_THRESHOLD_PX) {
                    const contentRect = computeVideoContentRect(video);
                    if (contentRect) {
                        const { ndcX, ndcY } = clientPointToNdc(contentRect, pendingPt.startX, pendingPt.startY);
                        try {
                            dispatchStreamPickAtNdc(
                                {
                                    sendCustomMessage,
                                    nextClickPlacesMarker,
                                    nextClickPlacesIncident,
                                    nextClickPlacesCamera,
                                    incidentSizePreset,
                                    incidentShape,
                                    onMarkerClickConsumed,
                                    onIncidentClickConsumed,
                                    onCameraClickConsumed,
                                    pointClickEnabled,
                                    osmNavigateActive,
                                    osmRouteOverlayActive,
                                    isBirdEye,
                                    birdEyeRouteActive,
                                    activeFixedCamera,
                                    usdEditIntent,
                                    copyLocationCoordinatesIntent,
                                    navTourStep: navTourStep ?? null,
                                },
                                ndcX,
                                ndcY,
                            );
                        } catch (error) {
                            console.warn('Failed to send pick request:', error);
                        }
                    }
                }
                return;
            }
            if (evt.pointerId !== activePointerId) return;
            clearHoldTimer();
            const wasPositionAdjust = isPositionAdjustMode;
            if (wasPositionAdjust) {
                exitPositionAdjustMode();
                activePointerId = null;
                isDragging = false;
                isRotateDrag = false;
                try { video.releasePointerCapture(evt.pointerId); } catch {}
                return;
            }
            const wasDragging = isDragging;
            const wasRotateDrag = isRotateDrag;
            activePointerId = null;
            isDragging = false;
            isRotateDrag = false;
            try { video.releasePointerCapture(evt.pointerId); } catch {}

            if (wasRotateDrag) {
                if (isBirdEye) {
                    sendCustomMessage('birdEyeYawEnd', {});
                }
                return;
            }
            if (wasDragging) {
                // Arm Kit-side release coast for stream drag-look (not placed-cam / map twist).
                if (
                    !activeFixedCamera?.startsWith('placed_cam_')
                    && !vertexDragActive
                ) {
                    sendCustomMessage('touchLookEnd', {});
                }
                if (isBirdEye) {
                    pulseBirdEyeOverviewMotion();
                }
                if (navTourStep === 'look') {
                    onNavTourLookEnd?.();
                }
                return;
            }

            if (navTourStep === 'look' || navTourStep === 'move') {
                return;
            }

            const contentRect = computeVideoContentRect(video);
            if (!contentRect) return;
            const { ndcX, ndcY } = clientPointToNdc(contentRect, startX, startY);

            try {
                dispatchStreamPickAtNdc(
                    {
                        sendCustomMessage,
                        nextClickPlacesMarker,
                        nextClickPlacesIncident,
                        nextClickPlacesCamera,
                        incidentSizePreset,
                        incidentShape,
                        onMarkerClickConsumed,
                        onIncidentClickConsumed,
                        onCameraClickConsumed,
                        pointClickEnabled,
                        osmNavigateActive,
                        osmRouteOverlayActive,
                        isBirdEye,
                        birdEyeRouteActive,
                        activeFixedCamera,
                        usdEditIntent,
                        copyLocationCoordinatesIntent,
                        navTourStep: navTourStep ?? null,
                    },
                    ndcX,
                    ndcY,
                );
            } catch (error) {
                console.warn('Failed to send pick request:', error);
            }
        };

        const handlePointerCancel = (evt: PointerEvent) => {
            pinchPointers.delete(evt.pointerId);
            if (pinchPointers.size < 2) {
                pinchActive = false;
                twistLastAngleRad = null;
                pinchLastCentroid = null;
            }
            if (evt.pointerId !== activePointerId) return;
            clearHoldTimer();
            exitPositionAdjustMode();
            activePointerId = null;
            isDragging = false;
            isRotateDrag = false;
            try { video.releasePointerCapture(evt.pointerId); } catch {}
        };

        /** Second bird-eye finger may land on a map pin (above the video). Join the gesture. */
        const handleBirdEyeExtraFingerDown = (evt: PointerEvent) => {
            if (!isBirdEye) return;
            if (evt.pointerType !== 'touch' && evt.pointerType !== 'pen') return;
            if (evt.button !== 0) return;
            if (pinchPointers.size < 1) return;
            if (pinchPointers.has(evt.pointerId)) return;
            const target = evt.target;
            if (target instanceof Node && (video === target || video.contains(target))) return;
            const overlay = document.querySelector('.ibox-overlay-root');
            if (!overlay || !(target instanceof Node) || !overlay.contains(target)) return;
            evt.preventDefault();
            evt.stopPropagation();
            pinchPointers.set(evt.pointerId, {
                x: evt.clientX,
                y: evt.clientY,
                startX: evt.clientX,
                startY: evt.clientY,
            });
            if (pinchPointers.size >= 2) {
                beginPinchGesture();
            }
        };

        const handleWheel = (evt: WheelEvent) => {
            if (!isBirdEye) return;
            evt.preventDefault();
            const stepScale = evt.ctrlKey ? 0.4 : 1.0;
            const sign = evt.deltaY < 0 ? 1 : -1;
            sendZoomLevel(zoomLevel + sign * ZOOM_WHEEL_STEP * stepScale);
        };

        video.addEventListener('pointerdown', handlePointerDown, { passive: false });
        window.addEventListener('pointerdown', handleBirdEyeExtraFingerDown, { capture: true, passive: false });
        window.addEventListener('pointermove', handlePointerMove, { capture: true, passive: false });
        window.addEventListener('pointerup', handlePointerUp, { capture: true });
        window.addEventListener('pointercancel', handlePointerCancel, { capture: true });
        video.addEventListener('wheel', handleWheel, { passive: false });

        return () => {
            clearHoldTimer();
            exitPositionAdjustMode();
            adjustHintEl?.remove();
            adjustHintEl = null;
            video.removeEventListener('pointerdown', handlePointerDown);
            window.removeEventListener('pointerdown', handleBirdEyeExtraFingerDown, { capture: true });
            window.removeEventListener('pointermove', handlePointerMove, { capture: true });
            window.removeEventListener('pointerup', handlePointerUp, { capture: true });
            window.removeEventListener('pointercancel', handlePointerCancel, { capture: true });
            video.removeEventListener('wheel', handleWheel);
        };
    }, [
        streamReady,
        isViewer,
        sendCustomMessage,
        nextClickPlacesMarker,
        nextClickPlacesIncident,
        nextClickPlacesCamera,
        incidentSizePreset,
        incidentShape,
        onMarkerClickConsumed,
        onIncidentClickConsumed,
        onCameraClickConsumed,
        pointClickEnabled,
        osmNavigateActive,
        osmRouteOverlayActive,
        isBirdEye,
        birdEyeRouteActive,
        activeFixedCamera,
        invertTouchLook,
        touchLookZoneSpeeds,
        usdEditIntent,
        copyLocationCoordinatesIntent,
        vertexDragActive,
        navTourStep,
        onNavTourLookDrag,
        onNavTourLookEnd,
        immersiveMediaOverlayOpen,
        pointerGesturesDisabled,
        positionAdjustEnabled,
        positionAdjustHint,
    ]);
}
