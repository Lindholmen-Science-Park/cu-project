import type {
    VenueMapDensityField,
    VenueMapSensoryEstimate,
    VenueMapSensoryEstimateHour,
    VenueMapSensoryState,
} from './types';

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

/** Same shape the hook builds for the request it sent. */
export function venueMapSensoryRequestKey(
    window: string,
    day: string,
    end: string,
    hour: number | null,
): string {
    return window === 'range' ? `range|${day}|${end}|${hour ?? 'now'}` : `live|${hour ?? 'now'}`;
}

function requestKeyOf(p: Record<string, unknown>): string | undefined {
    if (typeof p.window !== 'string') return undefined;
    const hour = p.hour === null || p.hour === undefined ? null : Number(p.hour);
    return venueMapSensoryRequestKey(
        p.window,
        typeof p.day === 'string' ? p.day : '',
        typeof p.end === 'string' ? p.end : '',
        hour !== null && Number.isFinite(hour) ? hour : null,
    );
}

function finiteOrNull(raw: unknown): number | null {
    if (raw === null || raw === undefined) return null;
    const value = Number(raw);
    return Number.isFinite(value) ? value : null;
}

/** Parse one Kit `cameraDataVisualizationMapOverlay` payload (flat single-layer fields). */
function parseDensityField(raw: Record<string, unknown>): VenueMapDensityField | null {
    const bbox = parseBbox(raw.bbox);
    const values = Array.isArray(raw.values)
        ? raw.values.map((v) => Number(v) || 0)
        : undefined;
    const gridW = Number(raw.gridW) || 0;
    const gridH = Number(raw.gridH) || 0;
    const cameraId = typeof raw.cameraId === 'string' ? raw.cameraId : 'unknown';
    const kind = raw.kind === 'sound' ? 'camera_sound_level' : 'camera_crowd_density';

    if (!bbox || !values || values.length !== gridW * gridH || gridW <= 0 || gridH <= 0) {
        return null;
    }

    return {
        layerId: typeof raw.layerId === 'string' ? raw.layerId : cameraId,
        kind,
        cameraId,
        bbox,
        hullXz: parseHullXz(raw.hullXz) ?? [],
        gridW,
        gridH,
        values,
    };
}

/**
 * Kit → web adapter. Returns `{ active: false, layers: [] }` on stop.
 * `empty: true` means Kit found nothing for this request and the map should clear.
 */
export function parseKitMapOverlayPayload(raw: unknown): VenueMapSensoryState | null {
    if (!raw || typeof raw !== 'object') return null;
    const p = raw as Record<string, unknown>;

    if (p.active === false) {
        return { active: false, layers: [] };
    }
    if (p.empty === true) {
        return { active: true, layers: [], reset: true, requestKey: requestKeyOf(p) };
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
    return { active: true, layers: [layer], reset: p.reset === true, requestKey: requestKeyOf(p) };
}

/** Kit `cameraDataVisualizationMapEstimate` → hourly profile. */
export function parseKitMapEstimatePayload(raw: unknown): VenueMapSensoryEstimate | null {
    if (!raw || typeof raw !== 'object') return null;
    const p = raw as Record<string, unknown>;
    if (typeof p.key !== 'string') return null;
    const hours: VenueMapSensoryEstimateHour[] = Array.isArray(p.hours)
        ? p.hours
            .map((item) => {
                if (!item || typeof item !== 'object') return null;
                const row = item as Record<string, unknown>;
                const hour = Number(row.hour);
                if (!Number.isInteger(hour)) return null;
                return { hour, people: finiteOrNull(row.people), soundDb: finiteOrNull(row.soundDb) };
            })
            .filter((row): row is VenueMapSensoryEstimateHour => row !== null)
        : [];
    return {
        key: p.key,
        firstHour: Number(p.firstHour) || 8,
        lastHour: Number(p.lastHour) || 23,
        hours,
    };
}
