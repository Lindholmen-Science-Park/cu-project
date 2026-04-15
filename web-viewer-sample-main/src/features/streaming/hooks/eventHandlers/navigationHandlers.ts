import { sendMessage } from '../../messaging';
import type { NavigationGuideAction, NavigationGuideStep, PoiResult } from '../../types';
import type { EventStateSetters } from './types';

function parseNavigationGuideSteps(raw: unknown): NavigationGuideStep[] | undefined {
    if (!Array.isArray(raw)) return undefined;
    const out: NavigationGuideStep[] = [];
    for (const s of raw) {
        if (!s || typeof s !== 'object') continue;
        const action = String((s as { action?: string }).action || '') as NavigationGuideAction;
        if (!action) continue;
        const distanceMeters = (s as { distanceMeters?: unknown }).distanceMeters;
        out.push({
            action,
            distanceMeters: distanceMeters != null && distanceMeters !== '' ? Number(distanceMeters) : undefined,
        });
    }
    return out.length ? out : undefined;
}
import { showTriggerNotification, scheduleSeatArrivalCelebration, revertWheelchairMode } from './helpers';

/** Sync Kit PointClickAutoMover off — same payload as handleAutoMoveStatus (navmesh arrival can fire first). */
function syncNavigationAutoMoveOff(): void {
    try {
        sendMessage('navigationStateSet', {
            movementMode: 'pointClick',
            autoMove: false,
            routeId: 'player',
            endPos: null,
            endpointPath: null,
        });
    } catch {}
}

