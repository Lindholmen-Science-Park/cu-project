export const BOOKMARK_STORAGE_KEY = 'goteverse.cu.bookmarks.v1';
export const BOOKMARK_STORAGE_VERSION = 1;
export const MAX_BOOKMARKS = 200;

export const DEFAULT_BOOKMARK_LOCATION_NAME = 'Scandinavium';

export const BOOKMARKS_CHANGED_EVENT = 'goteverse.bookmarks.changed';

export type BookmarkKind = 'poi' | 'location';

export interface Vec3 {
    x: number;
    y: number;
    z: number;
}

export interface BookmarkEntry {
    id: string;
    name: string;
    createdAt: number;
    kind: BookmarkKind;
    /** Venue/area label shown on cards (persisted in localStorage; default applied on save/migrate). */
    locationName: string;
    /** Small JPEG data URL for list / edit preview (stream camera at save time). */
    thumbnailJpeg?: string;
    /** Omniverse scene-world position from Kit player prim at save time. */
    worldPos?: Vec3;
    /** Player body RotateXYZ/YXZ (degrees) at save time — restored on bookmark `pinTeleport`. */
    bodyRotX?: number;
    bodyRotY?: number;
    bodyRotZ?: number;
    /** First-person camera local pitch/yaw (degrees) at save time. */
    camRotX?: number;
    camRotY?: number;
    poiType?: string;
    xformId?: string;
    coinType?: string;
    /** POI label metadata only — not used for position. */
    primPath?: string;
    displayName?: string;
    metadata?: Record<string, unknown>;
}

export interface BookmarkSaveInput {
    defaultName: string;
    poiType?: string;
    xformId?: string;
    coinType?: string;
    primPath?: string;
    displayName?: string;
    metadata?: Record<string, unknown>;
    /**
     * Venue/area label persisted on the bookmark (e.g. Nominatim street).
     * When omitted, save uses {@link DEFAULT_BOOKMARK_LOCATION_NAME}.
     */
    locationName?: string;
    /**
     * When set (bird-eye ad-hoc pin), bookmark stores this world position
     * instead of requiring a live first-person ``playerPose``.
     */
    worldPos?: Vec3;
}

export interface BookmarkStorageFile {
    version: number;
    bookmarks: BookmarkEntry[];
}
