type ViewTransitionProgressPhase = 'idle' | 'fadeOut' | 'solid' | 'complete' | 'fadeIn';

/** Kit `loading.phase` ids → baseline 0–100 (see stage_loading_phase.py). */
const KIT_PHASE_PROGRESS: Record<string, number> = {
    idle: 0,
    connecting: 6,
    opening_stage: 10,
    loading: 12,
    loading_assets: 18,
    initializing: 48,
    ready_for_player: 64,
    player_initializing: 70,
    preparing_lights: 82,
    preparing_navmesh: 94,
    finalizing_world: 98,
    waiting: 14,
    ready: 100,
};

/** Message keywords when phase id is stale or generic. */
const MESSAGE_PROGRESS_HINTS: ReadonlyArray<{ pattern: RegExp; progress: number }> = [
    { pattern: /preparing navmesh/i, progress: 94 },
    { pattern: /finalizing world/i, progress: 98 },
    { pattern: /loading event content/i, progress: 98 },
    { pattern: /preparing lights/i, progress: 82 },
    { pattern: /preparing player/i, progress: 64 },
    { pattern: /initializing simulation/i, progress: 48 },
    { pattern: /preparing scene/i, progress: 28 },
    { pattern: /loading assets/i, progress: 18 },
    { pattern: /opening scene/i, progress: 10 },
    { pattern: /syncing with kit/i, progress: 8 },
];

function parseFrameSubProgress(
    message: string,
    phase: string,
): number | null {
    const frameMatch = message.match(/\((\d+)\/(\d+)\)/);
    if (!frameMatch) return null;
    const i = Number.parseInt(frameMatch[1], 10);
    const n = Number.parseInt(frameMatch[2], 10);
    if (!Number.isFinite(i) || !Number.isFinite(n) || n <= 0) return null;

    if (phase === 'loading_assets' || /preparing scene/i.test(message)) {
        return 18 + (38 - 18) * (i / n);
    }
    if (phase === 'initializing' || /initializing simulation/i.test(message)) {
        return 48 + (62 - 48) * (i / n);
    }
    return null;
}

/**
 * Map Kit loading.phase (+ message text / frame counters) to bar fill.
 */
export function progressFromKitLoadingPhase(phase: string, message?: string): number {
    let progress = KIT_PHASE_PROGRESS[phase] ?? 8;

    if (message) {
        const framed = parseFrameSubProgress(message, phase);
        if (framed !== null) progress = Math.max(progress, framed);

        for (const { pattern, progress: hint } of MESSAGE_PROGRESS_HINTS) {
            if (pattern.test(message)) progress = Math.max(progress, hint);
        }
    }

    return progress;
}

export function progressFromViewTransitionPhase(
    phase: ViewTransitionProgressPhase,
    solidCreep: number,
): number {
    switch (phase) {
        case 'fadeOut':
            return 6;
        case 'solid':
            return solidCreep;
        case 'complete':
        case 'fadeIn':
            return 100;
        default:
            return 0;
    }
}

/** Kit phases that must not be downgraded by ui.ready retry bookkeeping. */
export const KIT_BOOT_PHASES = new Set([
    'opening_stage',
    'loading_assets',
    'initializing',
    'ready_for_player',
    'player_initializing',
    'preparing_lights',
    'preparing_navmesh',
    'finalizing_world',
    'ready',
]);

/** WebRTC boot maps to 4–35% of the full boot bar. */
export function progressWebRtcBootSlice(text: string): number {
    const raw = progressFromStreamBootText(text);
    const t = Math.max(0, Math.min(1, (raw - 6) / 34));
    return 4 + t * 31;
}

/** Kit scene load maps to 35–100% of the full boot bar. */
export function progressKitBootSlice(phase: string, message?: string): number {
    const raw = progressFromKitLoadingPhase(phase, message);
    const t = Math.max(0, Math.min(1, raw / 100));
    return 35 + t * 65;
}

/**
 * Single continuous 0–100 target for the full initial boot (connect + scene load).
 */
export function progressForBootSession(input: {
    streamReady: boolean;
    sceneLoading: boolean;
    loadingText: string;
    phase: string;
    message?: string;
}): number {
    const { streamReady, sceneLoading, loadingText, phase, message } = input;

    if (!streamReady) {
        return progressWebRtcBootSlice(loadingText);
    }

    if (sceneLoading) {
        return progressKitBootSlice(phase, message);
    }

    return 100;
}

/** WebRTC boot before streamReady — coarse steps from status copy. */
export function progressFromStreamBootText(text: string): number {
    const lower = text.toLowerCase();
    if (lower.includes('failed') || lower.includes('timeout')) return 6;
    if (lower.includes('retry')) return 10;
    if (lower.includes('connected')) return 40;
    if (lower.includes('syncing')) return 12;
    if (lower.includes('connecting') || lower.includes('user')) return 8;
    return 6;
}
