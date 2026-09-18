/**
 * Spatial-sound overlay look: Kit world-grab on the stream + Omnitone yaw
 * FOV-lock. Window-level pointermove/up (not only React onPointerMove) so
 * deferred headphone art cannot steal the gesture as a native image drag.
 */
import React, { useCallback, useEffect, useRef } from 'react';
import { sendMessage } from '../../messaging';
import {
    LookGrabSession,
    LOOK_GRAB_STREAM_YAW,
    streamLookProjection,
} from '../lookGrab';
import { clientPointToStreamNdc, getRemoteVideo } from '../overlayUtils';
import {
    sendWorldGrabEnd,
    sendWorldGrabMove,
    sendWorldGrabStart,
    WORLD_GRAB_DRAG_THRESHOLD_PX,
} from '../../worldGrabGestures';

type Phase = 'intro' | 'player';

type Params = {
    visualizationRef: React.RefObject<HTMLDivElement | null>;
    phaseRef: React.MutableRefObject<Phase>;
    listenerYawRef: React.MutableRefObject<number>;
    setRotation: (yawDeg: number, pitchDeg: number) => void;
    advanceToPlayer: (options?: { revealChrome?: boolean }) => void;
    onPointerUp: () => void;
};

export function useSpatialSoundLookDrag({
    visualizationRef,
    phaseRef,
    listenerYawRef,
    setRotation,
    advanceToPlayer,
    onPointerUp,
}: Params): {
    dragMoved: React.MutableRefObject<boolean>;
    handleVisDragDown: (e: React.PointerEvent) => void;
} {
    const dragActive = useRef(false);
    const dragMoved = useRef(false);
    const worldGrabActive = useRef(false);
    const lookGrabRef = useRef(new LookGrabSession(LOOK_GRAB_STREAM_YAW));
    const dragStart = useRef({ x: 0, y: 0 });
    const sessionCleanupRef = useRef<(() => void) | null>(null);

    const listenerPose = useCallback(() => ({
        yawDeg: listenerYawRef.current,
        pitchDeg: 0,
    }), [listenerYawRef]);

    const applyListenerGrab = useCallback((video: HTMLVideoElement, clientX: number, clientY: number) => {
        const ndc = clientPointToStreamNdc(video, clientX, clientY);
        if (!ndc) return;
        const next = lookGrabRef.current.move(ndc, listenerPose(), streamLookProjection(video));
        if (!next) return;
        listenerYawRef.current = next.yawDeg;
        setRotation(next.yawDeg, 0);
    }, [listenerPose, listenerYawRef, setRotation]);

    const beginLookDrag = useCallback((clientX: number, clientY: number) => {
        const video = getRemoteVideo();
        if (!video) return;
        worldGrabActive.current = sendWorldGrabStart(sendMessage, video, clientX, clientY);
        const ndc = clientPointToStreamNdc(video, clientX, clientY);
        if (ndc) {
            lookGrabRef.current.begin(ndc, listenerPose(), streamLookProjection(video));
        }
    }, [listenerPose]);

    const moveLookDrag = useCallback((clientX: number, clientY: number) => {
        const video = getRemoteVideo();
        if (!video) return;
        if (worldGrabActive.current) {
            sendWorldGrabMove(sendMessage, video, clientX, clientY);
        }
        applyListenerGrab(video, clientX, clientY);
    }, [applyListenerGrab]);

    const endWorldGrab = useCallback(() => {
        if (!worldGrabActive.current) return;
        sendWorldGrabEnd(sendMessage);
        worldGrabActive.current = false;
    }, []);

    const finishDragSession = useCallback((pointerId: number) => {
        sessionCleanupRef.current?.();
        sessionCleanupRef.current = null;
        dragActive.current = false;
        lookGrabRef.current.end();
        onPointerUp();
        try {
            visualizationRef.current?.releasePointerCapture(pointerId);
        } catch {
            /* ignore */
        }
        endWorldGrab();
    }, [endWorldGrab, onPointerUp, visualizationRef]);

    const handleVisDragDown = useCallback((e: React.PointerEvent) => {
        if (e.button !== 0) return;
        e.preventDefault();

        sessionCleanupRef.current?.();
        sessionCleanupRef.current = null;

        dragActive.current = true;
        dragMoved.current = false;
        worldGrabActive.current = false;
        lookGrabRef.current.end();
        dragStart.current = { x: e.clientX, y: e.clientY };
        const pointerId = e.pointerId;

        try {
            visualizationRef.current?.setPointerCapture(pointerId);
        } catch {
            /* ignore */
        }

        const onMove = (ev: PointerEvent) => {
            if (!dragActive.current || ev.pointerId !== pointerId) return;
            ev.preventDefault();
            if (phaseRef.current === 'intro') {
                advanceToPlayer({ revealChrome: false });
            }
            if (!worldGrabActive.current && !lookGrabRef.current.isActive) {
                const totalDx = ev.clientX - dragStart.current.x;
                const totalDy = ev.clientY - dragStart.current.y;
                if (Math.hypot(totalDx, totalDy) <= WORLD_GRAB_DRAG_THRESHOLD_PX) return;
                beginLookDrag(dragStart.current.x, dragStart.current.y);
            }
            dragMoved.current = true;
            moveLookDrag(ev.clientX, ev.clientY);
        };
        const onFinish = (ev: PointerEvent) => {
            if (ev.pointerId !== pointerId) return;
            finishDragSession(pointerId);
        };

        const cleanup = () => {
            window.removeEventListener('pointermove', onMove);
            window.removeEventListener('pointerup', onFinish);
            window.removeEventListener('pointercancel', onFinish);
        };
        sessionCleanupRef.current = cleanup;
        window.addEventListener('pointermove', onMove);
        window.addEventListener('pointerup', onFinish);
        window.addEventListener('pointercancel', onFinish);
    }, [advanceToPlayer, beginLookDrag, finishDragSession, moveLookDrag, phaseRef, visualizationRef]);

    useEffect(() => () => {
        sessionCleanupRef.current?.();
        sessionCleanupRef.current = null;
        dragActive.current = false;
        lookGrabRef.current.end();
        endWorldGrab();
    }, [endWorldGrab]);

    return { dragMoved, handleVisDragDown };
}
