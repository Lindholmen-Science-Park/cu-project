import type {
    VenueMapEntranceExitFilterKey,
    VenueMapFindFilterState,
    VenueMapFoodDrinksFilterKey,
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

export const VENUE_MAP_ENTRANCE_EXIT_FILTER_KEYS: VenueMapEntranceExitFilterKey[] = [
    'emergencyExit',
];

export const VENUE_MAP_FOOD_DRINKS_FILTER_KEYS: VenueMapFoodDrinksFilterKey[] = [
    'kiosk',
];

export const EMPTY_VENUE_MAP_FIND_FILTER: VenueMapFindFilterState = {
    toiletTypes: [],
    toilets: false,
    entranceExitTypes: [],
    entranceExits: false,
    foodDrinksTypes: [],
    foodDrinks: false,
    quietAreas: false,
    ticketOffice: false,
};

/** Initial map filter — toilets only so the schematic is not overcrowded on open. Ephemeral (not user prefs). */
export const DEFAULT_VENUE_MAP_FIND_FILTER: VenueMapFindFilterState = {
    ...EMPTY_VENUE_MAP_FIND_FILTER,
    toilets: true,
};

export function toiletMatchesFilter(
    metadata: Record<string, unknown> | undefined,
    key: VenueMapToiletFilterKey,
): boolean {
    if (!metadata) return false;
    switch (key) {
        case 'men':
            return metadata.forMen === true && metadata.forWomen !== true && metadata.isUnisex !== true;
        case 'women':
            return metadata.forWomen === true && metadata.forMen !== true && metadata.isUnisex !== true;
        case 'unisex':
            return metadata.isUnisex === true;
        case 'accessible':
            return metadata.isAccessible === true;
        case 'baby':
            return metadata.hasChangingTable === true;
        default:
            return false;
    }
}

/** No filters checked → show all. Otherwise union of selected categories. */
export function markerMatchesVenueMapFilter(
    marker: VenueMapMarker,
    filter: VenueMapFindFilterState,
): boolean {
    const anyActive =
        filter.toilets ||
        filter.entranceExits ||
        filter.foodDrinks ||
        filter.quietAreas ||
        filter.ticketOffice ||
        filter.toiletTypes.length > 0 ||
        filter.entranceExitTypes.length > 0 ||
        filter.foodDrinksTypes.length > 0;
    if (!anyActive) return true;

    const isRestroom =
        marker.poiType === 'restroom' ||
        marker.pinType === 'accessible' ||
        marker.pinType === 'unisex' ||
        marker.pinType === 'women';
    const isQuiet = marker.poiType === 'quiet_zone' || marker.pinType === 'quiet';
    const isExit = marker.poiType === 'exit' || marker.pinType === 'emergencyExit';
    const isKiosk = marker.poiType === 'kiosk' || marker.pinType === 'kiosk';
    const isTicketOffice = marker.poiType === 'ticket_office' || marker.pinType === 'ticketOffice';

    if (isQuiet && filter.quietAreas) return true;
    if (isTicketOffice && filter.ticketOffice) return true;

    if (isRestroom) {
        if (filter.toiletTypes.length > 0) {
            return filter.toiletTypes.some((key) => toiletMatchesFilter(marker.metadata, key));
        }
        if (filter.toilets) return true;
    }

    if (isExit) {
        if (filter.entranceExitTypes.length > 0) {
            return filter.entranceExitTypes.includes('emergencyExit');
        }
        if (filter.entranceExits) return true;
    }

    if (isKiosk) {
        if (filter.foodDrinksTypes.length > 0) {
            return filter.foodDrinksTypes.includes('kiosk');
        }
        if (filter.foodDrinks) return true;
    }

    return false;
}

export function filterVenueMapMarkers(
    markers: VenueMapMarker[],
    filter: VenueMapFindFilterState,
): VenueMapMarker[] {
    return markers.filter((m) => markerMatchesVenueMapFilter(m, filter));
}
