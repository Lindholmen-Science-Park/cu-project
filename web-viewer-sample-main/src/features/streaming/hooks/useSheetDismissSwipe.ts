import { useCallback, useEffect, useRef, useState } from 'react';
import type React from 'react';

const TAP_MAX_PX = 10;
const DISMISS_MIN_PX = 96;
const DISMISS_RATIO = 0.28;
const EXIT_MS = 280;
const SNAP_MS = 320;

function prefersReducedMotion(): boolean {
    return typeof window !== 'undefined' && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
}

function isInteractiveTarget(target: EventTarget | null): boolean {
    if (!(target instanceof Element)) return false;
    return Boolean(target.closest('button, a, input, select, textarea'));
}

interface UseSheetDismissSwipeOptions {
    onClose: () => void;
    enabled?: boolean;
}

/**
 * Swipe-down dismiss for CU bottom sheets. Same outcome as the X button.
 * Incomplete pulls snap back up.
 */
export function useSheetDismissSwipe({ onClose, enabled = true }: UseSheetDismissSwipeOptions) {
    const sheetRef = useRef<HTMLDivElement>(null);
    const [pullPx, setPullPx] = useState(0);
    const pullPxRef = useRef(0);
    const draggingRef = useRef(false);
    const startYRef = useRef(0);
    const travelMaxRef = useRef(0);
    const [pointerActive, setPointerActive] = useState(false);
    const [snapPending, setSnapPending] = useState(false);
    const [exiting, setExiting] = useState(false);
    const exitDoneRef = useRef(false);
    const exitingRef = useRef(false);
    const enabledRef = useRef(enabled);
    const onCloseRef = useRef(onClose);
    enabledRef.current = enabled;
    onCloseRef.current = onClose;

    const finishClose = useCallback(() => {
        if (exitDoneRef.current) return;
        exitDoneRef.current = true;
        onCloseRef.current();
    }, []);

    const requestClose = useCallback(() => {
        if (!enabledRef.current || exitingRef.current) return;
        exitingRef.current = true;
        if (prefersReducedMotion()) {
            setExiting(true);
            finishClose();
            return;
        }
        exitDoneRef.current = false;
        setExiting(true);
    }, [finishClose]);

    // Sheets such as MapMarkerDirectionsPanel stay mounted while hidden.
    // Reset drag/exit UI on disable, but keep exitDoneRef until the next
    // open so a pending animation timeout cannot fire onClose twice.
    useEffect(() => {
        if (!enabled) {
            draggingRef.current = false;
            pullPxRef.current = 0;
            travelMaxRef.current = 0;
            setPullPx(0);
            setPointerActive(false);
            setSnapPending(false);
            setExiting(false);
            exitingRef.current = false;
            return;
        }
        exitDoneRef.current = false;
    }, [enabled]);

    useEffect(() => {
        if (!exiting) return;
        const t = window.setTimeout(() => {
            finishClose();
        }, EXIT_MS + 80);
        return () => window.clearTimeout(t);
    }, [exiting, finishClose]);

    useEffect(() => {
        if (!snapPending) return;
        const t = window.setTimeout(() => setSnapPending(false), SNAP_MS + 40);
        return () => window.clearTimeout(t);
    }, [snapPending]);

    const onSheetAnimationEnd = useCallback(
        (e: React.AnimationEvent<HTMLDivElement>) => {
            if (e.target !== e.currentTarget) return;
            if (exitingRef.current && (e.animationName || '').includes('cu-sheet-dismiss-out')) {
                finishClose();
            }
        },
        [finishClose],
    );

    const dismissThreshold = useCallback(() => {
        const h = sheetRef.current?.offsetHeight ?? 360;
        return Math.max(DISMISS_MIN_PX, h * DISMISS_RATIO);
    }, []);

    const onDragPointerDown = useCallback(
        (e: React.PointerEvent<HTMLElement>) => {
            if (!enabledRef.current || exitingRef.current) return;
            if (isInteractiveTarget(e.target)) return;
            e.preventDefault();
            draggingRef.current = true;
            setPointerActive(true);
            setSnapPending(false);
            startYRef.current = e.clientY;
            travelMaxRef.current = 0;
            pullPxRef.current = 0;
            setPullPx(0);
            try {
                e.currentTarget.setPointerCapture(e.pointerId);
            } catch {
                /* ignore */
            }
        },
        [],
    );

    const onDragPointerMove = useCallback(
        (e: React.PointerEvent<HTMLElement>) => {
            if (!draggingRef.current || exitingRef.current) return;
            const dy = e.clientY - startYRef.current;
            travelMaxRef.current = Math.max(travelMaxRef.current, Math.abs(dy));
            const next = Math.max(0, dy);
            pullPxRef.current = next;
            setPullPx(next);
        },
        [],
    );

    const finishDrag = useCallback(
        (e: React.PointerEvent<HTMLElement>) => {
            if (!draggingRef.current) return;
            draggingRef.current = false;
            setPointerActive(false);
            const travel = travelMaxRef.current;
            const pull = pullPxRef.current;
            try {
                e.currentTarget.releasePointerCapture(e.pointerId);
            } catch {
                /* ignore */
            }

            if (travel < TAP_MAX_PX) {
                pullPxRef.current = 0;
                setPullPx(0);
                return;
            }

            if (pull >= dismissThreshold()) {
                pullPxRef.current = 0;
                setPullPx(0);
                requestClose();
            } else {
                setSnapPending(true);
                requestAnimationFrame(() => {
                    pullPxRef.current = 0;
                    setPullPx(0);
                });
            }
        },
        [dismissThreshold, requestClose],
    );

    const onDragPointerCancel = useCallback((e: React.PointerEvent<HTMLElement>) => {
        draggingRef.current = false;
        setPointerActive(false);
        pullPxRef.current = 0;
        setPullPx(0);
        setSnapPending(true);
        try {
            e.currentTarget.releasePointerCapture(e.pointerId);
        } catch {
            /* ignore */
        }
    }, []);

    const reduceMotion = prefersReducedMotion();
    const driveTransform = pointerActive || pullPx > 0 || snapPending;
    const sheetStyle: React.CSSProperties | undefined = exiting
        ? undefined
        : driveTransform
          ? {
                transform: `translate3d(0, ${pullPx}px, 0)`,
                transition:
                    pointerActive || reduceMotion
                        ? 'none'
                        : 'transform 0.32s cubic-bezier(0.32, 0.72, 0, 1)',
            }
          : undefined;

    const dragBind = {
        onPointerDown: onDragPointerDown,
        onPointerMove: onDragPointerMove,
        onPointerUp: finishDrag,
        onPointerCancel: onDragPointerCancel,
        onLostPointerCapture: finishDrag,
    };

    return {
        sheetRef,
        sheetStyle,
        sheetExiting: exiting,
        requestClose,
        onSheetAnimationEnd,
        dragBind,
    };
}
