/*
 * SPDX-FileCopyrightText: Copyright (c) 2024 NVIDIA CORPORATION & AFFILIATES. All rights reserved.
 * SPDX-License-Identifier: LicenseRef-NvidiaProprietary
 */
import { useEffect } from 'react';
import type { NavTourStep } from '../cu/overlays/onboarding/navTour/navTourConstants';
import { attachBirdEyeMapGestures, BIRD_EYE_ZOOM_MIN, cancelBirdEyeZoomAnim, syncBirdEyeZoomLevel } from './birdEyeMapGestures';
import {
    dispatchStreamPickAtClient,
    type StreamPickContext,
} from './streamPickAtNdc';
import {
    sendWorldGrabEnd,
    sendWorldGrabMove,
    sendWorldGrabStart,
    setWorldGrabCursor,
    WORLD_GRAB_DRAG_THRESHOLD_PX,
} from './worldGrabGestures';
import { isEditableFixedCameraId } from './messaging';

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
    /** Move-step tap on the stream — scripted walk, not a free ground pick. */
    onNavTourMoveTap?: () => void;
    /** Idle first-person point-and-click — hold then swipe up/down to nudge on NavMesh. */
    positionAdjustEnabled?: boolean;
    /** Localized hint while position-adjust mode is active (WCAG status). */
    positionAdjustHint?: string;
}

function streamPickContext(p: RemoteVideoPointerGesturesParams): StreamPickContext {
    return {
        sendCustomMessage: p.sendCustomMessage,
        nextClickPlacesMarker: p.nextClickPlacesMarker,
        nextClickPlacesIncident: p.nextClickPlacesIncident,
        nextClickPlacesCamera: p.nextClickPlacesCamera,
        incidentSizePreset: p.incidentSizePreset,
        incidentShape: p.incidentShape,
        onMarkerClickConsumed: p.onMarkerClickConsumed,
        onIncidentClickConsumed: p.onIncidentClickConsumed,
        onCameraClickConsumed: p.onCameraClickConsumed,
        pointClickEnabled: p.pointClickEnabled,
        osmNavigateActive: p.osmNavigateActive,
        osmRouteOverlayActive: p.osmRouteOverlayActive,
        isBirdEye: p.isBirdEye,
        birdEyeRouteActive: p.birdEyeRouteActive,
        activeFixedCamera: p.activeFixedCamera,
        usdEditIntent: p.usdEditIntent,
        copyLocationCoordinatesIntent: p.copyLocationCoordinatesIntent ?? null,
        navTourStep: p.navTourStep ?? null,
    };
}

/**
 * Pointer gestures on `#remote-video`: tap → pick, drag → world-locked grab
 * (or USD vertex / placed-cam rotate). Bird-eye pan / pinch / twist / wheel
 * live in `birdEyeMapGestures.ts`.
 */
