/** Bird-eye click-anywhere pin placement — loading overlay until Kit responds. */

const SAFETY_TIMEOUT_MS = 15_000;

let placingActive = false;
let safetyTimer: ReturnType<typeof setTimeout> | null = null;
const listeners = new Set<() => void>();

function emit(): void {
    listeners.forEach((listener) => listener());
}

function clearSafetyTimer(): void {
    if (safetyTimer) {
        clearTimeout(safetyTimer);
        safetyTimer = null;
    }
}

export function beginBirdEyePinPlacing(): void {
    if (!placingActive) {
        placingActive = true;
        emit();
    }
    clearSafetyTimer();
    safetyTimer = setTimeout(() => {
        endBirdEyePinPlacing();
    }, SAFETY_TIMEOUT_MS);
}

export function endBirdEyePinPlacing(): void {
    clearSafetyTimer();
    if (!placingActive) return;
    placingActive = false;
    emit();
}

export function subscribeBirdEyePinPlacing(listener: () => void): () => void {
    listeners.add(listener);
    return () => {
        listeners.delete(listener);
    };
}

export function getBirdEyePinPlacingSnapshot(): boolean {
    return placingActive;
}
