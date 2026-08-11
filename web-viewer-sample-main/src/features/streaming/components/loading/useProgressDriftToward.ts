import { useEffect, useRef, useState } from 'react';

export interface ProgressDriftTowardOptions {
    /** How fast the bar catches up when Kit advances a step (% per second). */
    catchUpPerSec?: number;
    /** Slow drift while waiting for the next Kit step (% per second). */
    idleCreepPerSec?: number;
    /** How far ahead of the last confirmed step idle creep may roam. */
    idleHeadroom?: number;
}

/**
 * Monotonic display progress that eases toward `target` and slowly creeps forward
 * while waiting for the next discrete step (avoids flat-then-jump boot bars).
 */
export function useProgressDriftToward(
    active: boolean,
    target: number,
    options?: ProgressDriftTowardOptions,
): number {
    const catchUpPerSec = options?.catchUpPerSec ?? 20;
    const idleCreepPerSec = options?.idleCreepPerSec ?? 2.8;
    const idleHeadroom = options?.idleHeadroom ?? 8;

    const [display, setDisplay] = useState(0);
    const displayRef = useRef(0);
    const targetHighRef = useRef(0);
    const targetLiveRef = useRef(target);
    targetLiveRef.current = target;

    useEffect(() => {
        if (!active) {
            displayRef.current = 0;
            targetHighRef.current = 0;
            setDisplay(0);
            return;
        }

        displayRef.current = Math.max(displayRef.current, 2);
        setDisplay((d) => Math.max(d, 2));

        let raf = 0;
        let last = performance.now();

        const frame = (now: number) => {
            const dt = Math.min(0.1, (now - last) / 1000);
            last = now;

            targetHighRef.current = Math.max(targetHighRef.current, targetLiveRef.current);

            const confirmed = targetHighRef.current;
            const current = displayRef.current;
            let next = current;

            if (current < confirmed - 0.05) {
                const gap = confirmed - current;
                next = current + Math.min(gap, catchUpPerSec * dt);
            } else {
                const ceiling = Math.min(99, confirmed + idleHeadroom);
                if (current < ceiling - 0.05) {
                    next = current + idleCreepPerSec * dt;
                }
            }

            next = Math.max(current, Math.min(99, next));
            if (Math.abs(next - current) > 0.02) {
                displayRef.current = next;
                setDisplay(next);
            }

            raf = requestAnimationFrame(frame);
        };

        raf = requestAnimationFrame(frame);
        return () => cancelAnimationFrame(raf);
    }, [active, catchUpPerSec, idleCreepPerSec, idleHeadroom]);

    return display;
}
