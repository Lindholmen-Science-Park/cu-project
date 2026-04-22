import { useState, useCallback } from 'react';

/** Bird's-eye map marker → same POI sheet UX as search/restroom (see MapMarkerPoiSheet). */
export type MapMarkerSheetData = {
    id: string;
    title: string;
    spawnPoint: string;
    primPath: string;
    isAccessible?: boolean;
    /**
     * Ad-hoc "pin anywhere" pin dispatched by Kit's `birdEyePinSheet`. When
     * true, `worldPos` holds the snapped coordinate and the sheet uses
     * world-position routing/teleport instead of `primPath`/`spawnPoint`.
     */
    isAdHocPin?: boolean;
    worldPos?: { x: number; y: number; z: number };
    /** False when the pin landed outside the navmesh (OSM-bridge mode). */
    isInsideNavmesh?: boolean;
    /** Internal magnet name (`nav_waypoint_A`, `PlayerSpawnPoint_Foyer`…); empty when no magnet snapped. */
    magnetName?: string;
    /**
     * OSM polyline from the nearest arena entrance waypoint to the pin.
     * Present only when `isInsideNavmesh === false`; drives the outside
     * leg of the multi-segment bird-eye route overlay.
     */
    osmCoords?: Array<{ x: number; y: number; z: number }>;
    /** Name of the arena entrance waypoint the OSM leg connects to. */
    entranceName?: string;
    /**
     * Set when the destination is a navmesh POI (e.g. a restroom or quiet
     * zone) that has no `PlayerSpawnPoint_*` companion. The sheet uses
     * `poiTeleport { primPath }` instead of `teleportToSpawnpoint` for the
     * teleport button — visit logic on Kit derives the snap position from
     * the prim's xform.
     */
    useNavmeshPoiTeleport?: boolean;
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
