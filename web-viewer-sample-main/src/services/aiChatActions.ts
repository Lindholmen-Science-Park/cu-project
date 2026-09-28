import type { TFunction } from 'i18next';
import { formatTimeOfDayLabelHh, settingsLanguageLabel } from '../features/cu/constants';
import { settingsLanguageIdForAiLang } from './applyCuLanguageChange';
export const AI_CHAT_SETTINGS = [
    'envVolume',
    'textSizePct',
    'cameraHeight',
    'timeOfDayMinutes',
    'peopleVisible',
    'app_language',
    'selected_event_id',
] as const;

export type AiChatSetting = (typeof AI_CHAT_SETTINGS)[number];

export type AiChatActionName = 'propose_setting_change' | 'show_setting_control' | 'propose_find';

export type AiChatFindKind = 'seat' | 'toilet' | 'quietArea';

export type AiChatActionStatus = 'pending' | 'applied';

export type AiChatActionEntry = {
    action: AiChatActionName;
    payload: Record<string, unknown>;
    status?: AiChatActionStatus;
};

function coerceBoolean(value: unknown): unknown {
    if (value === true || value === false) return value;
    if (typeof value === 'string') {
        const low = value.trim().toLowerCase();
        if (low === 'true') return true;
        if (low === 'false') return false;
    }
    return value;
}

const SETTING_SET = new Set<string>(AI_CHAT_SETTINGS);
const FIND_KINDS = new Set<string>(['seat', 'toilet', 'quietArea']);
const CAMERA_HEIGHTS = new Set([1, 1.2, 1.4, 1.7, 1.95]);
const TIME_MINUTES = new Set([
    0, 480, 540, 600, 660, 720, 780, 840, 900, 960,
    1020, 1080, 1140, 1200, 1260, 1320, 1380,
]);

export function parseAiChatActions(raw: unknown): AiChatActionEntry[] {
    if (typeof raw === 'string') {
        try {
            raw = JSON.parse(raw);
        } catch {
            return [];
        }
    }
    if (!Array.isArray(raw)) return [];
    const out: AiChatActionEntry[] = [];
    for (const item of raw) {
        if (!item || typeof item !== 'object') continue;
        const action = String((item as { action?: unknown }).action || '').trim();
        const payload = (item as { payload?: unknown }).payload;
        if (
            (action !== 'propose_setting_change'
                && action !== 'show_setting_control'
                && action !== 'propose_find')
            || !payload
            || typeof payload !== 'object'
        ) {
            continue;
        }
        const record = { ...(payload as Record<string, unknown>) };
        if (action === 'propose_find') {
            if (!FIND_KINDS.has(String(record.kind || ''))) continue;
        } else if (!SETTING_SET.has(String(record.setting || ''))) {
            continue;
        } else if (action === 'propose_setting_change' && !('to' in record)) {
            continue;
        }
        if (record.setting === 'peopleVisible') {
            if ('from' in record) record.from = coerceBoolean(record.from);
            if ('to' in record) record.to = coerceBoolean(record.to);
        }
        out.push({ action, payload: record, status: 'pending' });
        if (out.length >= 17) break;
    }
    return out;
}

export function actionSetting(entry: AiChatActionEntry): AiChatSetting | null {
    const setting = String(entry.payload.setting || '');
    return SETTING_SET.has(setting) ? setting as AiChatSetting : null;
}

export function findKind(entry: AiChatActionEntry): AiChatFindKind | null {
    const kind = String(entry.payload.kind || '');
    return FIND_KINDS.has(kind) ? kind as AiChatFindKind : null;
}

export type SeatFindPrefillInput = {
    section: string;
    row: string;
    seat: string;
    mode: 'walking' | 'wheelchair' | null;
};

function numericSeatToken(raw: unknown): string {
    const text = String(raw ?? '').trim();
    if (!/^\d+$/.test(text)) return text;
    return String(parseInt(text, 10));
}

/** Section, row, and seat for Find my seat. Null when any of the three is missing. */
export function seatFindPrefillFromPayload(payload: Record<string, unknown>): SeatFindPrefillInput | null {
    const section = String(payload.section ?? '').replace(/[^\p{L}]/gu, '').slice(0, 1).toUpperCase();
    const row = numericSeatToken(payload.row);
    const seatRaw = numericSeatToken(payload.seat);
    const seat = /^[rR]\d+$/.test(seatRaw) ? String(parseInt(seatRaw.slice(1), 10)) : seatRaw;
    if (!section || !row || !seat) return null;
    const modeRaw = String(payload.mode ?? '').trim().toLowerCase();
    const mode = modeRaw === 'walk' || modeRaw === 'walking'
        ? 'walking'
        : modeRaw === 'wheelchair'
            ? 'wheelchair'
            : null;
    return { section, row, seat, mode };
}

export type AiChatSettingSnapshot = {
    envVolume: number;
    textSizePct: number;
    cameraHeight: number;
    timeOfDayMinutes: number;
    peopleVisible: boolean;
    appLanguage: string;
    selectedEventId: string | null;
};

