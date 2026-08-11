import type { ViewTransitionPhase } from './ViewTransitionOverlay';

type Listener = () => void;

let phase: ViewTransitionPhase = 'idle';
const listeners = new Set<Listener>();

function emit() {
    listeners.forEach((listener) => listener());
}

export function subscribeViewTransitionPhase(listener: Listener): () => void {
    listeners.add(listener);
    return () => listeners.delete(listener);
}

export function getViewTransitionPhase(): ViewTransitionPhase {
    return phase;
}

export function isViewTransitionActive(): boolean {
    return phase !== 'idle';
}

export function setViewTransitionPhase(next: ViewTransitionPhase): void {
    if (phase === next) return;
    phase = next;
    emit();
}
