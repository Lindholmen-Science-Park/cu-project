import React, { useCallback, useEffect, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import type { NavTourStep } from '../../../cu/overlays/onboarding/navTour/navTourConstants';
import {
    clampClientPointToContentRect,
    clientPointToNdc,
    computeVideoContentRect,
    contentRectCenter,
} from '../overlayUtils';
import { dispatchStreamPickAtNdc, type StreamPickContext } from '../../streamPickAtNdc';
import {
    TOUCH_LOOK_ZONE_SPEED_DEFAULTS,
    touchLookZoneSpeedFromClientY,
    type TouchLookZoneSpeeds,
} from '../../touchLookZoneSpeed';
import { isEditableFixedCameraId } from '../../messaging';
import './AccessibleStreamPointerOverlay.css';

const CURSOR_STEP_PX = 12;
const CURSOR_STEP_REDUCED_PX = 8;
const LOOK_DELTA_PX = 10;
const LOOK_DELTA_REDUCED_PX = 6;

export type AccessibleStreamPointerOverlayProps = {
    enabled: boolean;
    sendCustomMessage: (eventType: string, payload: Record<string, unknown>) => void;
    invertTouchLook: boolean;
    touchLookZoneSpeeds?: TouchLookZoneSpeeds;
    activeFixedCamera: string | null;
    isBirdEye: boolean;
    navTourStep: NavTourStep | null;
    onNavTourLookDrag?: () => void;
    onNavTourLookEnd?: () => void;
    pickContext: Omit<StreamPickContext, 'sendCustomMessage' | 'navTourStep'>;
};

const AccessibleStreamPointerOverlay: React.FC<AccessibleStreamPointerOverlayProps> = ({
    enabled,
    sendCustomMessage,
    invertTouchLook,
    touchLookZoneSpeeds = TOUCH_LOOK_ZONE_SPEED_DEFAULTS,
    activeFixedCamera,
    navTourStep,
    onNavTourLookDrag,
    onNavTourLookEnd,
    pickContext,
}) => {
    const { t } = useTranslation();
    const overlayRef = useRef<HTMLDivElement>(null);
    const [cursor, setCursor] = useState({ x: 0, y: 0 });
    const [lookModeLatched, setLookModeLatched] = useState(false);
    const [statusMessage, setStatusMessage] = useState('');
    const ctrlLookActiveRef = useRef(false);
    const latchedLookActiveRef = useRef(false);

    const prefersReducedMotion =
        typeof window !== 'undefined'
        && window.matchMedia('(prefers-reduced-motion: reduce)').matches;

    const cursorStep = prefersReducedMotion ? CURSOR_STEP_REDUCED_PX : CURSOR_STEP_PX;
    const lookStep = prefersReducedMotion ? LOOK_DELTA_REDUCED_PX : LOOK_DELTA_PX;

    const centerCursorOnVideo = useCallback(() => {
        const video = document.getElementById('remote-video') as HTMLVideoElement | null;
        if (!video) return;
        const rect = computeVideoContentRect(video);
        if (!rect) return;
        const center = contentRectCenter(rect);
        setCursor(center);
    }, []);

    const sendLookEnd = useCallback(() => {
        if (isEditableFixedCameraId(activeFixedCamera)) return;
        if (navTourStep === 'move' || navTourStep === 'interact') return;
        sendCustomMessage('touchLookEnd', {});
        if (navTourStep === 'look') {
            onNavTourLookEnd?.();
        }
    }, [activeFixedCamera, navTourStep, onNavTourLookEnd, sendCustomMessage]);

    const sendLookDelta = useCallback((dx: number, dy: number) => {
        const video = document.getElementById('remote-video');
        const zone = video
            ? touchLookZoneSpeedFromClientY(cursor.y, video, touchLookZoneSpeeds)
            : 1;
        const sx = (invertTouchLook ? -dx : dx) * zone;
        const sy = (invertTouchLook ? -dy : dy) * zone;

        if (isEditableFixedCameraId(activeFixedCamera)) {
            sendCustomMessage('placedCameraRotate', {
                cameraId: activeFixedCamera,
                deltaYaw: -sx * 0.15,
                deltaPitch: -sy * 0.15,
            });
            return;
        }
        if (activeFixedCamera) return;
        if (navTourStep === 'move' || navTourStep === 'interact') return;

        if (navTourStep === 'look') {
            onNavTourLookDrag?.();
        }
        sendCustomMessage('touchLookDelta', { dx: sx, dy: sy });
    }, [
        activeFixedCamera,
        cursor.y,
        invertTouchLook,
        touchLookZoneSpeeds,
        navTourStep,
        onNavTourLookDrag,
        sendCustomMessage,
    ]);

    const moveCursor = useCallback((dx: number, dy: number) => {
        const video = document.getElementById('remote-video') as HTMLVideoElement | null;
        if (!video) return;
        const rect = computeVideoContentRect(video);
        if (!rect) return;
        setCursor((prev) => {
            const next = clampClientPointToContentRect(rect, prev.x + dx, prev.y + dy);
            return next;
        });
    }, []);

    const activatePick = useCallback(() => {
        const video = document.getElementById('remote-video') as HTMLVideoElement | null;
        if (!video) return;
        const rect = computeVideoContentRect(video);
        if (!rect) return;
        const { ndcX, ndcY } = clientPointToNdc(rect, cursor.x, cursor.y);
        try {
            dispatchStreamPickAtNdc(
                {
                    sendCustomMessage,
                    navTourStep,
                    ...pickContext,
                },
                ndcX,
                ndcY,
            );
            setStatusMessage(t('accessibleStreamPointer.pickSent'));
        } catch (error) {
            console.warn('Accessible pointer pick failed:', error);
        }
    }, [cursor.x, cursor.y, navTourStep, pickContext, sendCustomMessage, t]);

    useEffect(() => {
        if (!enabled) {
            setLookModeLatched(false);
            ctrlLookActiveRef.current = false;
            latchedLookActiveRef.current = false;
            return;
        }
        centerCursorOnVideo();
        const focusTimer = window.setTimeout(() => overlayRef.current?.focus(), 0);
        setStatusMessage(t('accessibleStreamPointer.enabled'));
        return () => window.clearTimeout(focusTimer);
    }, [centerCursorOnVideo, enabled, t]);

    useEffect(() => {
        if (!enabled) return;
        const onResize = () => centerCursorOnVideo();
        window.addEventListener('resize', onResize);
        window.addEventListener('orientationchange', onResize);
        return () => {
            window.removeEventListener('resize', onResize);
            window.removeEventListener('orientationchange', onResize);
        };
    }, [centerCursorOnVideo, enabled]);

    useEffect(() => {
        if (!lookModeLatched) {
            if (latchedLookActiveRef.current) {
                latchedLookActiveRef.current = false;
                sendLookEnd();
            }
            return;
        }
        latchedLookActiveRef.current = true;
        setStatusMessage(t('accessibleStreamPointer.lookModeOn'));
    }, [lookModeLatched, sendLookEnd, t]);

    const handleKeyDown = useCallback((event: React.KeyboardEvent<HTMLDivElement>) => {
        const { key, ctrlKey } = event;
        const arrowKeys = new Set(['ArrowLeft', 'ArrowRight', 'ArrowUp', 'ArrowDown']);

        if (key === 'l' || key === 'L') {
            event.preventDefault();
            setLookModeLatched((prev) => !prev);
            return;
        }

        if (key === 'Enter' || key === ' ') {
            event.preventDefault();
            activatePick();
            return;
        }

        if (!arrowKeys.has(key)) return;

        const dx = key === 'ArrowLeft' ? -cursorStep : key === 'ArrowRight' ? cursorStep : 0;
        const dy = key === 'ArrowUp' ? -cursorStep : key === 'ArrowDown' ? cursorStep : 0;
        const lookActive = ctrlKey || lookModeLatched;

        event.preventDefault();

        if (lookActive) {
            if (ctrlKey) ctrlLookActiveRef.current = true;
            sendLookDelta(dx === 0 ? 0 : dx * (lookStep / cursorStep), dy === 0 ? 0 : dy * (lookStep / cursorStep));
            return;
        }

        moveCursor(dx, dy);
    }, [activatePick, cursorStep, lookModeLatched, lookStep, moveCursor, sendLookDelta]);

    const handleKeyUp = useCallback((event: React.KeyboardEvent<HTMLDivElement>) => {
        if (event.key !== 'Control') return;
        if (!ctrlLookActiveRef.current) return;
        ctrlLookActiveRef.current = false;
        if (!lookModeLatched) {
            sendLookEnd();
        }
    }, [lookModeLatched, sendLookEnd]);

    if (!enabled) return null;

    return (
        <div
            ref={overlayRef}
            className={`accessible-stream-pointer${lookModeLatched ? ' accessible-stream-pointer--look-mode' : ''}`}
            role="application"
            tabIndex={0}
            aria-label={t('accessibleStreamPointer.ariaLabel')}
            aria-describedby="accessible-stream-pointer-hint"
            onKeyDown={handleKeyDown}
            onKeyUp={handleKeyUp}
        >
            <div
                className="accessible-stream-pointer__cursor"
                style={{ left: cursor.x, top: cursor.y }}
                aria-hidden="true"
            />
            <p id="accessible-stream-pointer-hint" className="sr-only">
                {t('accessibleStreamPointer.instructions')}
            </p>
            <p className="accessible-stream-pointer__hint" aria-live="polite">
                {lookModeLatched
                    ? t('accessibleStreamPointer.hintLookMode')
                    : t('accessibleStreamPointer.hintCursorMode')}
                {statusMessage ? ` — ${statusMessage}` : ''}
            </p>
        </div>
    );
};

export default AccessibleStreamPointerOverlay;
