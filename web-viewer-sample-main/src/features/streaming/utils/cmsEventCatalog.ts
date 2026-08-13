import type { CmsEventSelectionPreference } from '../../../services/userPrefs/userPrefsStorage';

/** CMS event row from Kit world state (`GET /events` at startup). */
export type CmsEventListItem = {
    id: string;
    /** Plain string or inline locale map from CMS (`{ en, sv, … }`). */
    name: string | Record<string, string>;
    /** True when CMS marks this event as the venue default. */
    default?: boolean;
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
        });
    }
    return out;
}

export function findDefaultCmsEventId(events: CmsEventListItem[]): string | null {
    const match = events.find((event) => event.default);
    return match?.id ?? null;
}

/** Resolve startup/restore selection from stored pref + current catalog. */
export function resolveEffectiveCmsEventId(
    events: CmsEventListItem[],
    preference: CmsEventSelectionPreference,
): string | null {
    if (preference.mode === 'default') {
        return findDefaultCmsEventId(events);
    }
    if (preference.mode === 'none') {
        return null;
    }
    const exists = events.some((event) => event.id === preference.eventId);
    if (exists) {
        return preference.eventId;
    }
    return findDefaultCmsEventId(events);
}
