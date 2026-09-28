import { useEffect, useMemo, useSyncExternalStore } from 'react';
import { useEnvironment, useNavigation } from '../../../contexts';
import {
    getViewTransitionPhase,
    subscribeViewTransitionPhase,
} from '../../../viewTransition/viewTransitionPhaseStore';
import {
    endDirectionsCover,
    getDirectionsCoverRequested,
    subscribeDirectionsCover,
} from '../directionsCoverRequest';

/** True while Get directions is in-flight until the route is drawable. */
export function useDirectionsLoadingActive(): boolean {
    const env = useEnvironment();
    const nav = useNavigation();
    const isBirdEye = env.currentCamera === 'bird_eye';

    const viewTransitionPhase = useSyncExternalStore(
        subscribeViewTransitionPhase,
        getViewTransitionPhase,
    );
    const viewTransitionActive = viewTransitionPhase !== 'idle';

    const cover = useSyncExternalStore(
        subscribeDirectionsCover,
        getDirectionsCoverRequested,
        getDirectionsCoverRequested,
    );

    const poiReady = nav.routeReadyByRouteId['poi_nav'] === true;
    const quietReady = nav.routeReadyByRouteId['quiet_zone_nav'] === true;
    const seatReady = nav.routeReadyByRouteId['seat_nav'] === true;
    const poiError = !!nav.routeErrorByRouteId['poi_nav'];
    const quietError = !!nav.routeErrorByRouteId['quiet_zone_nav'];
    const seatError = !!nav.routeErrorByRouteId['seat_nav'];
    const birdEyeError = !!nav.routeErrorByRouteId['bird_eye'];

    useEffect(() => {
        if (!cover) return;
        if (isBirdEye) {
            if (birdEyeError || poiError || seatError) endDirectionsCover();
            return;
        }
        if (poiReady || quietReady || seatReady) {
            endDirectionsCover();
            return;
        }
        if (poiError || quietError || seatError) endDirectionsCover();
    }, [
        cover,
        isBirdEye,
        birdEyeError,
        poiError,
        seatError,
        quietError,
        poiReady,
        quietReady,
        seatReady,
    ]);

    return useMemo(() => {
        if (viewTransitionActive) return false;

        if (isBirdEye) {
            if (birdEyeError || poiError || seatError) return false;
            return cover;
        }

        const restroom =
            nav.restroomTrackingScreen && !poiReady && !poiError;

        const quiet =
            nav.quietZoneTrackingScreen && !quietReady && !quietError;

        const seat =
            (nav.seatRouteCalculating ||
                (!!nav.activeSeatRouteId &&
                    !nav.activeSeatRouteId.includes(':') &&
                    !seatReady)) &&
            !seatError;

        const coverFp = cover && !poiReady && !quietReady && !seatReady && !poiError && !quietError && !seatError;

        return restroom || quiet || seat || coverFp;
    }, [
        isBirdEye,
        viewTransitionActive,
        cover,
        birdEyeError,
        poiError,
        quietError,
        seatError,
        poiReady,
        quietReady,
        seatReady,
        nav.restroomTrackingScreen,
        nav.quietZoneTrackingScreen,
        nav.seatRouteCalculating,
        nav.activeSeatRouteId,
    ]);
}
