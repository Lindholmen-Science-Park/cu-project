/**
 * Office-demo single-viewer lease via supervisor claim API (Vite proxies /api/viewer-slot).
 * Soft-fails open when the API is unreachable or slow (plain local startstream / wedged proxy).
 */

const STORAGE_KEY = 'goteverse.viewerSlot.clientId';
const API_BASE = '/api/viewer-slot';
const HEARTBEAT_MS = 20000;
/** Never block the stream UI on a hung Vite→5174 proxy. */
const CLAIM_TIMEOUT_MS = 2500;

export type ViewerSlotClaimResult = 'held' | 'occupied' | 'unavailable';

let heartbeatTimer: number | null = null;
let pageHideBound = false;

function getOrCreateClientId(): string {
    try {
        const existing = sessionStorage.getItem(STORAGE_KEY);
        if (existing) return existing;
        const id = `viewer_${Date.now().toString(36)}_${Math.random().toString(36).slice(2, 10)}`;
        sessionStorage.setItem(STORAGE_KEY, id);
        return id;
    } catch {
        return `viewer_${Date.now().toString(36)}_${Math.random().toString(36).slice(2, 10)}`;
    }
}

async function postSlot(path: string, clientId: string, timeoutMs?: number): Promise<Response | null> {
    const ctrl = typeof AbortController !== 'undefined' ? new AbortController() : null;
    const timer =
        ctrl && timeoutMs && timeoutMs > 0
            ? window.setTimeout(() => ctrl.abort(), timeoutMs)
            : null;
    try {
        return await fetch(`${API_BASE}${path}`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ clientId }),
            cache: 'no-store',
            ...(ctrl ? { signal: ctrl.signal } : {}),
        });
    } catch {
        return null;
    } finally {
        if (timer != null) window.clearTimeout(timer);
    }
}

export function getViewerSlotClientId(): string {
    return getOrCreateClientId();
}

export async function claimViewerSlot(): Promise<ViewerSlotClaimResult> {
    const clientId = getOrCreateClientId();
    const res = await postSlot('/claim', clientId, CLAIM_TIMEOUT_MS);
    if (!res) return 'unavailable';
    if (res.status === 409) return 'occupied';
    if (!res.ok) return 'unavailable';
    return 'held';
}

export async function releaseViewerSlot(): Promise<void> {
    stopViewerSlotHeartbeat();
    const clientId = getOrCreateClientId();
    await postSlot('/release', clientId, CLAIM_TIMEOUT_MS);
}

export function startViewerSlotHeartbeat(): void {
    stopViewerSlotHeartbeat();
    const clientId = getOrCreateClientId();
    const tick = () => {
        void postSlot('/heartbeat', clientId, CLAIM_TIMEOUT_MS);
    };
    tick();
    heartbeatTimer = window.setInterval(tick, HEARTBEAT_MS);
    ensurePageHideRelease();
}

export function stopViewerSlotHeartbeat(): void {
    if (heartbeatTimer != null) {
        window.clearInterval(heartbeatTimer);
        heartbeatTimer = null;
    }
}

function ensurePageHideRelease(): void {
    if (pageHideBound || typeof window === 'undefined') return;
    pageHideBound = true;
    const onHide = () => {
        stopViewerSlotHeartbeat();
        const clientId = getOrCreateClientId();
        const body = JSON.stringify({ clientId });
        try {
            if (navigator.sendBeacon) {
                navigator.sendBeacon(
                    `${API_BASE}/release`,
                    new Blob([body], { type: 'application/json' }),
                );
                return;
            }
        } catch {
            /* fall through */
        }
        void postSlot('/release', clientId, CLAIM_TIMEOUT_MS);
    };
    window.addEventListener('pagehide', onHide);
    window.addEventListener('beforeunload', onHide);
}
