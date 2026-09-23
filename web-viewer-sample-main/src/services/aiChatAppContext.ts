import {
    CU_CAMERA_CHARACTER_TO_EYE_OFFSET_M,
    CU_CAMERA_HEIGHT_STEPS,
    CU_SLIDER_MAX_MINUTES,
    DEFAULT_TIME_OF_DAY_MINUTES,
    cameraHeightToM,
} from '../features/cu/constants';
import { getSelectableCmsEvents } from '../features/streaming/utils/cmsEventCatalog';

/** Persona id the chat API expects for Saga. */
export const SAGA_PERSONA_ID = 'saga_local_hero';

const SAGA_AVATAR_IDS = new Set(['saga', 'avatar_saga', 'saga_local_hero']);

/** Slider labels in metres. The API wants these, not eye height. */
const DISPLAYED_CAMERA_HEIGHTS_M = [1, 1.2, 1.4, 1.7, 1.95] as const;

/** Whole hours from 08:00 through 23:00, then 00:00 as 0. */
const TIME_OF_DAY_MINUTES = [
    480, 540, 600, 660, 720, 780, 840, 900, 960,
    1020, 1080, 1140, 1200, 1260, 1320, 1380, 0,
] as const;

const MAX_EVENTS = 50;

export type AiChatEventRef = {
    id: string;
    name: { sv: string; en: string };
};

/**
 * Settings snapshot sent on every chat turn. Field names are the HTTP body
 * names and are case-sensitive. The agent keeps none of this between turns.
 */
export type AiChatAppContext = {
    persona_id?: string;
    envVolume: number;
    textSizePct: number;
    cameraHeight: number;
    timeOfDayMinutes: number;
    peopleVisible: boolean;
    /** CMS event id, or `null` once the catalog is loaded and nothing is selected. */
    selected_event_id?: string | null;
    events?: AiChatEventRef[];
};

export function personaIdForAvatar(avatarId: string | undefined | null): string | undefined {
    const id = String(avatarId || '').trim().toLowerCase();
    return SAGA_AVATAR_IDS.has(id) ? SAGA_PERSONA_ID : undefined;
}

function clampInt(n: number, min: number, max: number, fallback: number): number {
    if (!Number.isFinite(n)) return fallback;
    return Math.min(max, Math.max(min, Math.round(n)));
}

/** Nominal standing height for the nearest camera-height tick. */
export function displayedCameraHeightM(eyeHeightM: number): number {
    const displayed = cameraHeightToM(eyeHeightM) + CU_CAMERA_CHARACTER_TO_EYE_OFFSET_M;
    let best: number = DISPLAYED_CAMERA_HEIGHTS_M[3];
    let bestDist = Infinity;
    for (const label of DISPLAYED_CAMERA_HEIGHTS_M) {
        const dist = Math.abs(label - displayed);
        if (dist < bestDist) {
            bestDist = dist;
            best = label;
        }
    }
    return best;
}

/** Nearest allowed whole hour. Midnight is 0, including a slider value of 1440. */
export function snapTimeOfDayMinutes(raw: number): number {
    if (!Number.isFinite(raw)) return DEFAULT_TIME_OF_DAY_MINUTES;
    let mins = Math.round(raw);
    if (mins === CU_SLIDER_MAX_MINUTES) mins = 0;
    mins = ((mins % 1440) + 1440) % 1440;
    let best: number = DEFAULT_TIME_OF_DAY_MINUTES;
    let bestDist = Infinity;
    for (const candidate of TIME_OF_DAY_MINUTES) {
        let dist = Math.abs(mins - candidate);
        if (candidate === 0) dist = Math.min(dist, Math.abs(mins - 1440));
        if (dist < bestDist) {
            bestDist = dist;
            best = candidate;
        }
    }
    return best;
}

function bilingualName(name: string | Record<string, string>): { sv: string; en: string } | null {
    if (typeof name === 'string') {
        const text = name.trim();
        return text ? { sv: text, en: text } : null;
    }
    const sv = String(name.sv || '').trim();
    const en = String(name.en || '').trim();
    const fallback = sv || en || Object.values(name).find((value) => value.trim())?.trim() || '';
    if (!fallback) return null;
    return { sv: sv || fallback, en: en || fallback };
}

export function buildAiChatAppContext(input: {
    avatarId: string;
    envVolume: number;
    textSizePct: number;
    cameraHeightM: number;
    timeOfDayMinutes: number;
    peopleVisible: boolean;
    cmsCatalogSynced: boolean;
    cmsEvents: unknown;
    selectedCmsEventId: string | null;
}): AiChatAppContext {
    const context: AiChatAppContext = {
        envVolume: clampInt(input.envVolume, 0, 100, 70),
        textSizePct: clampInt(input.textSizePct, 85, 115, 100),
        cameraHeight: displayedCameraHeightM(input.cameraHeightM),
        timeOfDayMinutes: snapTimeOfDayMinutes(input.timeOfDayMinutes),
        peopleVisible: input.peopleVisible === true,
    };
    const personaId = personaIdForAvatar(input.avatarId);
    if (personaId) context.persona_id = personaId;

    if (!input.cmsCatalogSynced) return context;

    const events: AiChatEventRef[] = [];
    for (const event of getSelectableCmsEvents(input.cmsEvents)) {
        const name = bilingualName(event.name);
        if (!name) continue;
        events.push({ id: event.id, name });
        if (events.length >= MAX_EVENTS) break;
    }
    context.events = events;

    const selected = String(input.selectedCmsEventId || '').trim();
    context.selected_event_id = selected && events.some((event) => event.id === selected)
        ? selected
        : null;
    return context;
}

/** Eye height in metres for a displayed camera-height label, or null if it is not a tick. */
export function eyeHeightMForDisplayedCamera(displayedM: number): number | null {
    if (!Number.isFinite(displayedM)) return null;
    let bestIndex = 3;
    let bestDist = Infinity;
    DISPLAYED_CAMERA_HEIGHTS_M.forEach((label, index) => {
        const dist = Math.abs(label - displayedM);
        if (dist < bestDist) {
            bestDist = dist;
            bestIndex = index;
        }
    });
    if (bestDist > 0.02) return null;
    return CU_CAMERA_HEIGHT_STEPS[bestIndex].cameraHeight;
}
