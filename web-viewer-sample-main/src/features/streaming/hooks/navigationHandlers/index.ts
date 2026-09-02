import type { CameraType } from '../../types';
import { useNavmeshCore } from './useNavmeshCore';
import { useSpotNavigation } from './useSpotNavigation';
import { useSeatNavigation } from './useSeatNavigation';
import { usePoiNavigation } from './usePoiNavigation';
import { useQuietZoneNavigation } from './useQuietZoneNavigation';
import { useOsmNavigation } from './useOsmNavigation';
import { useExternalWayfinding } from './useExternalWayfinding';
import { useMapMarkerPoiNavigation } from './useMapMarkerPoiNavigation';
import { useNodePlanner } from './useNodePlanner';

export function useNavigationHandlers(
    streamReady: boolean,
    currentCamera: CameraType,
    setCurrentCamera: (camera: CameraType) => void,
) {
    const core = useNavmeshCore(streamReady, currentCamera, setCurrentCamera);
    const spots = useSpotNavigation(core.navigationSpots, core.navigationSpotsRef);
    const seats = useSeatNavigation(
        core.setRouteMeasureByRouteId,
        core.revertWheelchairMode,
        core.markRouteCalculating,
    );
    const pois = usePoiNavigation(core.markRouteCalculating);
    const quietZones = useQuietZoneNavigation(core.markRouteCalculating);
    const osm = useOsmNavigation();
    const externalWayfind = useExternalWayfinding();
    const mapMarkerPoi = useMapMarkerPoiNavigation();
    const nodePlanner = useNodePlanner();

    return {
        ...core,
        ...spots,
        ...seats,
        ...pois,
        ...quietZones,
        ...osm,
        ...externalWayfind,
        ...mapMarkerPoi,
        ...nodePlanner,
    };
}
