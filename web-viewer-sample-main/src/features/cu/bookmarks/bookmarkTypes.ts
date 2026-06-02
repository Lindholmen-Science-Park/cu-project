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
    /** Small JPEG data URL for list / edit preview */
    thumbnailJpeg?: string;
    /** Scene-world destination for routing / teleport / map pin (required for `kind: location`). */
    worldPos?: Vec3;
    /** Where the player stood when saving (context only; optional). */
    playerPos?: Vec3;
    poiType?: string;
    xformId?: string;
    coinType?: string;
    primPath?: string;
    displayName?: string;
    metadata?: Record<string, unknown>;
}

export interface BookmarkSaveInput {
    defaultName: string;
    /** Explicit destination (bird-eye pin, future map pick, etc.). */
    worldPos?: Vec3;
    /**
     * When no `worldPos`, use the latest Kit `playerPose` as destination
     * (coin approach — user is standing at the POI).
     */
    anchorAtPlayer?: boolean;
    poiType?: string;
    xformId?: string;
    coinType?: string;
    primPath?: string;
    displayName?: string;
    metadata?: Record<string, unknown>;
}

export interface BookmarkStorageFile {
    version: number;
    bookmarks: BookmarkEntry[];
}
