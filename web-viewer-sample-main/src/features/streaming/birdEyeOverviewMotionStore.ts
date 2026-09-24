/** Bird-eye overview map pin hide while the camera is panning / rotating / zooming. */

import { getBirdEyePinPlacingSnapshot } from './birdEyePinPlacingStore';
import { sendMessage } from './messaging';

/** Ms after the last pan / zoom / twist pulse before pins reappear. */
const IDLE_MS = 400;

/** Kit `BirdEyeFramer.ANIM_DURATION_S` (0.70s) plus a small stream/settle slack. */
const FRAMING_ANIM_MS = 700;

/** Hide for the whole pan+tilt; extra idle after settle was a late pin pop-in. */
const FRAMING_PIN_HIDE_MS = FRAMING_ANIM_MS + 150;

export type BirdEyeOverviewMotionSnapshot = {
  /** True while gesture motion or cinematic framing hide is active. */
  pinsHidden: boolean;
  /** Bumps when framing hide ends — overlay rebases Kit pin screens. */
  framingBaselineEpoch: number;
};

let motionActive = false;
let framingHidden = false;
let idleTimer: ReturnType<typeof setTimeout> | null = null;
let framingTimer: ReturnType<typeof setTimeout> | null = null;
/** While > Date.now(), Kit pin-coord deltas must not pulse. */
let kitPulseSuppressedUntilMs = 0;
let framingBaselineEpoch = 0;
/**
 * Monotonic session for web→Kit frame/restore. Strict Mode remounts bump the
 * session so a deferred restore from the discarded mount is ignored.
 */
let framingSession = 0;
let snapshot: BirdEyeOverviewMotionSnapshot = {
  pinsHidden: false,
  framingBaselineEpoch: 0,
};
const listeners = new Set<() => void>();

function syncSnapshot(): void {
  const pinsHidden = motionActive || framingHidden;
  if (
    snapshot.pinsHidden === pinsHidden
    && snapshot.framingBaselineEpoch === framingBaselineEpoch
  ) {
    return;
  }
  snapshot = { pinsHidden, framingBaselineEpoch };
}

function emit(): void {
  syncSnapshot();
  listeners.forEach((listener) => listener());
}

function clearIdleTimer(): void {
  if (idleTimer) {
    clearTimeout(idleTimer);
    idleTimer = null;
  }
}

function clearFramingTimer(): void {
  if (framingTimer) {
    clearTimeout(framingTimer);
    framingTimer = null;
  }
}

function extendKitPulseSuppress(ms: number): void {
  const until = Date.now() + Math.max(0, ms);
  if (until > kitPulseSuppressedUntilMs) {
    kitPulseSuppressedUntilMs = until;
  }
}

function hidePinsForFraming(ms: number = FRAMING_PIN_HIDE_MS): void {
  const duration = Math.max(0, ms);
  extendKitPulseSuppress(duration);

  clearIdleTimer();
  motionActive = false;

  clearFramingTimer();
  const wasHidden = framingHidden;
  framingHidden = true;
  if (!wasHidden) emit();

  framingTimer = setTimeout(() => {
    framingTimer = null;
    framingHidden = false;
    clearIdleTimer();
    motionActive = false;
    // Keep ignoring Kit deltas for one idle window so settle noise cannot re-hide.
    extendKitPulseSuppress(IDLE_MS);
    framingBaselineEpoch += 1;
    emit();
  }, duration);
}

/** Hide for a Kit camera anim (tilt / cluster zoom), then one idle debounce. */
export function hideBirdEyePinsForCameraAnim(animMs: number): void {
  hidePinsForFraming(Math.max(0, animMs) + IDLE_MS);
}

/** Force pins visible — e.g. after viewport / stream reconnect remaps Kit screen coords. */
export function resetBirdEyeOverviewMotion(): void {
  clearIdleTimer();
  clearFramingTimer();
  kitPulseSuppressedUntilMs = 0;
  const wasHidden = motionActive || framingHidden;
  motionActive = false;
  framingHidden = false;
  if (wasHidden) emit();
}

export type BirdEyeFrameFocus = {
  worldPos?: { x: number; y: number; z: number } | [number, number, number];
  primPath?: string;
  spawnPoint?: string;
  seatQuery?: { section: string; row: string; seat: string; useWaypoints?: boolean };
};

function packBirdEyeFramePayload(focus?: BirdEyeFrameFocus | null): Record<string, unknown> {
  const payload: Record<string, unknown> = {};
  if (!focus) return payload;
  const wp = focus.worldPos;
  if (Array.isArray(wp) && wp.length >= 3 && Number.isFinite(wp[0]) && Number.isFinite(wp[2])) {
    payload.worldPos = [Number(wp[0]), Number(wp[1]), Number(wp[2])];
  } else if (
    wp
    && typeof wp === 'object'
    && Number.isFinite((wp as { x: number }).x)
    && Number.isFinite((wp as { z: number }).z)
  ) {
    const p = wp as { x: number; y: number; z: number };
    payload.worldPos = [p.x, p.y ?? 0, p.z];
  }
  const primPath = String(focus.primPath || '').trim();
  if (primPath) payload.primPath = primPath;
  const spawnPoint = String(focus.spawnPoint || '').trim();
  if (spawnPoint) payload.spawnPoint = spawnPoint;
  const q = focus.seatQuery;
  if (q && String(q.section || '').trim() && String(q.row || '').trim() && String(q.seat || '').trim()) {
    payload.seatQuery = {
      section: String(q.section).trim(),
      row: String(q.row).trim(),
      seat: String(q.seat).trim(),
    };
  }
  return payload;
}

/**
 * Start cinematic framing: pan-focus the sheet subject, then tilt + pin hide.
 * Returns a session id for {@link endBirdEyeCinematicFraming}.
 */
export function beginBirdEyeCinematicFraming(focus?: BirdEyeFrameFocus | null): number {
  const session = ++framingSession;
  hidePinsForFraming();
  sendMessage('birdEyeFrameTarget', packBirdEyeFramePayload(focus));
  return session;
}

/**
 * Keep the current framing pose. Call before unmounting a sheet that hands
 * off to another framed sheet (POI → Directions) so the deferred restore
 * from the first sheet is ignored.
 */
export function holdBirdEyeCinematicFraming(): void {
  framingSession += 1;
}

/**
 * Restore tilt + pin hide. Deferred so React Strict Mode's mount→cleanup→remount
 * does not fire a false restore (which restarts the tilt and flickers pins).
 */
export function endBirdEyeCinematicFraming(session: number): void {
  queueMicrotask(() => {
    if (framingSession !== session) return;
    hidePinsForFraming();
    sendMessage('birdEyeFrameRestore', {});
  });
}

export function isBirdEyeOverviewKitMotionPulseSuppressed(): boolean {
  return Date.now() < kitPulseSuppressedUntilMs;
}

export function pulseBirdEyeOverviewMotion(): void {
  // Click-to-place must not hide pins — Nominatim / magnet snap often lasts
  // longer than IDLE_MS, so a tap pulse would flash pins behind the overlay
  // before cinematic framing hides them for real.
  if (getBirdEyePinPlacingSnapshot()) return;
  if (!motionActive) {
    motionActive = true;
    emit();
  } else {
    emit();
  }
  clearIdleTimer();
  idleTimer = setTimeout(() => {
    motionActive = false;
    idleTimer = null;
    emit();
  }, IDLE_MS);
}

export function subscribeBirdEyeOverviewMotion(listener: () => void): () => void {
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
  };
}

export function getBirdEyeOverviewMotionSnapshot(): BirdEyeOverviewMotionSnapshot {
  return snapshot;
}
