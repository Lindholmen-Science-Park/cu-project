import type { TFunction } from 'i18next';
import { sendMessage } from '../../streaming/messaging';
import type { ForceActivatePoiOpts } from '../../streaming/hooks/navigationHandlers/usePoiNavigation';
import { resetPoiRouteOverlay } from '../../streaming/poiRouteOverlayReset';
import type { CameraType } from '../../streaming/types';
import type { VenueMapMarker } from './venueMapTypes';

export interface VenueMapNavContext {
    t: TFunction;
    currentCamera: CameraType;
    handlePoiGetDirections: (primPath: string, key: string, displayName?: string | null) => void;
    forceActivatePoiRoute: (primPath: string, key: string, opts?: ForceActivatePoiOpts) => void;
    handlePoiTeleport: (primPath: string, options?: { transitionMessageKey?: string }) => void;
    clearPoiRouteState: () => void;
    setBirdEyeRoutePoints: (pts: null) => void;
}

export function onVenueMapSheetOpenBirdEye(marker: VenueMapMarker): void {
    if (!marker.primPath) return;
    try {
        sendMessage('birdEyePinShowAtPrim', { primPath: marker.primPath });
    } catch {
        /* ignore */
    }
}

export function onVenueMapSheetCloseBirdEye(): void {
    try {
        sendMessage('birdEyePinDismiss', {});
    } catch {
        /* ignore */
    }
}

export function runVenueMapGetDirections(
    marker: VenueMapMarker,
    title: string,
    nav: VenueMapNavContext,
): void {
    const { primPath, poiId } = marker;
    if (!primPath || !poiId) return;

    if (nav.currentCamera === 'bird_eye') {
        resetPoiRouteOverlay(nav);
        nav.forceActivatePoiRoute(primPath, poiId, {
            source: 'mapMarker',
            displayLabel: title,
            useNavmeshPoiTeleport: true,
        });
        return;
    }

    resetPoiRouteOverlay(nav);
    nav.handlePoiGetDirections(primPath, poiId, title);
}

export function runVenueMapTeleport(marker: VenueMapMarker, nav: VenueMapNavContext): void {
    const { primPath } = marker;
    if (!primPath) return;
    resetPoiRouteOverlay(nav);
    nav.handlePoiTeleport(primPath);
}