export function currentSettingValue(
    setting: AiChatSetting,
    snapshot: AiChatSettingSnapshot,
): unknown {
    switch (setting) {
        case 'envVolume': return snapshot.envVolume;
        case 'textSizePct': return snapshot.textSizePct;
        case 'cameraHeight': return snapshot.cameraHeight;
        case 'timeOfDayMinutes': return snapshot.timeOfDayMinutes;
        case 'peopleVisible': return snapshot.peopleVisible;
        case 'app_language': return snapshot.appLanguage;
        case 'selected_event_id': return snapshot.selectedEventId;
        default: return undefined;
    }
}

export function settingValuesEqual(setting: AiChatSetting, proposal: unknown, current: unknown): boolean {
    if (setting === 'peopleVisible') return proposal === current && typeof proposal === 'boolean';
    if (setting === 'app_language') return String(proposal || '') === String(current || '');
    if (setting === 'selected_event_id') {
        const left = proposal == null || proposal === '' ? null : String(proposal);
        const right = current == null || current === '' ? null : String(current);
        return left === right;
    }
    const left = Number(proposal);
    const right = Number(current);
    return Number.isFinite(left) && Number.isFinite(right) && left === right;
}

export function isProposalTargetValid(setting: AiChatSetting, value: unknown, eventIds: ReadonlySet<string>): boolean {
    if (setting === 'envVolume') {
        const n = Number(value);
        return Number.isInteger(n) && n >= 0 && n <= 100;
    }
    if (setting === 'textSizePct') {
        const n = Number(value);
        return Number.isInteger(n) && n >= 85 && n <= 115;
    }
    if (setting === 'cameraHeight') return CAMERA_HEIGHTS.has(Number(value));
    if (setting === 'timeOfDayMinutes') return TIME_MINUTES.has(Number(value));
    if (setting === 'peopleVisible') return value === true || value === false;
    if (setting === 'app_language') return value === 'en' || value === 'sv';
    if (setting === 'selected_event_id') return typeof value === 'string' && eventIds.has(value);
    return false;
}

function formatCamera(value: unknown): string {
    const n = Number(value);
    return Number.isFinite(n) ? String(n) : '';
}

export function proposalLabels(
    t: TFunction,
    setting: AiChatSetting,
    value: unknown,
    eventLabel: string,
): { button: string; receipt: string } | null {
    if (setting === 'envVolume') {
        const n = Number(value);
        if (!Number.isFinite(n)) return null;
        return {
            button: t('avatar.setVolume', { value: n }),
            receipt: t('avatar.volumeIs', { value: n }),
        };
    }
    if (setting === 'textSizePct') {
        const n = Number(value);
        if (!Number.isFinite(n)) return null;
        return {
            button: t('avatar.setTextSize', { value: n }),
            receipt: t('avatar.textSizeIs', { value: n }),
        };
    }
    if (setting === 'cameraHeight') {
        const label = formatCamera(value);
        if (!label) return null;
        return {
            button: t('avatar.setCameraHeight', { value: label }),
            receipt: t('avatar.cameraHeightIs', { value: label }),
        };
    }
    if (setting === 'timeOfDayMinutes') {
        const n = Number(value);
        if (!Number.isFinite(n)) return null;
        const clock = formatTimeOfDayLabelHh(n);
        return {
            button: t('avatar.setTimeOfDay', { value: clock }),
            receipt: t('avatar.timeOfDayIs', { value: clock }),
        };
    }
    if (setting === 'peopleVisible') {
        if (value !== true && value !== false) return null;
        return value
            ? { button: t('avatar.showPeople'), receipt: t('avatar.peopleShown') }
            : { button: t('avatar.hidePeople'), receipt: t('avatar.peopleHidden') };
    }
    if (setting === 'app_language') {
        const id = settingsLanguageIdForAiLang(String(value || ''));
        if (!id) return null;
        const name = settingsLanguageLabel(id);
        return {
            button: t('avatar.setLanguage', { value: name }),
            receipt: t('avatar.languageIs', { value: name }),
        };
    }
    if (setting === 'selected_event_id') {
        if (!eventLabel) return null;
        return {
            button: t('avatar.setEvent', { value: eventLabel }),
            receipt: t('avatar.eventIs', { value: eventLabel }),
        };
    }
    return null;
}

/** Settings proposed or shown again in a later message. Earlier buttons for those settings are stale. */
export function supersededSettings(messages: Array<{ chatActions?: AiChatActionEntry[] }>, index: number): Set<string> {
    const settings = new Set<string>();
    for (let later = index + 1; later < messages.length; later += 1) {
        for (const entry of messages[later]?.chatActions ?? []) {
            if (entry.action !== 'propose_setting_change' && entry.action !== 'show_setting_control') continue;
            const setting = actionSetting(entry);
            if (setting) settings.add(setting);
        }
    }
    return settings;
}
