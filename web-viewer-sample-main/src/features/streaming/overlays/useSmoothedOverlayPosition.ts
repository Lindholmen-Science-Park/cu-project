import { useEffect, useRef, useState } from 'react';

export type SmoothedOverlayOptions = {
  /**
   * Higher = follows the projected target more tightly (less “floaty”).
   * Frame-rate independent via exponential decay (~12–18 is a good range).
   */
  smoothing?: number;
  /**
   * If the target jumps farther than this (px), snap immediately — avoids
   * sliding across the screen after a real teleport or visibility flip.
   */
  snapDistance?: number;
  /** Snap to the target when this close (px). */
  epsilon?: number;
  /** When false, pass through the raw target (no smoothing loop). */
  enabled?: boolean;
};

const DEFAULTS = {
  smoothing: 14,
  snapDistance: 120,
  epsilon: 0.45,
  enabled: true,
} as const;

const MAX_DT_SEC = 1 / 15;

/**
 * Smooths 2D overlay coordinates that are updated every frame from a remote
 * projector (Kit viewport → video content-rect). Reduces perceived jitter when
 * the stream cadence and the browser compositor are slightly out of phase.
 */
export function useSmoothedOverlayPosition(
  targetX: number,
  targetY: number,
  options: SmoothedOverlayOptions = {},
): { x: number; y: number } {
  const { smoothing, snapDistance, epsilon, enabled } = { ...DEFAULTS, ...options };

  const targetRef = useRef({ x: targetX, y: targetY });
  targetRef.current = { x: targetX, y: targetY };

  const [pos, setPos] = useState(() => ({ x: targetX, y: targetY }));

  useEffect(() => {
    if (!enabled) {
      setPos({ x: targetX, y: targetY });
      return;
    }
  }, [enabled, targetX, targetY]);

  useEffect(() => {
    if (!enabled) return;

    let raf = 0;
    let last = performance.now();

    const tick = (now: number) => {
      const dt = Math.min(MAX_DT_SEC, (now - last) / 1000);
      last = now;
      const t = targetRef.current;

      setPos((prev) => {
        const dx = t.x - prev.x;
        const dy = t.y - prev.y;
        const dist = Math.hypot(dx, dy);
        if (!Number.isFinite(dist) || dist === 0) return prev;
        if (dist > snapDistance) return { x: t.x, y: t.y };
        if (dist <= epsilon) {
          return prev.x === t.x && prev.y === t.y ? prev : { x: t.x, y: t.y };
        }
        const k = 1 - Math.exp(-smoothing * dt);
        return { x: prev.x + dx * k, y: prev.y + dy * k };
      });

      raf = requestAnimationFrame(tick);
    };

    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [enabled, smoothing, snapDistance, epsilon]);

  if (!enabled) return { x: targetX, y: targetY };
  return pos;
}
