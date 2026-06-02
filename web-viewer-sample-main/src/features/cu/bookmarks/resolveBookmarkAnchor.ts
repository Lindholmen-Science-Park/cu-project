import type { BookmarkSaveInput, Vec3 } from './bookmarkTypes';
import { getLastPlayerPose } from './lastPlayerPose';

/**
 * Destination the user will navigate back to (bird-eye pin, POI stand-at-save, etc.).
 * primPath/xformId are optional Kit hints when present; worldPos is what
 * "click anywhere" and coordinate-only bookmarks rely on.
 */
export function resolveBookmarkWorldPos(input: BookmarkSaveInput): Vec3 | undefined {
    if (input.worldPos) {
        return {
            x: input.worldPos.x,
            y: input.worldPos.y,
            z: input.worldPos.z,
        };
    }
    if (input.anchorAtPlayer) {
        return getLastPlayerPose();
    }
    return undefined;
}

export function bookmarkKindForInput(
    input: BookmarkSaveInput,
    worldPos: Vec3 | undefined,
): 'poi' | 'location' {
    const hasPoiIdentity = Boolean(input.primPath?.trim() || input.xformId?.trim());
    if (!hasPoiIdentity && worldPos) return 'location';
    return 'poi';
}

export function canSaveBookmark(input: BookmarkSaveInput): boolean {
    const worldPos = resolveBookmarkWorldPos(input);
    const hasPoiIdentity = Boolean(input.primPath?.trim() || input.xformId?.trim());
    return Boolean(worldPos || hasPoiIdentity);
}
