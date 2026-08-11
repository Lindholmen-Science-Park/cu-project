import { useMemo, useSyncExternalStore } from 'react';
import { useEnvironment, useNavigation } from '../../../contexts';
import {
    getViewTransitionPhase,
    subscribeViewTransitionPhase,
} from '../../../viewTransition/viewTransitionPhaseStore';

/** True while a toilet / quiet / seat "get directions" route is being calculated (FP only). */
export function useDirectionsLoadingActive(): boolean {
    const env = useEnvironment();
    const nav = useNavigation();
    const isBirdEye = env.currentCamera === 'bird_eye';

    const viewTransitionPhase = useSyncExternalStore(
        subscribeViewTransitionPhase,
        getViewTransitionPhase,
    );
    const viewTransitionActive = viewTransitionPhase !== 'idle';

    return useMemo(() => {
        if (isBirdEye || viewTransitionActive) return false;

        const restroom =
            nav.restroomTrackingScreen && nav.routeReadyByRouteId['poi_nav'] !== true;

        const quiet =
            nav.quietZoneTrackingScreen && nav.routeReadyByRouteId['quiet_zone_nav'] !== true;

        const seat =
            nav.seatRouteCalculating ||
            (!!nav.activeSeatRouteId &&
                !nav.activeSeatRouteId.includes(':') &&
                nav.routeReadyByRouteId['seat_nav'] !== true);

        return restroom || quiet || seat;
    }, [
        isBirdEye,
        viewTransitionActive,
        nav.restroomTrackingScreen,
        nav.quietZoneTrackingScreen,
        nav.seatRouteCalculating,
        nav.activeSeatRouteId,
        nav.routeReadyByRouteId,
    ]);
}
