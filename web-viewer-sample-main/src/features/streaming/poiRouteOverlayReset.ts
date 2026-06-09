import { sendMessage } from './messaging';

export interface PoiRouteOverlayResetDeps {
    clearPoiRouteState: () => void;
    setBirdEyeRoutePoints: (pts: null) => void;
}

/** Stop poi_nav, clear bird-eye route overlay, and reset React POI route state. */
export function resetPoiRouteOverlay(deps: PoiRouteOverlayResetDeps): void {
    deps.clearPoiRouteState();
    deps.setBirdEyeRoutePoints(null);
    try {
        sendMessage('navmeshRouteStop', { routeId: 'poi_nav' });
    } catch {
        /* stream channel */
    }
    try {
        sendMessage('birdEyeRouteClear', {});
    } catch {
        /* stream channel */
    }
}
