import { useState, useCallback } from 'react';

/** Bird's-eye map marker → same POI sheet UX as search/restroom (see MapMarkerPoiSheet). */
export type MapMarkerSheetData = {
    id: string;
    title: string;
    spawnPoint: string;
    primPath: string;
    isAccessible?: boolean;
};

export function useMapMarkerPoiNavigation() {
    const [mapMarkerSheet, setMapMarkerSheet] = useState<MapMarkerSheetData | null>(null);

    const openMapMarkerSheet = useCallback((data: MapMarkerSheetData) => {
        setMapMarkerSheet(data);
    }, []);

    const closeMapMarkerSheet = useCallback(() => {
        setMapMarkerSheet(null);
    }, []);

    return {
        mapMarkerSheet,
        openMapMarkerSheet,
        closeMapMarkerSheet,
    };
}
