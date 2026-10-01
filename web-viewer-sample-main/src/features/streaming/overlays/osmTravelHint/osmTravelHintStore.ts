/** Bottom status while auto-move is on an OSM bridge or street segment. */

export type OsmTravelHint = 'bridge_osm' | 'bridge_navmesh' | 'path';

export type OsmTravelSnapshot = {
    hint: OsmTravelHint;
    /** Visitor-facing NavMesh island name, set while joining that area. */
    venue: string;
};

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

let snapshot: OsmTravelSnapshot | null = null;
const listeners = new Set<() => void>();

function emit(): void {
    listeners.forEach((listener) => listener());
}

export function setOsmTravelFromPathClass(
    next: string,
    bridgeTo?: string,
    venue?: string,
): void {
    const cls = String(next || '');
    const hint: OsmTravelHint | null = cls === 'bridge'
        ? (bridgeTo === 'navmesh' ? 'bridge_navmesh' : 'bridge_osm')
        : OSM_PATH_CLASSES.has(cls)
            ? 'path'
            : null;
    const nextVenue = hint === 'bridge_navmesh' ? String(venue || '') : '';
    if (snapshot && snapshot.hint === hint && snapshot.venue === nextVenue) return;
    if (!snapshot && hint === null) return;
    snapshot = hint ? { hint, venue: nextVenue } : null;
    emit();
}

export function clearOsmTravelHint(): void {
    if (snapshot === null) return;
    snapshot = null;
    emit();
}

export function subscribeOsmTravelHint(listener: () => void): () => void {
    listeners.add(listener);
    return () => {
        listeners.delete(listener);
    };
}

export function getOsmTravelHintSnapshot(): OsmTravelSnapshot | null {
    return snapshot;
}
