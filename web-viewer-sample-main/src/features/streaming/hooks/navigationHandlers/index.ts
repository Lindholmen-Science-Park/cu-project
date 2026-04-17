import { useNavmeshCore } from './useNavmeshCore';
import { useSpotNavigation } from './useSpotNavigation';
import { useSeatNavigation } from './useSeatNavigation';
import { useExitNavigation } from './useExitNavigation';
import { usePoiNavigation } from './usePoiNavigation';
import { useQuietZoneNavigation } from './useQuietZoneNavigation';
import { useOsmNavigation } from './useOsmNavigation';
import { useMapMarkerPoiNavigation } from './useMapMarkerPoiNavigation';

export function useNavigationHandlers(streamReady: boolean) {
    const core = useNavmeshCore(streamReady);
    const spots = useSpotNavigation(core.navigationSpots, core.navigationSpotsRef);
    const seats = useSeatNavigation(core.setRouteMeasureByRouteId, core.revertWheelchairMode);
    const exits = useExitNavigation();
    const pois = usePoiNavigation();
    const quietZones = useQuietZoneNavigation();
    const osm = useOsmNavigation();
    const mapMarkerPoi = useMapMarkerPoiNavigation();

    return {
        ...core,
        ...spots,
        ...seats,
        ...exits,
        ...pois,
        ...quietZones,
        ...osm,
        ...mapMarkerPoi,
    };
}
