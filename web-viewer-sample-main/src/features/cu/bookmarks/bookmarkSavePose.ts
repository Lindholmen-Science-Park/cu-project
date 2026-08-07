import type { BookmarkSaveInput, Vec3 } from './bookmarkTypes';
import { getLastPlayerPoseSnapshot } from './lastPlayerPose';

export interface BookmarkSaveCoords {
    worldPos: Vec3;
    bodyRotX: number;
    bodyRotY: number;
    bodyRotZ: number;
    camRotX: number;
    camRotY: number;
}

export function bookmarkKindForInput(
    input: BookmarkSaveInput,
    worldPos: Vec3 | undefined,
): 'poi' | 'location' {
    const hasPoiIdentity = Boolean(input.primPath?.trim() || input.xformId?.trim());
    if (!hasPoiIdentity && worldPos) return 'location';
    return 'poi';
}

/** Uses the latest ``playerPose`` already tracked on the web (player is stationary at save). */
export function getBookmarkSaveCoords(): BookmarkSaveCoords | undefined {
    const snap = getLastPlayerPoseSnapshot();
    if (!snap) return undefined;
    return {
        worldPos: snap.pos,
        bodyRotX: snap.bodyRotX,
        bodyRotY: snap.bodyRotY,
        bodyRotZ: snap.bodyRotZ,
        camRotX: snap.camRotX,
        camRotY: snap.camRotY,
    };
}

/**
 * Resolve save pose: bird-eye ad-hoc pins pass ``input.worldPos`` (no FP pose);
 * POI / FP saves use the latest ``playerPose`` snapshot.
 */
export function resolveBookmarkSaveCoords(
    input: BookmarkSaveInput,
): BookmarkSaveCoords | undefined {
    if (input.worldPos) {
        return {
            worldPos: input.worldPos,
            bodyRotX: 0,
            bodyRotY: 0,
            bodyRotZ: 0,
            camRotX: 0,
            camRotY: 0,
        };
    }
    return getBookmarkSaveCoords();
}
