import type {
    VenueMapFindFilterState,
    VenueMapMarker,
    VenueMapToiletFilterKey,
} from './venueMapTypes';

export const VENUE_MAP_TOILET_FILTER_KEYS: VenueMapToiletFilterKey[] = [
    'unisex',
    'men',
    'accessible',
    'women',
    'baby',
];

export const EMPTY_VENUE_MAP_FIND_FILTER: VenueMapFindFilterState = {
    toiletTypes: [],
    toilets: false,
    quietAreas: false,
};

export function toiletMatchesFilter(
    metadata: Record<string, unknown> | undefined,
    key: VenueMapToiletFilterKey,
): boolean {
    if (!metadata) return false;
    switch (key) {
        case 'men':
            return metadata.for_men === true && metadata.for_women !== true && metadata.is_unisex !== true;
        case 'women':
            return metadata.for_women === true && metadata.for_men !== true && metadata.is_unisex !== true;
        case 'unisex':
            return metadata.is_unisex === true;
        case 'accessible':
            return metadata.is_accessible === true;
        case 'baby':
            return metadata.has_changing_table === true;
        default:
            return false;
    }
}

/** No filters checked → show all. Otherwise union of selected categories. */
export function markerMatchesVenueMapFilter(
    marker: VenueMapMarker,
    filter: VenueMapFindFilterState,
): boolean {
    const anyActive = filter.toilets || filter.quietAreas || filter.toiletTypes.length > 0;
    if (!anyActive) return true;

    const isRestroom =
        marker.poiType === 'restroom' ||
        marker.pinType === 'accessible' ||
        marker.pinType === 'unisex' ||
        marker.pinType === 'women';
    const isQuiet = marker.poiType === 'quiet_zone' || marker.pinType === 'quiet';

    if (isQuiet && filter.quietAreas) return true;

    if (isRestroom) {
        if (filter.toiletTypes.length > 0) {
            return filter.toiletTypes.some((key) => toiletMatchesFilter(marker.metadata, key));
        }
        if (filter.toilets) return true;
    }

    return false;
}

export function filterVenueMapMarkers(
    markers: VenueMapMarker[],
    filter: VenueMapFindFilterState,
): VenueMapMarker[] {
    return markers.filter((m) => markerMatchesVenueMapFilter(m, filter));
}
