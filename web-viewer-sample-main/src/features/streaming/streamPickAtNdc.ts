import type { NavTourStep } from '../cu/overlays/onboarding/navTour/navTourConstants';
import { resetBirdEyeOverviewMotion } from './birdEyeOverviewMotionStore';
import { beginBirdEyePinPlacing } from './birdEyePinPlacingStore';
import { clientPointToNdc, computeVideoContentRect } from './overlays/overlayUtils';

export type StreamPickContext = {
    sendCustomMessage: (eventType: string, payload: Record<string, unknown>) => void;
    nextClickPlacesMarker: boolean;
    nextClickPlacesIncident: boolean;
    nextClickPlacesCamera: boolean;
    incidentSizePreset: '1x1' | '2x2' | '2x1';
    incidentShape: 'cube' | 'cone' | 'torus';
    onMarkerClickConsumed?: () => void;
    onIncidentClickConsumed?: () => void;
    onCameraClickConsumed?: () => void;
    pointClickEnabled: boolean;
    osmNavigateActive: boolean;
    osmRouteOverlayActive: boolean;
    isBirdEye: boolean;
    birdEyeRouteActive: boolean;
    activeFixedCamera: string | null;
    usdEditIntent: string | null;
    copyLocationCoordinatesIntent: string | null;
    navTourStep: NavTourStep | null;
};

/**
 * Dispatch the same pick intents as a tap on `#remote-video` at normalized device coords.
 */
export function dispatchStreamPickAtNdc(
    ctx: StreamPickContext,
    ndcX: number,
    ndcY: number,
): void {
    const base = `${Date.now()}_${Math.random().toString(16).slice(2)}`;
    const { sendCustomMessage } = ctx;
    const isViewingPlacedCam = ctx.activeFixedCamera?.startsWith('placed_cam_');

    if (ctx.copyLocationCoordinatesIntent) {
        sendCustomMessage('younite.pick.request', {
            requestId: `copyLocCoords_${base}`,
            intent: ctx.copyLocationCoordinatesIntent,
            ndcX,
            ndcY,
        });
        return;
    }
    if (ctx.usdEditIntent) {
        sendCustomMessage('younite.pick.request', {
            requestId: `usdEdit_${base}`,
            intent: ctx.usdEditIntent,
            ndcX,
            ndcY,
        });
        return;
    }
    if (ctx.nextClickPlacesCamera) {
        sendCustomMessage('younite.pick.request', {
            requestId: `cam_${base}`,
            intent: 'cameraPlacement',
            ndcX,
            ndcY,
            cameraYaw: 0,
            cameraPitch: -15,
        });
        ctx.onCameraClickConsumed?.();
        return;
    }
    if (isViewingPlacedCam) {
        return;
    }
    if (ctx.nextClickPlacesMarker || ctx.nextClickPlacesIncident) {
        if (ctx.nextClickPlacesMarker) {
            sendCustomMessage('younite.pick.request', {
                requestId: `marker_${base}`,
                intent: 'marker',
                ndcX,
                ndcY,
            });
            ctx.onMarkerClickConsumed?.();
        }
        if (ctx.nextClickPlacesIncident) {
            const sizeLookup: Record<string, { width: number; depth: number }> = {
                '1x1': { width: 1.0, depth: 1.0 },
                '2x2': { width: 2.0, depth: 2.0 },
                '2x1': { width: 2.0, depth: 1.0 },
            };
            const dims = sizeLookup[ctx.incidentSizePreset] || sizeLookup['1x1'];
            sendCustomMessage('younite.pick.request', {
                requestId: `incident_${base}`,
                intent: 'incident',
                ndcX,
                ndcY,
                incidentWidth: dims.width,
                incidentDepth: dims.depth,
                incidentShape: ctx.incidentShape,
            });
            ctx.onIncidentClickConsumed?.();
        }
        return;
    }
    if (ctx.osmNavigateActive) {
        sendCustomMessage('younite.pick.request', {
            requestId: `osmnav_${base}`,
            intent: 'osmNavigate',
            ndcX,
            ndcY,
        });
        return;
    }
    if (ctx.osmRouteOverlayActive && ctx.pointClickEnabled && !ctx.isBirdEye) {
        sendCustomMessage('younite.pick.request', {
            requestId: `osmrouteoverlay_${base}`,
            intent: 'osmRouteOverlayMarker',
            ndcX,
            ndcY,
            allowNavigation: true,
        });
        return;
    }
    if (ctx.navTourStep === 'interact') {
        sendCustomMessage('younite.pick.request', {
            requestId: `pc_${base}`,
            intent: 'pointClick',
            ndcX,
            ndcY,
            allowNavigation: false,
            navTourInteract: true,
        });
        return;
    }
    if (ctx.isBirdEye) {
        if (ctx.birdEyeRouteActive) {
            return;
        }
        sendCustomMessage('younite.pick.request', {
            requestId: `bep_${base}`,
            intent: 'birdEyePin',
            ndcX,
            ndcY,
        });
        beginBirdEyePinPlacing();
        // Cancel a tap/touch pulse so pins stay visible under the placing
        // overlay until the sheet opens and cinematic framing hides them.
        resetBirdEyeOverviewMotion();
        return;
    }
    sendCustomMessage('younite.pick.request', {
        requestId: `pc_${base}`,
        intent: 'pointClick',
        ndcX,
        ndcY,
        allowNavigation: ctx.pointClickEnabled,
    });
}

/** Map a client-pixel tap on `#remote-video` to NDC and dispatch the same pick intents. */
export function dispatchStreamPickAtClient(
    ctx: StreamPickContext,
    video: HTMLVideoElement,
    clientX: number,
    clientY: number,
): void {
    const contentRect = computeVideoContentRect(video);
    if (!contentRect) return;
    const { ndcX, ndcY } = clientPointToNdc(contentRect, clientX, clientY);
    dispatchStreamPickAtNdc(ctx, ndcX, ndcY);
}