export function handleNavigationEvents(event: any, s: EventStateSetters): void {
    if (event.event_type === 'navmeshRouteStatus') {
        const rid = (event.payload && (event.payload.routeId || event.payload.route_id)) || 'default';
        if (rid === 'default') {
            s.setNavmeshActive(event.payload.active === true);
            console.log(`NavMesh navigation (default route) ${event.payload.active ? 'activated' : 'deactivated'}`);
        }
        if (event.payload.active === false) {
            s.setActiveSpotRouteId((prev) => (prev === rid ? null : prev));
            s.setRouteMeasureByRouteId((prev) => { const next = { ...prev }; delete next[rid]; return next; });
            if (rid === 'exit_nav') {
                s.setActiveExitRouteId(null);
                s.setMovingToExitId(null);
                s.lastExitPrimPathRef.current = null;
            }
            if (rid === 'restroom_nav') {
                s.setActiveRestroomRouteId(null);
                s.setMovingToRestroomId(null);
                s.lastRestroomPrimPathRef.current = null;
            }
            if (rid === 'quiet_zone_nav') {
                s.setActiveQuietZoneRouteId(null);
                s.setMovingToQuietZoneId(null);
                s.lastQuietZonePrimPathRef.current = null;
            }
        }
        return;
    }

    if (event.event_type === 'osmRouteResult') {
        const p = event.payload || {};
        if (p.success) {
            s.setOsmRouteInfo({
                distanceMeters: Number(p.distanceMeters) || 0,
                estimatedTimeSeconds: Number(p.estimatedTimeSeconds) || 0,
                poiId: String(p.poiId || ''),
            });
        }
        return;
    }

    if (event.event_type === 'navmeshRouteMeasure') {
        const p = event.payload || {};
        const rid = String(p.routeId || 'default');
        s.setRouteMeasureByRouteId((prev) => {
            const existing = prev[rid];
            return {
                ...prev,
                [rid]: {
                    success: p.success === true,
                    error: p.error,
                    distanceMetersBase: Number(p.distanceMetersBase) || 0,
                    estimatedTimeSecondsBase: Number(p.estimatedTimeSecondsBase) || 0,
                    distanceMetersActual: p.distanceMetersActual != null ? Number(p.distanceMetersActual) : existing?.distanceMetersActual,
                    estimatedTimeSecondsActual: p.estimatedTimeSecondsActual != null ? Number(p.estimatedTimeSecondsActual) : existing?.estimatedTimeSecondsActual,
                    distanceMetersCrowdDelta: p.distanceMetersCrowdDelta != null ? Number(p.distanceMetersCrowdDelta) : existing?.distanceMetersCrowdDelta,
                    estimatedTimeSecondsCrowdDelta: p.estimatedTimeSecondsCrowdDelta != null ? Number(p.estimatedTimeSecondsCrowdDelta) : existing?.estimatedTimeSecondsCrowdDelta,
                    distanceMetersSoundDelta: p.distanceMetersSoundDelta != null ? Number(p.distanceMetersSoundDelta) : existing?.distanceMetersSoundDelta,
                    estimatedTimeSecondsSoundDelta: p.estimatedTimeSecondsSoundDelta != null ? Number(p.estimatedTimeSecondsSoundDelta) : existing?.estimatedTimeSecondsSoundDelta,
                    navigationDestinationKind: existing?.navigationDestinationKind,
                    navigationSteps: existing?.navigationSteps,
                    navigationTotalMeters: existing?.navigationTotalMeters,
                    navigationNextMeters:
                        p.navigationNextMeters != null && p.navigationNextMeters !== ''
                            ? Number(p.navigationNextMeters)
                            : existing?.navigationNextMeters,
                    navigationNextAction:
                        p.navigationNextAction != null && p.navigationNextAction !== ''
                            ? String(p.navigationNextAction)
                            : existing?.navigationNextAction,
                },
            };
        });
        return;
    }

    if (event.event_type === 'navmeshRouteGuide') {
        const p = event.payload || {};
        const rid = String(p.routeId || '');
        if (!rid) return;
        s.setRouteMeasureByRouteId((prev) => {
            const existing = prev[rid];
            const steps = parseNavigationGuideSteps(p.steps);
            const destRaw = p.destinationKind != null ? String(p.destinationKind) : existing?.navigationDestinationKind;
            const dest =
                destRaw === 'seat' || destRaw === 'exit' || destRaw === 'restroom' || destRaw === 'quiet_zone' || destRaw === 'unknown'
                    ? destRaw
                    : existing?.navigationDestinationKind;
            return {
                ...prev,
                [rid]: {
                    success: p.success !== false,
                    error: p.error ?? existing?.error,
                    distanceMetersBase: existing?.distanceMetersBase ?? 0,
                    estimatedTimeSecondsBase: existing?.estimatedTimeSecondsBase ?? 0,
                    distanceMetersActual: existing?.distanceMetersActual,
                    estimatedTimeSecondsActual: existing?.estimatedTimeSecondsActual,
                    distanceMetersCrowdDelta: existing?.distanceMetersCrowdDelta,
                    estimatedTimeSecondsCrowdDelta: existing?.estimatedTimeSecondsCrowdDelta,
                    distanceMetersSoundDelta: existing?.distanceMetersSoundDelta,
                    estimatedTimeSecondsSoundDelta: existing?.estimatedTimeSecondsSoundDelta,
                    navigationDestinationKind: dest,
                    navigationSteps: steps ?? existing?.navigationSteps,
                    navigationTotalMeters:
                        p.totalDistanceMeters != null && p.totalDistanceMeters !== ''
                            ? Number(p.totalDistanceMeters)
                            : existing?.navigationTotalMeters,
                    navigationNextMeters: existing?.navigationNextMeters,
                    navigationNextAction: existing?.navigationNextAction,
                },
            };
        });
        return;
    }

    if (event.event_type === 'navmeshRoutesToExitsResult') {
        const p = event.payload || {};
        s.setExitsResults(Array.isArray(p.results) ? p.results : []);
        return;
    }

    if (event.event_type === 'navmeshRoutesToPoisResult') {
        const p = event.payload || {};
        const poiType = String(p.poiType || '');
        const results = Array.isArray(p.results) ? p.results : [];
        const mapResult = (r: any): PoiResult => ({
            poiRef: r.exitRef ?? r.poiRef ?? '',
            poiId: r.exitId ?? r.poiId ?? '',
            success: r.success === true,
            error: r.error,
            distanceMetersBase: Number(r.distanceMetersBase) || 0,
            estimatedTimeSecondsBase: Number(r.estimatedTimeSecondsBase) || 0,
            distanceMetersActual: Number(r.distanceMetersActual) || 0,
            estimatedTimeSecondsActual: Number(r.estimatedTimeSecondsActual) || 0,
            metadata: r.metadata ?? undefined,
        });
        if (poiType === 'restroom') s.setRestroomResults(results.map(mapResult));
        if (poiType === 'quiet_zone') s.setQuietZoneResults(results.map(mapResult));
        return;
    }

    if (event.event_type === 'navmeshRouteError') {
        const routeId = event.payload?.routeId;
        const error = event.payload?.error || 'Route calculation failed';
        if (routeId === 'seat_nav') {
            try { sendMessage('seatNavigate', { action: 'stop' }); } catch {}
            try { sendMessage('navmeshRouteStop', { routeId: 'seat_nav' }); } catch {}
            s.setActiveSeatRouteId((prev) => {
                if (!prev || prev.includes(':')) return prev;
                const errorId = `unreachable:${prev}`;
                setTimeout(() => s.setActiveSeatRouteId((cur) => cur === errorId ? null : cur), 5000);
                return errorId;
            });
            s.setMovingToSeatId(null);
            s.setRouteMeasureByRouteId((prev) => { const next = { ...prev }; delete next['seat_nav']; return next; });
            s.lastSeatPositionRef.current = null;
        }
        if (routeId === 'exit_nav') { s.setActiveExitRouteId(null); s.lastExitPrimPathRef.current = null; }
        if (routeId === 'restroom_nav') { s.setActiveRestroomRouteId(null); s.lastRestroomPrimPathRef.current = null; }
        if (routeId === 'quiet_zone_nav') { s.setActiveQuietZoneRouteId(null); s.lastQuietZonePrimPathRef.current = null; }
        console.warn(`[navmeshRouteError] Route "${routeId}" failed: ${error}`);
        return;
    }

    if (event.event_type === 'navmeshModeStatus') {
        const p = event.payload || {};
        const status = String(p.status || '');
        const mode = String(p.mode || '');
        if (status === 'baking') {
            s.setNavmeshBaking(true);
        } else {
            s.setNavmeshBaking(false);
            if (status === 'ready' && (mode === 'wheelchair' || mode === 'walking')) {
                s.setNavmeshMode(mode);
            }
        }
        return;
    }

    if (event.event_type === 'autoMoveStatus') {
        handleAutoMoveStatus(event, s);
        return;
    }

    if (event.event_type === 'navmeshRouteArrival') {
        handleRouteArrival(event, s);
        return;
    }
}

