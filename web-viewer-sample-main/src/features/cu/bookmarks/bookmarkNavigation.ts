import type { TFunction } from 'i18next';
import { sendMessage } from '../../streaming/messaging';
import { buildPinTeleportPayload } from '../../streaming/pinTeleport';
import { resetPoiRouteOverlay } from '../../streaming/poiRouteOverlayReset';
import { beginViewTransition } from '../../streaming/viewTransition';
import type { CameraType } from '../../streaming/types';
import type { BookmarkEntry, Vec3 } from './bookmarkTypes';

export interface BookmarkNavContext {
    t: TFunction;
    currentCamera: CameraType;
    setCurrentCamera: (camera: CameraType) => void;
    clearPoiRouteState: () => void;
    setBirdEyeRoutePoints: (pts: null) => void;
    forceActivatePinRoute: (args: {
        id: string;
        title: string;
        worldPos: { x: number; y: number; z: number };
    }) => void;
}

function bookmarkWorldPos(entry: BookmarkEntry): Vec3 | undefined {
    const { worldPos } = entry;
    if (!worldPos) return undefined;
    const { x, y, z } = worldPos;
    if (!Number.isFinite(x) || !Number.isFinite(y) || !Number.isFinite(z)) return undefined;
    return { x, y, z };
}

function pinTeleportPayload(worldPos: Vec3, entry: BookmarkEntry): Record<string, unknown> {
    const restoreView =
        typeof entry.camRotY === 'number' && Number.isFinite(entry.camRotY);
    return buildPinTeleportPayload(worldPos, restoreView
        ? {
            restoreFpView: true,
            bodyRotX: entry.bodyRotX,
            bodyRotY: entry.bodyRotY,
            bodyRotZ: entry.bodyRotZ,
            camRotX: entry.camRotX,
            camRotY: entry.camRotY,
        }
        : {});
}

export function bookmarkCanNavigate(entry: BookmarkEntry): boolean {
    return bookmarkWorldPos(entry) !== undefined;
}

export function runBookmarkGetDirections(entry: BookmarkEntry, nav: BookmarkNavContext): void {
    const worldPos = bookmarkWorldPos(entry);
    if (!worldPos) return;

    resetPoiRouteOverlay(nav);
    nav.forceActivatePinRoute({
        id: entry.id,
        title: entry.name,
        worldPos,
    });
}

export function runBookmarkTeleport(entry: BookmarkEntry, nav: BookmarkNavContext): void {
    const worldPos = bookmarkWorldPos(entry);
    if (!worldPos) return;

    resetPoiRouteOverlay(nav);
    const payload = pinTeleportPayload(worldPos, entry);

    if (nav.currentCamera === 'bird_eye') {
        beginViewTransition({
            target: 'firstPerson',
            message: nav.t('streaming.switchingFirstPerson'),
            onFadeOutComplete: () => {
                try {
                    sendMessage('pinTeleport', payload);
                    nav.setCurrentCamera('first_person');
                } catch {
                    /* ignore */
                }
            },
        });
        return;
    }

    try {
        sendMessage('pinTeleport', payload);
    } catch {
        /* ignore */
    }
}
