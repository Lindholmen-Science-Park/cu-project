/**
 * In-flight "Get directions" cover — translucent QuickLoadingOverlay until the
 * route is on the ground (bird-eye polyline overlay or FP navmeshRouteReady).
 *
 * Bird-eye projector ticks can still emit the previous polyline after a new
 * request. `noteBirdEyePolylineDrawn` ignores those frames for a short window
 * so the cover does not dismiss on stale overlay data.
 */

const STALE_OVERLAY_IGNORE_MS = 160;
const COVER_TIMEOUT_MS = 25000;

type Snapshot = { requested: boolean };

let snapshot: Snapshot = { requested: false };
let coverStartedAt = 0;
let timeoutId: number | null = null;
const listeners = new Set<() => void>();

function emit() {
    listeners.forEach((listener) => listener());
}

function clearCoverTimeout() {
    if (timeoutId === null) return;
    window.clearTimeout(timeoutId);
    timeoutId = null;
}

function armCoverTimeout() {
    clearCoverTimeout();
    timeoutId = window.setTimeout(() => {
        timeoutId = null;
        endDirectionsCover();
    }, COVER_TIMEOUT_MS);
}

export function subscribeDirectionsCover(listener: () => void): () => void {
    listeners.add(listener);
    return () => listeners.delete(listener);
}

export function getDirectionsCoverRequested(): boolean {
    return snapshot.requested;
}

export function beginDirectionsCover(): void {
    coverStartedAt = performance.now();
    if (!snapshot.requested) {
        snapshot = { requested: true };
        emit();
    }
    armCoverTimeout();
}

export function endDirectionsCover(): void {
    clearCoverTimeout();
    if (!snapshot.requested) return;
    snapshot = { requested: false };
    emit();
}

/** Kit `birdEyeRouteOverlay` with a drawable polyline (not pin-only). */
export function noteBirdEyePolylineDrawn(): void {
    if (!snapshot.requested) return;
    if (performance.now() - coverStartedAt < STALE_OVERLAY_IGNORE_MS) return;
    endDirectionsCover();
}
