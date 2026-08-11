import { useEffect, useLayoutEffect, useRef, useState } from 'react';

/** Brief hold at 100% before hiding so completion is visible. */
export const LOADER_COMPLETE_HOLD_MS = 480;

export interface UseLoaderSessionOptions {
    completeHoldMs?: number;
}

/**
 * Keeps a loader visible while `active`, tracks monotonic progress, and when
 * `active` becomes false jumps to 100% (painted via layout effect) before hiding.
 */
export function useLoaderSession(
    active: boolean,
    targetProgress: number,
    options?: UseLoaderSessionOptions,
): { visible: boolean; progress: number; completing: boolean } {
    const completeHoldMs = options?.completeHoldMs ?? LOADER_COMPLETE_HOLD_MS;

    const [visible, setVisible] = useState(active);
    const [progress, setProgress] = useState(0);
    const [completing, setCompleting] = useState(false);
    const highWaterRef = useRef(0);
    const completingRef = useRef(false);
    const holdTimerRef = useRef<number | null>(null);

    const clearHoldTimer = () => {
        if (holdTimerRef.current !== null) {
            window.clearTimeout(holdTimerRef.current);
            holdTimerRef.current = null;
        }
    };

    useLayoutEffect(() => {
        if (active) {
            completingRef.current = false;
            setCompleting(false);
            setVisible(true);
            clearHoldTimer();
            return;
        }

        if (!visible) return;

        completingRef.current = true;
        setCompleting(true);
        setProgress(100);
        clearHoldTimer();

        const startHold = () => {
            holdTimerRef.current = window.setTimeout(() => {
                holdTimerRef.current = null;
                completingRef.current = false;
                setCompleting(false);
                highWaterRef.current = 0;
                setProgress(0);
                setVisible(false);
            }, completeHoldMs);
        };

        requestAnimationFrame(() => {
            requestAnimationFrame(startHold);
        });

        return clearHoldTimer;
    }, [active, visible, completeHoldMs]);

    useEffect(() => {
        if (!active || completingRef.current) return;
        const next = Math.max(highWaterRef.current, targetProgress, 2);
        if (next === highWaterRef.current) return;
        highWaterRef.current = next;
        setProgress(next);
    }, [active, targetProgress]);

    const showComplete = completingRef.current || completing;

    return {
        visible,
        progress: showComplete ? 100 : progress,
        completing: showComplete,
    };
}