function handleAutoMoveStatus(event: any, s: EventStateSetters): void {
    const p = event.payload || {};
    const rid = String(p.routeId || '');
    const reason = String(p.reason || 'cancelled');
    console.log(`Auto-move status: routeId=${rid}, active=${p.active}, reason=${reason}`);

    // Spot auto-move
    s.setMovingToSpotId((prev) => {
        if (!prev || prev !== rid) return prev;
        if (reason === 'arrived') {
            try { sendMessage('navmeshRouteStop', { routeId: rid }); } catch {}
            s.setActiveSpotRouteId((cur) => (cur === rid ? null : cur));
        } else {
            const spot = s.navigationSpotsRef.current.find((sp) => sp.id === rid);
            if (spot) {
                try {
                    sendMessage('navmeshRouteCalculate', {
                        routeId: rid,
                        startpointPath: '/World/PlayerCharacter',
                        endpointPath: spot.primPath,
                        drawPath: true,
                        enablePeriodicRecalc: true,
                        startUseGround: true,
                    });
                } catch {}
            }
        }
        if (reason !== 'interrupted') {
            try { sendMessage('navigationStateSet', { movementMode: 'pointClick', autoMove: false, routeId: 'player', endPos: null, endpointPath: null }); } catch {}
        }
        return null;
    });

    // Seat auto-move
    if (rid === 'seat_nav') {
        s.setMovingToSeatId((prev) => {
            if (!prev) return prev;
            if (reason === 'arrived') {
                try { sendMessage('seatNavigate', { seatNumber: prev, action: 'stop' }); } catch {}
                try { sendMessage('navmeshRouteStop', { routeId: 'player' }); } catch {}
                s.setSeatArrivalLabel(prev);
                s.setActiveSeatRouteId(null);
                s.lastSeatPositionRef.current = null;
                revertWheelchairMode(s);
                showTriggerNotification(s, 'You have arrived at seat', 'navigation_arrival');
                scheduleSeatArrivalCelebration(s);
            } else {
                const pos = s.lastSeatPositionRef.current;
                if (pos && pos.length >= 3) {
                    try { sendMessage('seatNavigate', { seatNumber: prev }); } catch {}
                }
            }
            if (reason !== 'interrupted') {
                try { sendMessage('navigationStateSet', { movementMode: 'pointClick', autoMove: false, routeId: 'player', endPos: null, endpointPath: null }); } catch {}
            }
            return null;
        });
    }

    // Exit auto-move
    if (rid === 'exit_nav') {
        s.setMovingToExitId((prev) => {
            if (!prev) return prev;
            if (reason === 'arrived') {
                try { sendMessage('navmeshRouteStop', { routeId: 'exit_nav' }); } catch {}
                s.setActiveExitRouteId(null);
                s.lastExitPrimPathRef.current = null;
            } else {
                const primPath = s.lastExitPrimPathRef.current;
                if (primPath) {
                    try {
                        sendMessage('navmeshRouteCalculate', {
                            routeId: 'exit_nav',
                            startpointPath: '/World/PlayerCharacter',
                            endpointPath: primPath,
                            drawPath: true,
                            enablePeriodicRecalc: true,
                            startUseGround: true,
                        });
                    } catch {}
                }
            }
            if (reason !== 'interrupted') {
                try { sendMessage('navigationStateSet', { movementMode: 'pointClick', autoMove: false, routeId: 'player', endPos: null, endpointPath: null }); } catch {}
            }
            return null;
        });
    }

    // Restroom auto-move
    if (rid === 'restroom_nav') {
        s.setMovingToRestroomId((prev) => {
            if (!prev) return prev;
            if (reason === 'arrived') {
                try { sendMessage('navmeshRouteStop', { routeId: 'restroom_nav' }); } catch {}
                s.setActiveRestroomRouteId(null);
                const arrivedPath = s.lastRestroomPrimPathRef.current;
                s.lastRestroomPrimPathRef.current = null;
                const restroomName = arrivedPath
                    ? arrivedPath.replace(/^.*\/toilet_/, '').replace(/_/g, ' ').replace(/\b\w/g, (c: string) => c.toUpperCase())
                    : 'restroom';
                showTriggerNotification(s, `You have arrived at ${restroomName}`, 'navigation_arrival');
            } else {
                const primPath = s.lastRestroomPrimPathRef.current;
                if (primPath) {
                    try {
                        sendMessage('navmeshRouteCalculate', {
                            routeId: 'restroom_nav',
                            startpointPath: '/World/PlayerCharacter',
                            endpointPath: primPath,
                            drawPath: true,
                            enablePeriodicRecalc: true,
                            startUseGround: true,
                        });
                    } catch {}
                }
            }
            if (reason !== 'interrupted') {
                try { sendMessage('navigationStateSet', { movementMode: 'pointClick', autoMove: false, routeId: 'player', endPos: null, endpointPath: null }); } catch {}
            }
            return null;
        });
    }

    // Quiet zone auto-move
    if (rid === 'quiet_zone_nav') {
        s.setMovingToQuietZoneId((prev) => {
            if (!prev) return prev;
            if (reason === 'arrived') {
                try { sendMessage('navmeshRouteStop', { routeId: 'quiet_zone_nav' }); } catch {}
                s.setActiveQuietZoneRouteId(null);
                const arrivedPath = s.lastQuietZonePrimPathRef.current;
                s.lastQuietZonePrimPathRef.current = null;
                const zoneName = arrivedPath
                    ? arrivedPath.replace(/^.*\/quiet_zone_/, 'Quiet zone ').replace(/_/g, ' ')
                    : 'quiet zone';
                showTriggerNotification(s, `You have arrived at ${zoneName}`, 'navigation_arrival');
            } else {
                const primPath = s.lastQuietZonePrimPathRef.current;
                if (primPath) {
                    try {
                        sendMessage('navmeshRouteCalculate', {
                            routeId: 'quiet_zone_nav',
                            startpointPath: '/World/PlayerCharacter',
                            endpointPath: primPath,
                            drawPath: true,
                            enablePeriodicRecalc: true,
                            startUseGround: true,
                        });
                    } catch {}
                }
            }
            if (reason !== 'interrupted') {
                try { sendMessage('navigationStateSet', { movementMode: 'pointClick', autoMove: false, routeId: 'player', endPos: null, endpointPath: null }); } catch {}
            }
            return null;
        });
    }

    // Ground point-and-click (Kit routeId "player"): clear path measure and sync auto-move when walk finishes.
    if (rid === 'player' && reason === 'arrived') {
        try {
            sendMessage('navmeshRouteStop', { routeId: 'player' });
        } catch {
            /* stream */
        }
        s.setRouteMeasureByRouteId((prev) => {
            const next = { ...prev };
            delete next.player;
            delete next.default;
            return next;
        });
        syncNavigationAutoMoveOff();
    }
}

