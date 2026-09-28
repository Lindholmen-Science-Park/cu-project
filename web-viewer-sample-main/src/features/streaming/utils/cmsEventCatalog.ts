import type { CmsEventSelectionPreference } from '../../../services/userPrefs/userPrefsStorage';

/** CMS event row from Kit world state (`GET /events` at startup). */
export type CmsEventListItem = {
    id: string;
    /** Plain string or inline locale map from CMS (`{ en, sv, … }`). */
    name: string | Record<string, string>;
    /** True when CMS marks this event as the venue default. */
    default?: boolean;
    /** False when CMS marks the event disabled (test / draft). Omitted or true = selectable in CU. */
    enabled?: boolean;
};

function parseCmsEventName(raw: unknown, fallbackId: string): string | Record<string, string> {
    if (raw && typeof raw === 'object' && !Array.isArray(raw)) {
        const map: Record<string, string> = {};
        for (const [key, value] of Object.entries(raw as Record<string, unknown>)) {
            if (typeof value === 'string' && value.trim()) {
                map[key.toLowerCase()] = value.trim();
            }
        }
        if (Object.keys(map).length > 0) {
            return map;
        }
    }
    if (typeof raw === 'string' && raw.trim()) {
        return raw.trim();
    }
    return fallbackId;
}

/** Parse `cmsEvents` from world state sync payload. */
export function parseCmsEventListItems(raw: unknown): CmsEventListItem[] {
    if (!Array.isArray(raw)) return [];
    const out: CmsEventListItem[] = [];
    for (const row of raw) {
        if (!row || typeof row !== 'object') continue;
        const id = String((row as CmsEventListItem).id || '').trim();
        if (!id) continue;
        out.push({
            id,
            name: parseCmsEventName((row as CmsEventListItem).name, id),
            default: (row as { default?: unknown }).default === true,
            enabled: (row as { enabled?: unknown }).enabled !== false,
        });
    }
    return out;
}

export function isCmsEventEnabled(event: CmsEventListItem): boolean {
    return event.enabled !== false;
}

/** CU Quick settings — omit CMS events marked disabled. */
export function filterCmsEventsForCuSelection(events: CmsEventListItem[]): CmsEventListItem[] {
    return events.filter(isCmsEventEnabled);
}

/** Enabled-only rows for CU Quick settings (unless dev toggle includes disabled). */
export function getSelectableCmsEvents(
    raw: unknown,
    options?: { includeDisabled?: boolean },
): CmsEventListItem[] {
    const all = parseCmsEventListItems(raw);
    return options?.includeDisabled ? all : filterCmsEventsForCuSelection(all);
}

export function findDefaultCmsEventId(events: CmsEventListItem[]): string | null {
    const match = events.find((event) => event.default);
    return match?.id ?? null;
}

/** Enabled catalog fallback: CMS `default` event, else first enabled row, else null. */
export function resolveFallbackEnabledCmsEventId(events: CmsEventListItem[]): string | null {
    const enabled = filterCmsEventsForCuSelection(events);
    if (enabled.length === 0) {
        return null;
    }
    return findDefaultCmsEventId(enabled) ?? enabled[0]?.id ?? null;
}

export function findCmsEventById(
    raw: unknown,
    eventId: string,
): CmsEventListItem | undefined {
    const id = String(eventId || '').trim();
    if (!id) return undefined;
    return parseCmsEventListItems(raw).find((event) => event.id === id);
}

/** Disabled CMS test events are session-only — never persist to user prefs / share bundles. */
export function isPersistableCmsEventSelection(
    cmsEventId: string | null | undefined,
    cmsEvents: unknown,
): boolean {
    if (cmsEventId == null || cmsEventId === '') {
        return true;
    }
    const row = findCmsEventById(cmsEvents, cmsEventId);
    if (!row) {
        return true;
    }
    return isCmsEventEnabled(row);
}

/**
 * Resolve startup/restore selection from stored pref + catalog.
 *
 * A saved event id wins unless that id is in this catalog and disabled.
 * Missing-from-catalog does **not** fall back to the CMS `default` flag —
 * empty or partial snapshots must not overwrite localStorage.
 * No saved pref (`default` mode) → CMS default → first enabled → null.
 * Explicit none (`selectedCmsEventId: null`) stays none.
 */
export function resolveEffectiveCmsEventId(
    events: CmsEventListItem[],
    preference: CmsEventSelectionPreference,
): string | null {
    if (preference.mode === 'none') {
        return null;
    }
    if (preference.mode === 'event') {
        const row = events.find((event) => event.id === preference.eventId);
        if (row && !isCmsEventEnabled(row)) {
            return resolveFallbackEnabledCmsEventId(events);
        }
        return preference.eventId;
    }
    return resolveFallbackEnabledCmsEventId(events);
}
