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
    /** Bird’s-eye pin highlight when sheet open (POI) or “Find my seat” seat panel open (arena marker). */
    const [birdEyeMapMarkerFocusId, setBirdEyeMapMarkerFocusId] = useState<string | null>(null);

    const openMapMarkerSheet = useCallback((data: MapMarkerSheetData) => {
        setMapMarkerSheet(data);
        setBirdEyeMapMarkerFocusId(data.id);
    }, []);

    const closeMapMarkerSheet = useCallback(() => {
        setMapMarkerSheet(null);
        setBirdEyeMapMarkerFocusId(null);
    }, []);

    /** Arena / “Find my seat” map pin — opens seat panel, not POI sheet. */
    const openFindMySeatFromBirdEyeMap = useCallback((markerId: string) => {
        setMapMarkerSheet(null);
        setBirdEyeMapMarkerFocusId(markerId);
    }, []);

    const clearBirdEyeMapMarkerFocus = useCallback(() => {
        setBirdEyeMapMarkerFocusId(null);
    }, []);

    return {
        mapMarkerSheet,
        openMapMarkerSheet,
        closeMapMarkerSheet,
        birdEyeMapMarkerFocusId,
        openFindMySeatFromBirdEyeMap,
        clearBirdEyeMapMarkerFocus,
    };
}