function handleRouteArrival(event: any, s: EventStateSetters): void {
    const p = event.payload || {};
    const rid = String(p.routeId || '');
    // Reserved: Kit does not send proximityOnly today; kept for backward compatibility.
    if (p.proximityOnly === true) {
        return;
    }
    console.log(`[navmeshRouteArrival] Route "${rid}" — player reached destination`);

    if (rid === 'seat_nav') {
        // manualNearDestination: free point-and-click near seat (autoMove off). Same CU as auto-walk
        // completion (autoMoveStatus): celebration overlay, seat label, arena face — not a dev-only toast.
        s.setActiveSeatRouteId((prev) => {
            if (!prev || prev.includes(':')) return prev;
            try {
                sendMessage('seatNavigate', { seatNumber: prev, action: 'stop' });
            } catch {
                /* stream */
            }
            try {
                sendMessage('navmeshRouteStop', { routeId: 'player' });
            } catch {
                /* stream */
            }
            s.setSeatArrivalLabel(prev);
            revertWheelchairMode(s);
            showTriggerNotification(s, 'You have arrived at seat', 'navigation_arrival');
            scheduleSeatArrivalCelebration(
                s,
                p.manualNearDestination === true ? { skipFaceTowardCenter: true } : undefined,
            );
            return null;
        });
        s.setMovingToSeatId(null);
        s.lastSeatPositionRef.current = null;
        s.setRouteMeasureByRouteId((prev) => {
            const next = { ...prev };
            delete next.seat_nav;
            return next;
        });
        syncNavigationAutoMoveOff();
    }

    if (rid === 'exit_nav') {
        s.setActiveExitRouteId(null);
        s.setMovingToExitId(null);
        s.lastExitPrimPathRef.current = null;
        s.setRouteMeasureByRouteId((prev) => { const next = { ...prev }; delete next['exit_nav']; return next; });
        syncNavigationAutoMoveOff();
    }

    // restroom_nav / quiet_zone_nav: today = toast + measure clear only. Future CU (celebration overlay,
    // optional manualNearDestination from Kit) can mirror seat_nav: threshold map in _emit_lightweight_measure,
    // then scheduleSeatArrivalCelebration-style helper — see .cursor/rules/topics/seat-navigation.mdc.
    if (rid === 'restroom_nav') {
        const arrivedPath = s.lastRestroomPrimPathRef.current;
        s.setActiveRestroomRouteId(null);
        s.setMovingToRestroomId(null);
        s.lastRestroomPrimPathRef.current = null;
        const restroomName = arrivedPath
            ? arrivedPath.replace(/^.*\/toilet_/, '').replace(/_/g, ' ').replace(/\b\w/g, (c: string) => c.toUpperCase())
            : 'restroom';
        showTriggerNotification(s, `You have arrived at ${restroomName}`, 'navigation_arrival');
        s.setRouteMeasureByRouteId((prev) => { const next = { ...prev }; delete next['restroom_nav']; return next; });
        syncNavigationAutoMoveOff();
    }

    if (rid === 'quiet_zone_nav') {
        const arrivedPath = s.lastQuietZonePrimPathRef.current;
        s.setActiveQuietZoneRouteId(null);
        s.setMovingToQuietZoneId(null);
        s.lastQuietZonePrimPathRef.current = null;
        const zoneName = arrivedPath
            ? arrivedPath.replace(/^.*\/quiet_zone_/, 'Quiet zone ').replace(/_/g, ' ')
            : 'quiet zone';
        showTriggerNotification(s, `You have arrived at ${zoneName}`, 'navigation_arrival');
        s.setRouteMeasureByRouteId((prev) => { const next = { ...prev }; delete next['quiet_zone_nav']; return next; });
        syncNavigationAutoMoveOff();
    }
}
