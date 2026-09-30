import type { VenueMapDensityField, VenueMapSensoryState } from './types';

function parseBbox(raw: unknown): [number, number, number, number] | undefined {
    if (!Array.isArray(raw) || raw.length !== 4) return undefined;
    return raw.map((v) => Number(v)) as [number, number, number, number];
}

function parseHullXz(raw: unknown): [number, number][] | undefined {
    if (!Array.isArray(raw)) return undefined;
    return raw
        .map((pt) => {
            if (!Array.isArray(pt) || pt.length < 2) return null;
            return [Number(pt[0]), Number(pt[1])] as [number, number];
        })
        .filter((pt): pt is [number, number] => pt !== null);
}

/** Parse one Kit `cameraDataVisualizationMapOverlay` payload (v1: flat single-camera fields). */
function parseDensityField(raw: Record<string, unknown>): VenueMapDensityField | null {
    const bbox = parseBbox(raw.bbox);
    const values = Array.isArray(raw.values)
        ? raw.values.map((v) => Number(v) || 0)
        : undefined;
    const gridW = Number(raw.gridW) || 0;
    const gridH = Number(raw.gridH) || 0;
    const cameraId = typeof raw.cameraId === 'string' ? raw.cameraId : 'unknown';

    if (!bbox || !values || values.length !== gridW * gridH || gridW <= 0 || gridH <= 0) {
        return null;
    }

    return {
        layerId: cameraId,
        kind: 'camera_crowd_density',
        cameraId,
        bbox,
        hullXz: parseHullXz(raw.hullXz) ?? [],
        gridW,
        gridH,
        values,
    };
}

/**
 * Kit → web adapter. Returns `{ active: false, layers: [] }` on stop;
 * future multi-camera payloads can add an `overlays[]` array alongside flat fields.
 */
export function parseKitMapOverlayPayload(raw: unknown): VenueMapSensoryState | null {
    if (!raw || typeof raw !== 'object') return null;
    const p = raw as Record<string, unknown>;

    if (p.active === false) {
        return { active: false, layers: [] };
    }

    const overlaysRaw = p.overlays;
    if (Array.isArray(overlaysRaw) && overlaysRaw.length > 0) {
        const layers = overlaysRaw
            .map((item) => (item && typeof item === 'object' ? parseDensityField(item as Record<string, unknown>) : null))
            .filter((layer): layer is VenueMapDensityField => layer !== null);
        if (layers.length === 0) return null;
        return { active: true, layers, reset: true };
    }

    const layer = parseDensityField(p);
    if (!layer) return null;
    return { active: true, layers: [layer], reset: p.reset === true };
}
