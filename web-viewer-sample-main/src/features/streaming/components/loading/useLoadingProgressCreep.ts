import { useEffect, useRef, useState } from 'react';

export interface LoadingProgressCreepOptions {
    start?: number;
    cap?: number;
    durationMs?: number;
}

/**
 * While `active`, advances synthetic progress toward `cap` (never exceeds it).
 * Resets when `active` flips false.
 */
export function useLoadingProgressCreep(
    active: boolean,
    options?: LoadingProgressCreepOptions,
): number {
    const start = options?.start ?? 6;
    const cap = options?.cap ?? 88;
    const durationMs = options?.durationMs ?? 14000;

    const [progress, setProgress] = useState(start);
    const startRef = useRef(start);

    useEffect(() => {
        if (!active) {
            startRef.current = start;
            setProgress(start);
            return;
        }

        const t0 = performance.now();
        const tick = () => {
            const elapsed = performance.now() - t0;
            const t = Math.min(1, elapsed / durationMs);
            const eased = 1 - (1 - t) * (1 - t);
            setProgress(startRef.current + (cap - startRef.current) * eased);
        };

        tick();
        const id = window.setInterval(tick, 100);
        return () => window.clearInterval(id);
    }, [active, start, cap, durationMs]);

    return progress;
}
