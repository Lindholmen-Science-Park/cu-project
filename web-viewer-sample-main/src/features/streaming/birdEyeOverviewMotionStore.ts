/** Bird-eye overview map pin hide while the camera is panning / rotating / zooming. */

const IDLE_MS = 200;

let motionActive = false;
let idleTimer: ReturnType<typeof setTimeout> | null = null;
const listeners = new Set<() => void>();

function emit(): void {
  listeners.forEach((listener) => listener());
}

/** Force pins visible — e.g. after viewport / stream reconnect remaps Kit screen coords. */
export function resetBirdEyeOverviewMotion(): void {
  if (idleTimer) {
    clearTimeout(idleTimer);
    idleTimer = null;
  }
  if (motionActive) {
    motionActive = false;
    emit();
  }
}

export function pulseBirdEyeOverviewMotion(): void {
  if (!motionActive) {
    motionActive = true;
    emit();
  } else {
    // Still notify so rAF subscribers can re-read; cheap no-op for most.
    emit();
  }
  if (idleTimer) clearTimeout(idleTimer);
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

export function getBirdEyeOverviewMotionSnapshot(): boolean {
  return motionActive;
}
