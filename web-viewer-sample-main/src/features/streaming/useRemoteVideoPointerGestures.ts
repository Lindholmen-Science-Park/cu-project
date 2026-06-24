/*
 * SPDX-FileCopyrightText: Copyright (c) 2024 NVIDIA CORPORATION & AFFILIATES. All rights reserved.
 * SPDX-License-Identifier: LicenseRef-NvidiaProprietary
 */
import { useEffect } from 'react';
import type { NavTourStep } from '../cu/overlays/onboarding/navTour/navTourConstants';
import { clientPointToNdc, computeVideoContentRect } from './overlays/overlayUtils';
import { dispatchStreamPickAtNdc } from './streamPickAtNdc';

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
        usdEditIntent,
        copyLocationCoordinatesIntent = null,
        vertexDragActive,
        immersiveMediaOverlayOpen = false,
        pointerGesturesDisabled = false,
        navTourStep,
        onNavTourLookDrag,
        onNavTourLookEnd,
    } = p;

    useEffect(() => {
        if (!streamReady || isViewer || immersiveMediaOverlayOpen || pointerGesturesDisabled) return;

        const video = document.getElementById('remote-video') as HTMLVideoElement | null;
        if (!video) return;

        const DRAG_THRESHOLD_PX = 8;
        const ZOOM_MIN = 1.0;
        const ZOOM_MAX = 4.0;
        const ZOOM_WHEEL_STEP = 0.12;
        // Tuned default: half of legacy 0.4°/px (runtime tune via birdEyeYawSpeedTune).
        const ROTATE_DEG_PER_PX = 0.2;
        let activePointerId: number | null = null;
        let startX = 0;
        let startY = 0;
        let lastX = 0;
        let lastY = 0;
        let isDragging = false;
        let isRotateDrag = false;

        const pinchPointers = new Map<number, { x: number; y: number }>();
        let pinchActive = false;
        let pinchStartDist = 0;
        let pinchStartLevel = 1.0;
        let zoomLevel = 1.0;
        let twistLastAngleRad: number | null = null;
        let twistActiveInPinch = false;

        const sendZoomLevel = (level: number) => {
            const clamped = Math.max(ZOOM_MIN, Math.min(ZOOM_MAX, level));
            if (Math.abs(clamped - zoomLevel) < 0.01) return;
            zoomLevel = clamped;
            try {
                sendCustomMessage('birdEyeZoomLevel', { level: clamped });
            } catch {}
        };

        const sendYawDelta = (deltaDeg: number) => {
            if (!isBirdEye) return;
            if (!isFinite(deltaDeg) || Math.abs(deltaDeg) < 0.05) return;
            try {
                sendCustomMessage('birdEyeYawDelta', { deltaDeg });
                twistActiveInPinch = true;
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
                isDragging = true;
                isRotateDrag = true;
                try { video.setPointerCapture(evt.pointerId); } catch {}
                return;
            }

            if (evt.button !== 0) return;
            if (isBirdEye && (evt.pointerType === 'touch' || evt.pointerType === 'pen')) {
                pinchPointers.set(evt.pointerId, { x: evt.clientX, y: evt.clientY });
                if (pinchPointers.size === 2) {
                    pinchActive = true;
                    isDragging = false;
                    activePointerId = null;
                    const pts = Array.from(pinchPointers.values());
                    const dx = pts[0].x - pts[1].x;
                    const dy = pts[0].y - pts[1].y;
                    pinchStartDist = Math.max(1, Math.hypot(dx, dy));
                    pinchStartLevel = zoomLevel;
                    twistLastAngleRad = angleBetweenRad(pts[0], pts[1]);
                    twistActiveInPinch = false;
                    evt.preventDefault();
                    return;
                }
            }
            if (activePointerId !== null) return;
            evt.preventDefault();
            activePointerId = evt.pointerId;
            startX = lastX = evt.clientX;
            startY = lastY = evt.clientY;
            isDragging = false;
            isRotateDrag = false;
            video.setPointerCapture(evt.pointerId);
        };

        const handlePointerMove = (evt: PointerEvent) => {
            if (pinchActive && pinchPointers.has(evt.pointerId)) {
                pinchPointers.set(evt.pointerId, { x: evt.clientX, y: evt.clientY });
                if (pinchPointers.size >= 2) {
                    const pts = Array.from(pinchPointers.values()).slice(0, 2);
                    const dx = pts[0].x - pts[1].x;
                    const dy = pts[0].y - pts[1].y;
                    const dist = Math.max(1, Math.hypot(dx, dy));
                    sendZoomLevel(pinchStartLevel * (dist / pinchStartDist));
                    const angle = angleBetweenRad(pts[0], pts[1]);
                    if (twistLastAngleRad !== null) {
                        const dRad = wrapAngle(angle - twistLastAngleRad);
                        sendYawDelta((dRad * 180) / Math.PI);
                    }
                    twistLastAngleRad = angle;
                    evt.preventDefault();
                }
                return;
            }
            if (evt.pointerId !== activePointerId) return;
            evt.preventDefault();

            const dx = evt.clientX - lastX;
            const dy = evt.clientY - lastY;
            lastX = evt.clientX;
            lastY = evt.clientY;

            if (isRotateDrag) {
                sendYawDelta(dx * ROTATE_DEG_PER_PX);
                return;
            }

            if (!isDragging) {
                const totalDx = evt.clientX - startX;
                const totalDy = evt.clientY - startY;
                if (Math.sqrt(totalDx * totalDx + totalDy * totalDy) > DRAG_THRESHOLD_PX) {
                    isDragging = true;
                } else {
                    return;
                }
            }

            if (vertexDragActive) {
                sendCustomMessage('usdEdit.dragVertex', { dx, dy });
                return;
            }

            const sx = invertTouchLook ? -dx : dx;
            const sy = invertTouchLook ? -dy : dy;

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
        };

        const handlePointerUp = (evt: PointerEvent) => {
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
                return;
            }
            if (evt.pointerId !== activePointerId) return;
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
            }
            if (evt.pointerId !== activePointerId) return;
            activePointerId = null;
            isDragging = false;
            isRotateDrag = false;
            try { video.releasePointerCapture(evt.pointerId); } catch {}
        };

        const handleWheel = (evt: WheelEvent) => {
            if (!isBirdEye) return;
            evt.preventDefault();
            const stepScale = evt.ctrlKey ? 0.4 : 1.0;
            const sign = evt.deltaY < 0 ? 1 : -1;
            sendZoomLevel(zoomLevel + sign * ZOOM_WHEEL_STEP * stepScale);
        };

        video.addEventListener('pointerdown', handlePointerDown);
        video.addEventListener('pointermove', handlePointerMove);
        video.addEventListener('pointerup', handlePointerUp);
        video.addEventListener('pointercancel', handlePointerCancel);
        video.addEventListener('wheel', handleWheel, { passive: false });

        return () => {
            video.removeEventListener('pointerdown', handlePointerDown);
            video.removeEventListener('pointermove', handlePointerMove);
            video.removeEventListener('pointerup', handlePointerUp);
            video.removeEventListener('pointercancel', handlePointerCancel);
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
        usdEditIntent,
        copyLocationCoordinatesIntent,
        vertexDragActive,
        navTourStep,
        onNavTourLookDrag,
        onNavTourLookEnd,
        immersiveMediaOverlayOpen,
        pointerGesturesDisabled,
    ]);
}
