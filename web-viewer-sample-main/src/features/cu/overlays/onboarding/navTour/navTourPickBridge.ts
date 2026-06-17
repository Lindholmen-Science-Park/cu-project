/** Kit → web pick probe + explicit look-advance for nav tour step 1. */

type PickProbeHandler = (payload: Record<string, unknown>) => void;
type LookAdvanceHandler = () => void;

let pickProbeHandler: PickProbeHandler | null = null;
let lookAdvanceHandler: LookAdvanceHandler | null = null;

export function setNavTourPickProbeHandler(handler: PickProbeHandler | null): void {
    pickProbeHandler = handler;
}

export function setNavTourLookAdvanceHandler(handler: LookAdvanceHandler | null): void {
    lookAdvanceHandler = handler;
}

/** Unwrap { payload: {...} } vs flat pick payloads from the stream bridge. */
export function normalizePickResponsePayload(raw: unknown): Record<string, unknown> | null {
    if (!raw || typeof raw !== 'object') return null;
    const r = raw as Record<string, unknown>;
    const inner = r.payload;
    if (inner && typeof inner === 'object' && !Array.isArray(inner)) {
        return inner as Record<string, unknown>;
    }
    return r;
}

export function dispatchNavTourLookAdvance(): boolean {
    if (!lookAdvanceHandler) return false;
    lookAdvanceHandler();
    return true;
}

export function dispatchNavTourPickProbe(raw: unknown): boolean {
    if (!pickProbeHandler) return false;
    const payload = normalizePickResponsePayload(raw);
    if (!payload) return false;
    const intent = String(payload.intent || '');
    if (intent !== 'navTourProbe') return false;
    pickProbeHandler(payload);
    return true;
}

/** True only when Kit tagged the hit or the resolved prim path is under /World/Saga. */
export function isSagaPickHit(payload: Record<string, unknown>): boolean {
    if (payload.navTourSagaHit === true) return true;

    const hit = payload.hit;
    if (!hit || typeof hit !== 'object') return false;
    const h = hit as Record<string, unknown>;

    const path = String(h.primPath || h.colliderPrimPath || h.bodyPrimPath || '');
    if (path.includes('/Saga')) return true;

    return String(h.primName || '') === 'Saga';
}
