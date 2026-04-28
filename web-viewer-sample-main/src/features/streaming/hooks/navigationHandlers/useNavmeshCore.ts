import { useState, useCallback, useRef, useMemo, useEffect } from 'react';
import i18n from '../../../../i18n';
import { sendMessage } from '../../messaging';
import type { RouteMeasure } from '../../types';
import { NavigationSpot, InteractionPointDef } from '../../types';
import { beginGeoTeleport } from '../../geoTeleport';
import { beginViewTransition } from '../../viewTransition';

export function useNavmeshCore(streamReady: boolean) {
    const [navmeshActive, setNavmeshActive] = useState(false);
    const [navmeshMode, setNavmeshMode] = useState<'wheelchair' | 'walking'>('walking');
    const [navmeshBaking, setNavmeshBaking] = useState(false);
    const [routeMeasureByRouteId, setRouteMeasureByRouteId] = useState<Record<string, RouteMeasure>>({});
    const [routeMeasureEnabled, setRouteMeasureEnabled] = useState(true);
    /**
     * Per-routeId "waypoints generated" flag, set on Kit's `navmeshRouteReady`
     * event. Used by `AppUIContext` to gate the navigation stream overlays
     * (and the auto-move "play" FAB) so they only appear AFTER the route is
     * actually drawable — without this gate they activate optimistically the
     * moment the user clicks "Get directions" and flicker / fire silent
     * no-ops if Kit's pathfinding fails or hasn't finished yet.
     *
     * Reset to false whenever a new `navmeshRouteCalculate` is sent for the
     * same routeId, when the route is stopped, when it errors, and on
     * arrival — call `markRouteCalculating(routeId)` at the dispatch site
     * so the gate closes before Kit's confirmation arrives.
     */
    const [routeReadyByRouteId, setRouteReadyByRouteId] = useState<Record<string, boolean>>({});

    const markRouteCalculating = useCallback((routeId: string) => {
        if (!routeId) return;
        setRouteReadyByRouteId((prev) => {
            if (prev[routeId] !== true) return prev;
            const next = { ...prev };
            delete next[routeId];
            return next;
        });
    }, []);

    const markRouteReady = useCallback((routeId: string, ready: boolean) => {
        if (!routeId) return;
        setRouteReadyByRouteId((prev) => {
            const cur = prev[routeId] === true;
            if (cur === ready) return prev;
            const next = { ...prev };
            if (ready) next[routeId] = true;
            else delete next[routeId];
            return next;
        });
    }, []);
    const [avoidCrowds, setAvoidCrowds] = useState(false);
    const [avoidNoise, setAvoidNoise] = useState(false);
    const [pointClickCostsActive, setPointClickCostsActive] = useState(false);
    /**
     * Shortcut routing toggle (dev-only entry point for now).
     *
     * When `true`, guided routes (seat_nav / exit_nav / poi_nav /
     * quiet_zone_nav) ask Kit's `RouteComposer` to consider elevator
     * (and future bus-stop / tunnel / stairs) hops in pathfinding. The
     * Kit-side `ShortcutTraversalService` then handles the fade +
     * teleport + resume on the entrance vertex.
     *
     * Off by default so production CU behaviour is unchanged. The CU
     * "Prefer Elevators" setting in PreferencesGrids does not yet
     * dispatch to Kit — wiring is a future task; the dev toggle below
     * (`preferShortcutsActive`) covers test coverage in dev builds.
     */
    const [shortcutsActive, setShortcutsActive] = useState(false);
    /**
     * "Prefer elevators" sub-toggle (dev-only). Mirrors the future CU
     * preference. Effective only while `shortcutsActive` is also true.
     *
     * - Off (default): the composer picks the **strict shortest** of
     *   walking and elevator routes.
     * - On: the composer always picks the elevator route when a
     *   **valid** hop exists (vertical filters in `ShortcutRouter`
     *   reject basement-dip / wrong-way / same-band-dip rides), even
     *   when walking would be shorter.
     */
    const [preferShortcutsActive, setPreferShortcutsActive] = useState(false);
    const [interactionPointDefs, setInteractionPointDefs] = useState<InteractionPointDef[]>([]);

    const navigationSpots: NavigationSpot[] = useMemo(() =>
        interactionPointDefs
            .filter((p) => p.category === 'navigation' && p.position?.primPath)
            .map((p) => ({
                id: p.id,
                label: p.label || p.id,
                icon: p.id.startsWith('wheelchair') ? '\u267F' : '\uD83D\uDCBA',
                primPath: p.position!.primPath!,
            })),
        [interactionPointDefs]
    );

    const navigationSpotsRef = useRef(navigationSpots);
    navigationSpotsRef.current = navigationSpots;

    useEffect(() => {
        if (!streamReady) return;
        try { sendMessage('routeMeasureSet', { enabled: routeMeasureEnabled }); } catch {}
    }, [streamReady, routeMeasureEnabled]);

    const handleNavmeshToggle = useCallback((cctv1TrafficValue: number, cameraCosts: Record<string, number>, soundCosts: Record<string, number>) => {
        const newState = !navmeshActive;
        setNavmeshActive(newState);
        console.log(`NavMesh navigation ${newState ? 'starting' : 'stopping'}`);
        if (newState) {
            const allCosts: Record<string, number> = { cctv1_navmesh_area: cctv1TrafficValue, ...cameraCosts, ...soundCosts };
            sendMessage('navmeshRouteCalculate', { routeId: 'default', startpointPath: '/World/PlayerCharacter', endpointPath: '/World/EndPoint_Cube', cameraAreaCosts: allCosts });
        } else {
            sendMessage('navmeshRouteStop', { routeId: 'default' });
        }
    }, [navmeshActive]);

    const handleRouteMeasureToggle = useCallback(() => {
        setRouteMeasureEnabled((prev) => {
            const next = !prev;
            try { sendMessage('routeMeasureSet', { enabled: next }); } catch {}
            return next;
        });
    }, []);

    const revertWheelchairMode = useCallback(() => {
        if (navmeshMode !== 'wheelchair') return;
        setNavmeshMode('walking');
        try { sendMessage('navmeshModeSet', { mode: 'walking' }); } catch {}
    }, [navmeshMode]);

    // Mode swap is an instant pointer swap on the dual-mode NavMesh cache
    // (`navmesh-dual-mode.mdc`). No baking gate needed — concurrent orchestrator
    // rebakes (incidents / area providers) refresh both cached handles in
    // place so the user's mode preference stays valid throughout.
    const handleNavmeshModeChange = useCallback((mode: 'wheelchair' | 'walking') => {
        setNavmeshMode(mode);
        try { sendMessage('navmeshModeSet', { mode }); } catch {}
    }, []);

    const handleAvoidCrowdsToggle = useCallback(() => {
        const next = !avoidCrowds;
        setAvoidCrowds(next);
        sendMessage('navmeshCostCategoryToggle', { category: 'crowd', active: next });
    }, [avoidCrowds]);

    const handleAvoidNoiseToggle = useCallback(() => {
        const next = !avoidNoise;
        setAvoidNoise(next);
        sendMessage('navmeshCostCategoryToggle', { category: 'sound', active: next });
    }, [avoidNoise]);

    const handlePreferQuietAreas = useCallback(() => {
        setAvoidNoise((prev) => {
            if (prev) return prev;
            try {
                sendMessage('navmeshCostCategoryToggle', { category: 'sound', active: true });
            } catch {}
            return true;
        });
    }, []);

    const handlePointClickCostsToggle = useCallback(() => {
        const next = !pointClickCostsActive;
        setPointClickCostsActive(next);
        sendMessage('navmeshCostCategoryToggle', { category: 'player', active: next });
    }, [pointClickCostsActive]);

    const handleShortcutsToggle = useCallback(() => {
        const next = !shortcutsActive;
        setShortcutsActive(next);
        try {
            sendMessage('shortcutsToggle', { active: next });
        } catch {}
    }, [shortcutsActive]);

    const handlePreferShortcutsToggle = useCallback(() => {
        const next = !preferShortcutsActive;
        setPreferShortcutsActive(next);
        try {
            sendMessage('shortcutsPreferToggle', { active: next });
        } catch {}
    }, [preferShortcutsActive]);

    const handlePoiTeleport = useCallback((primPath: string) => {
        if (!primPath) return;
        beginViewTransition({
            target: 'firstPerson',
            message: i18n.t('streaming.switchingFirstPerson'),
            onFadeOutComplete: () => {
                try { sendMessage('poiTeleport', { primPath }); } catch {}
                console.log(`POI teleport request sent: ${primPath}`);
            },
        });
    }, []);

    const handleGeoTeleport = useCallback(
        (lat: number, lon: number, height?: number) => {
            if (!streamReady) return;
            if (!Number.isFinite(lat) || !Number.isFinite(lon)) return;
            beginGeoTeleport({
                lat,
                lon,
                ...(height != null && Number.isFinite(height) ? { height } : {}),
            });
        },
        [streamReady],
    );

    return {
        navmeshActive, setNavmeshActive,
        navmeshMode, setNavmeshMode,
        navmeshBaking, setNavmeshBaking,
        routeMeasureByRouteId, setRouteMeasureByRouteId,
        routeReadyByRouteId, setRouteReadyByRouteId,
        markRouteCalculating, markRouteReady,
        routeMeasureEnabled,
        avoidCrowds, avoidNoise,
        pointClickCostsActive,
        shortcutsActive, setShortcutsActive,
        preferShortcutsActive, setPreferShortcutsActive,
        interactionPointDefs, setInteractionPointDefs,
        navigationSpots, navigationSpotsRef,
        handleNavmeshToggle,
        handleRouteMeasureToggle,
        revertWheelchairMode,
        handleNavmeshModeChange,
        handleAvoidCrowdsToggle,
        handleAvoidNoiseToggle,
        handlePreferQuietAreas,
        handlePointClickCostsToggle,
        handleShortcutsToggle,
        handlePreferShortcutsToggle,
        handlePoiTeleport,
        handleGeoTeleport,
    };
}
