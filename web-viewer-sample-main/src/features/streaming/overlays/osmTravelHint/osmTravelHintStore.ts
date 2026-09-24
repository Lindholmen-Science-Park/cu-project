/** Bottom status while auto-move is on an OSM bridge or street segment. */

export type OsmTravelHint = 'bridge' | 'path';

const OSM_PATH_CLASSES = new Set([
    'pedestrian',
    'steps',
    'residential',
    'arterial',
    'highway',
    'tram',
    'light_rail',
    'rail_heavy',
]);

let hint: OsmTravelHint | null = null;
const listeners = new Set<() => void>();

function emit(): void {
    listeners.forEach((listener) => listener());
}

export function setOsmTravelFromPathClass(next: string): void {
    const cls = String(next || '');
    const nextHint: OsmTravelHint | null = cls === 'bridge'
        ? 'bridge'
        : OSM_PATH_CLASSES.has(cls)
            ? 'path'
            : null;
    if (nextHint === hint) return;
    hint = nextHint;
    emit();
}

export function clearOsmTravelHint(): void {
    if (hint === null) return;
    hint = null;
    emit();
}

export function subscribeOsmTravelHint(listener: () => void): () => void {
    listeners.add(listener);
    return () => {
        listeners.delete(listener);
    };
}

export function getOsmTravelHintSnapshot(): OsmTravelHint | null {
    return hint;
}
