/**
 * Directions loader visibility — keeps CU search panels mounted until the
 * fullscreen "finding directions" overlay finishes its completion beat.
 */

type Snapshot = { visible: boolean };

let snapshot: Snapshot = { visible: false };
const listeners = new Set<() => void>();

function emit() {
    listeners.forEach((listener) => listener());
}

export function subscribeDirectionsLoading(listener: () => void): () => void {
    listeners.add(listener);
    return () => listeners.delete(listener);
}

export function getDirectionsLoadingSnapshot(): Snapshot {
    return snapshot;
}

export function setDirectionsLoaderVisible(visible: boolean): void {
    if (snapshot.visible === visible) return;
    snapshot = { visible };
    emit();
}
