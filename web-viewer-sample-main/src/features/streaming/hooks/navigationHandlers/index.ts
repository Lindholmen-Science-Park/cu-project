import { useNavmeshCore } from './useNavmeshCore';
import { useSpotNavigation } from './useSpotNavigation';
import { useSeatNavigation } from './useSeatNavigation';
import { useExitNavigation } from './useExitNavigation';
import { useRestroomNavigation } from './useRestroomNavigation';
import { useQuietZoneNavigation } from './useQuietZoneNavigation';
import { useOsmNavigation } from './useOsmNavigation';
import { useMapMarkerPoiNavigation } from './useMapMarkerPoiNavigation';

export function useNavigationHandlers(streamReady: boolean) {
    const core = useNavmeshCore(streamReady);
    const spots = useSpotNavigation(core.navigationSpots, core.navigationSpotsRef);
    const seats = useSeatNavigation(core.setRouteMeasureByRouteId, core.revertWheelchairMode);
    const exits = useExitNavigation();
    const restrooms = useRestroomNavigation();
    const quietZones = useQuietZoneNavigation();
    const osm = useOsmNavigation();
    const mapMarkerPoi = useMapMarkerPoiNavigation();

    return {
        ...core,
        ...spots,
        ...seats,
        ...exits,
        ...restrooms,
        ...quietZones,
        ...osm,
        ...mapMarkerPoi,
    };
}