export function useRemoteVideoPointerGestures(p: RemoteVideoPointerGesturesParams): void {
    const {
        streamReady,
        isViewer,
        sendCustomMessage,
        isBirdEye,
        activeFixedCamera,
        vertexDragActive,
        immersiveMediaOverlayOpen = false,
        pointerGesturesDisabled = false,
        navTourStep,
        onNavTourLookDrag,
        onNavTourLookEnd,
        onNavTourMoveTap,
        positionAdjustEnabled = false,
        positionAdjustHint = '',
    } = p;

    useEffect(() => {
        if (!streamReady || isViewer || immersiveMediaOverlayOpen || pointerGesturesDisabled) return;

        const video = document.getElementById('remote-video') as HTMLVideoElement | null;
        if (!video) return;

        const pickCtx = streamPickContext(p);
        const pickAt = (clientX: number, clientY: number) => {
            try {
                dispatchStreamPickAtClient(pickCtx, video, clientX, clientY);
            } catch (error) {
                console.warn('Failed to send pick request:', error);
            }
        };

        if (isBirdEye) {
            return attachBirdEyeMapGestures({
                video,
                sendCustomMessage,
                onTap: pickAt,
                vertexDragActive,
                activeFixedCamera,
                navTourStep: navTourStep ?? null,
                onNavTourLookDrag,
                onNavTourLookEnd,
                onNavTourMoveTap,
            });
        }

        cancelBirdEyeZoomAnim();
        syncBirdEyeZoomLevel(BIRD_EYE_ZOOM_MIN);

        const POSITION_ADJUST_HOLD_MS = 450;
        const NUDGE_M_PER_PX = 0.0055;
        let activePointerId: number | null = null;
        let startX = 0;
        let startY = 0;
        let lastX = 0;
        let lastY = 0;
        let isDragging = false;
        let worldGrabActive = false;
        let holdTimer: ReturnType<typeof setTimeout> | null = null;
        let isPositionAdjustMode = false;
        let adjustHintEl: HTMLDivElement | null = null;

        const clearHoldTimer = () => {
            if (holdTimer !== null) {
                clearTimeout(holdTimer);
                holdTimer = null;
            }
        };

        const hidePositionAdjustHint = () => {
            if (adjustHintEl) adjustHintEl.hidden = true;
            try { delete video.dataset.positionAdjust; } catch { /* dataset may be frozen */ }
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
            try { navigator.vibrate?.(12); } catch { /* vibration optional */ }
        };

        const exitPositionAdjustMode = () => {
            if (!isPositionAdjustMode) return;
            isPositionAdjustMode = false;
            hidePositionAdjustHint();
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
                if (activePointerId === null || isDragging) return;
                if (Math.hypot(lastX - startX, lastY - startY) <= WORLD_GRAB_DRAG_THRESHOLD_PX) {
                    isPositionAdjustMode = true;
                    showPositionAdjustHint();
                }
            }, POSITION_ADJUST_HOLD_MS);
        };

        const sendSpecialDragDelta = (dx: number, dy: number) => {
            if (vertexDragActive) {
                sendCustomMessage('usdEdit.dragVertex', { dx, dy });
                return;
            }
            if (activeFixedCamera && isEditableFixedCameraId(activeFixedCamera)) {
                sendCustomMessage('placedCameraRotate', {
                    cameraId: activeFixedCamera,
                    deltaYaw: -dx * 0.15,
                    deltaPitch: -dy * 0.15,
                });
                return;
            }
        };

        const beginWorldGrab = (): boolean => {
            if (vertexDragActive) return false;
            if (activeFixedCamera) return false;
            if (navTourStep === 'move' || navTourStep === 'interact') return false;
            if (navTourStep === 'look') onNavTourLookDrag?.();
            setWorldGrabCursor(video, true);
            sendWorldGrabStart(sendCustomMessage, video, startX, startY);
            return true;
        };

        const handlePointerDown = (evt: PointerEvent) => {
            if (evt.button !== 0) return;
            if (activePointerId !== null) return;
            evt.preventDefault();
            activePointerId = evt.pointerId;
            startX = lastX = evt.clientX;
            startY = lastY = evt.clientY;
            isDragging = false;
            worldGrabActive = false;
            video.setPointerCapture(evt.pointerId);
            maybeStartHoldTimer();
        };

        const handlePointerMove = (evt: PointerEvent) => {
            if (evt.pointerId !== activePointerId) return;
            evt.preventDefault();
            const dx = evt.clientX - lastX;
            const dy = evt.clientY - lastY;
            lastX = evt.clientX;
            lastY = evt.clientY;
            if (isPositionAdjustMode) {
                sendPositionNudge(dy);
                return;
            }
            if (!isDragging) {
                const totalDx = evt.clientX - startX;
                const totalDy = evt.clientY - startY;
                if (Math.sqrt(totalDx * totalDx + totalDy * totalDy) > WORLD_GRAB_DRAG_THRESHOLD_PX) {
                    clearHoldTimer();
                    exitPositionAdjustMode();
                    isDragging = true;
                    worldGrabActive = beginWorldGrab();
                } else {
                    return;
                }
            }
            if (worldGrabActive) {
                sendWorldGrabMove(sendCustomMessage, video, evt.clientX, evt.clientY);
                return;
            }
            sendSpecialDragDelta(dx, dy);
        };

        const handlePointerUp = (evt: PointerEvent) => {
            if (evt.pointerId !== activePointerId) return;
            clearHoldTimer();
            if (isPositionAdjustMode) {
                exitPositionAdjustMode();
                activePointerId = null;
                isDragging = false;
                try { video.releasePointerCapture(evt.pointerId); } catch { /* optional */ }
                return;
            }
            const wasDragging = isDragging;
            const wasWorldGrab = worldGrabActive;
            activePointerId = null;
            isDragging = false;
            worldGrabActive = false;
            setWorldGrabCursor(video, false);
            try { video.releasePointerCapture(evt.pointerId); } catch { /* optional */ }

            // Move step: any press on the floor starts the scripted walk.
            // A few pixels of movement used to count as a drag and drop the tap.
            if (navTourStep === 'move') {
                if (wasWorldGrab) sendWorldGrabEnd(sendCustomMessage);
                onNavTourMoveTap?.();
                return;
            }
            if (wasDragging) {
                if (wasWorldGrab) sendWorldGrabEnd(sendCustomMessage);
                if (navTourStep === 'look') onNavTourLookEnd?.();
                return;
            }
            if (navTourStep === 'look') return;
            pickAt(startX, startY);
        };

        const handlePointerCancel = (evt: PointerEvent) => {
            if (evt.pointerId !== activePointerId) return;
            clearHoldTimer();
            exitPositionAdjustMode();
            const wasWorldGrab = worldGrabActive;
            activePointerId = null;
            isDragging = false;
            worldGrabActive = false;
            setWorldGrabCursor(video, false);
            if (wasWorldGrab) sendWorldGrabEnd(sendCustomMessage, false);
            try { video.releasePointerCapture(evt.pointerId); } catch { /* optional */ }
        };

        video.addEventListener('pointerdown', handlePointerDown);
        video.addEventListener('pointermove', handlePointerMove);
        video.addEventListener('pointerup', handlePointerUp);
        video.addEventListener('pointercancel', handlePointerCancel);

        return () => {
            clearHoldTimer();
            exitPositionAdjustMode();
            adjustHintEl?.remove();
            adjustHintEl = null;
            setWorldGrabCursor(video, false);
            video.removeEventListener('pointerdown', handlePointerDown);
            video.removeEventListener('pointermove', handlePointerMove);
            video.removeEventListener('pointerup', handlePointerUp);
            video.removeEventListener('pointercancel', handlePointerCancel);
        };
    }, [
        streamReady,
        isViewer,
        sendCustomMessage,
        p.nextClickPlacesMarker,
        p.nextClickPlacesIncident,
        p.nextClickPlacesCamera,
        p.incidentSizePreset,
        p.incidentShape,
        p.onMarkerClickConsumed,
        p.onIncidentClickConsumed,
        p.onCameraClickConsumed,
        p.pointClickEnabled,
        p.osmNavigateActive,
        p.osmRouteOverlayActive,
        isBirdEye,
        p.birdEyeRouteActive,
        activeFixedCamera,
        p.usdEditIntent,
        p.copyLocationCoordinatesIntent,
        vertexDragActive,
        navTourStep,
        onNavTourLookDrag,
        onNavTourLookEnd,
        onNavTourMoveTap,
        immersiveMediaOverlayOpen,
        pointerGesturesDisabled,
        positionAdjustEnabled,
        positionAdjustHint,
    ]);
}
