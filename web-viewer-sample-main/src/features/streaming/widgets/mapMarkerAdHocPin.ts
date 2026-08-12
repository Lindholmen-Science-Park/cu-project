import type { TFunction } from 'i18next';
import type { BookmarkSaveInput } from '../../cu/bookmarks/bookmarkTypes';
import { DEFAULT_BOOKMARK_LOCATION_NAME } from '../../cu/bookmarks/bookmarkTypes';
import type { MapMarkerSheetData } from '../hooks/navigationHandlers/useMapMarkerPoiNavigation';

/** Street label from Kit Nominatim reverse geocode (outside-OSM pins). */
export function adHocLocationLabel(sheet: MapMarkerSheetData | null | undefined): string {
    return (sheet?.locationName || '').trim();
}

/** Sheet headline: “Dropped pin at …” when geocoded; else magnet / Kit title. */
export function adHocSheetTitle(
    sheet: MapMarkerSheetData,
    locationLabel: string,
    t: TFunction,
): string {
    if (!sheet.isAdHocPin) return sheet.title;
    if (locationLabel) return t('mapMarkers.droppedPinAt', { location: locationLabel });
    if (!sheet.isInsideNavmesh) {
        return sheet.title?.trim() || t('mapMarkers.pinnedLocation');
    }
    return sheet.title;
}

/** Bookmark save payload for bird-eye ad-hoc pins (pin worldPos, not playerPose). */
export function adHocBookmarkSaveInput(
    sheet: MapMarkerSheetData,
    locationLabel: string,
    t: TFunction,
): BookmarkSaveInput | undefined {
    if (!sheet.isAdHocPin || !sheet.worldPos) return undefined;
    const name =
        locationLabel || sheet.title?.trim() || t('mapMarkers.pinnedLocation');
    return {
        defaultName: name,
        displayName: name,
        locationName: locationLabel || DEFAULT_BOOKMARK_LOCATION_NAME,
        worldPos: sheet.worldPos,
    };
}
