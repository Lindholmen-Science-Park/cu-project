import type { TFunction } from 'i18next';
import { sendMessage } from '../../streaming/messaging';
import { beginViewTransition } from '../../streaming/viewTransition';
import type { BookmarkEntry } from './bookmarkTypes';

export interface BookmarkNavContext {
    t: TFunction;
    currentCamera: string;
    setCurrentCamera: (cam: string) => void;
    clearPoiRouteState: () => void;
    setBirdEyeRoutePoints: (pts: null) => void;
    forceActivatePinRoute: (args: {
        id: string;
        title: string;
        worldPos: { x: number; y: number; z: number };
    }) => void;
    forceActivatePoiRoute: (
        primPath: string,
        key: string,
        opts: {
            source: 'search' | 'mapMarker';
            displayLabel: string;
            useNavmeshPoiTeleport?: boolean;
        },
    ) => void;
    handlePoiTeleport: (primPath: string) => void;
}

export function bookmarkCanGetDirections(entry: BookmarkEntry): boolean {
    return !!(entry.worldPos || entry.primPath);
}

export function bookmarkCanTeleport(entry: BookmarkEntry): boolean {
    if (entry.worldPos) return true;
    if (entry.primPath) return true;
    return false;
}

export function runBookmarkGetDirections(entry: BookmarkEntry, nav: BookmarkNavContext): void {
    const { worldPos, primPath, id, name } = entry;
    if (worldPos) {
        nav.forceActivatePinRoute({
            id,
            title: name,
            worldPos: { x: worldPos.x, y: worldPos.y, z: worldPos.z },
        });
        return;
    }
    if (primPath) {
        nav.forceActivatePoiRoute(primPath, id, {
            source: 'search',
            displayLabel: name,
            useNavmeshPoiTeleport: true,
        });
    }
}

export function runBookmarkTeleport(entry: BookmarkEntry, nav: BookmarkNavContext): void {
    const { worldPos, primPath } = entry;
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

    if (worldPos) {
        beginViewTransition({
            target: 'firstPerson',
            message: nav.t('streaming.switchingFirstPerson'),
            onFadeOutComplete: () => {
                try {
                    sendMessage('pinTeleport', {
                        x: worldPos.x,
                        y: worldPos.y,
                        z: worldPos.z,
                        viewType: 'firstPerson',
                    });
                } catch {
                    /* ignore */
                }
            },
        });
        return;
    }

    if (primPath) {
        if (nav.currentCamera === 'bird_eye') {
            beginViewTransition({
                target: 'firstPerson',
                message: nav.t('streaming.switchingFirstPerson'),
                onFadeOutComplete: () => {
                    try {
                        sendMessage('poiTeleportFromBirdEye', { primPath });
                        nav.setCurrentCamera('first_person');
                    } catch {
                        /* ignore */
                    }
                },
            });
        } else {
            nav.handlePoiTeleport(primPath);
        }
    }
}
