import type { TFunction } from 'i18next';
import { sendMessage } from '../../streaming/messaging';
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

function clearBookmarkRoutes(nav: BookmarkNavContext): void {
    nav.clearPoiRouteState();
    nav.setBirdEyeRoutePoints(null);
    try {
        sendMessage('navmeshRouteStop', { routeId: 'poi_nav' });
    } catch {
        /* ignore */
    }
    try {
        sendMessage('birdEyeRouteClear', {});
    } catch {
        /* ignore */
    }
}

function pinTeleportPayload(worldPos: Vec3, entry: BookmarkEntry): Record<string, unknown> {
    const payload: Record<string, unknown> = {
        x: worldPos.x,
        y: worldPos.y,
        z: worldPos.z,
        viewType: 'firstPerson',
        skipGroundSnap: true,
    };
    if (typeof entry.camRotY === 'number' && Number.isFinite(entry.camRotY)) {
        payload.restoreFpView = true;
        payload.bodyRotX = entry.bodyRotX ?? 0;
        payload.bodyRotY = entry.bodyRotY ?? 0;
        payload.bodyRotZ = entry.bodyRotZ ?? 0;
        payload.camRotX = entry.camRotX ?? 0;
        payload.camRotY = entry.camRotY;
    }
    return payload;
}

export function bookmarkCanNavigate(entry: BookmarkEntry): boolean {
    return bookmarkWorldPos(entry) !== undefined;
}

export function runBookmarkGetDirections(entry: BookmarkEntry, nav: BookmarkNavContext): void {
    const worldPos = bookmarkWorldPos(entry);
    if (!worldPos) return;

    clearBookmarkRoutes(nav);
    nav.forceActivatePinRoute({
        id: entry.id,
        title: entry.name,
        worldPos,
    });
}

export function runBookmarkTeleport(entry: BookmarkEntry, nav: BookmarkNavContext): void {
    const worldPos = bookmarkWorldPos(entry);
    if (!worldPos) return;

    clearBookmarkRoutes(nav);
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
