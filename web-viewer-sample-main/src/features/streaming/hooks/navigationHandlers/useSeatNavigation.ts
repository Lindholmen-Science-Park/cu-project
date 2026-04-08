import { useState, useCallback, useRef } from 'react';
import { sendMessage } from '../../messaging';
import type { RouteMeasure } from '../../types';
import { SeatQuery } from '../../widgets/SeatNavigateWidget';
import { beginViewTransition } from '../../viewTransition';

export function useSeatNavigation(
    setRouteMeasureByRouteId: React.Dispatch<React.SetStateAction<Record<string, RouteMeasure>>>,
    revertWheelchairMode: () => void,
) {
    const [activeSeatRouteId, setActiveSeatRouteId] = useState<string | null>(null);
    const [movingToSeatId, setMovingToSeatId] = useState<string | null>(null);
    const lastSeatPositionRef = useRef<number[] | null>(null);
    const [seatingLayout, setSeatingLayout] = useState<string | null>(null);
    const [availableSeatingLayouts, setAvailableSeatingLayouts] = useState<string[]>([]);
    const [seatWidgetOpen, setSeatWidgetOpen] = useState(false);

    const handleSeatNavigate = useCallback((query: SeatQuery) => {
        const seatPayload: Record<string, any> = { section: query.section, row: query.row, seat: query.seat };
        if (query.useWaypoints === false) seatPayload.useWaypoints = false;
        const seatKey = `${query.section}-${query.row}-${query.seat}`;
        if (activeSeatRouteId === seatKey) {
            if (movingToSeatId) {
                try { sendMessage('navigationStateSet', { movementMode: 'pointClick', autoMove: false, routeId: 'player', endPos: null, endpointPath: null }); } catch {}
                setMovingToSeatId(null);
            }
            try { sendMessage('seatNavigate', { ...seatPayload, action: 'stop' }); } catch {}
            try { sendMessage('navmeshRouteStop', { routeId: 'player' }); } catch {}
            setActiveSeatRouteId(null);
            lastSeatPositionRef.current = null;
            revertWheelchairMode();
            console.log(`Seat route stopped: ${seatKey}`);
            return;
        }
        if (movingToSeatId) {
            try { sendMessage('navigationStateSet', { movementMode: 'pointClick', autoMove: false, routeId: 'player', endPos: null, endpointPath: null }); } catch {}
            setMovingToSeatId(null);
        }
        if (activeSeatRouteId && !activeSeatRouteId.startsWith('not_found:') && !activeSeatRouteId.startsWith('not_available:')) {
            try { sendMessage('seatNavigate', { section: activeSeatRouteId.split('-')[0], row: activeSeatRouteId.split('-')[1], seat: activeSeatRouteId.split('-').slice(2).join('-'), action: 'stop' }); } catch {}
        }
        lastSeatPositionRef.current = null;
        setActiveSeatRouteId(seatKey);
        try { sendMessage('seatNavigate', seatPayload); } catch {}
        console.log(`Seat navigate request sent: ${seatKey}`);
    }, [activeSeatRouteId, movingToSeatId, revertWheelchairMode]);

    const handleSeatMoveStart = useCallback(() => {
        if (!activeSeatRouteId || activeSeatRouteId.includes(':')) return;
        const pos = lastSeatPositionRef.current;
        if (!pos || pos.length < 3) return;
        setMovingToSeatId(activeSeatRouteId);
        try {
            sendMessage('navigationStateSet', { movementMode: 'pointClick', autoMove: true, routeId: 'seat_nav', endPos: pos, endpointPath: null });
        } catch {}
        console.log(`Seat auto-move started: seat ${activeSeatRouteId}`);
    }, [activeSeatRouteId]);

    const handleSeatMoveStop = useCallback(() => {
        if (!movingToSeatId) return;
        const seatNum = movingToSeatId;
        try { sendMessage('navigationStateSet', { movementMode: 'pointClick', autoMove: false, routeId: 'player', endPos: null, endpointPath: null }); } catch {}
        setMovingToSeatId(null);
        console.log(`Seat auto-move stopped: seat ${seatNum}`);
    }, [movingToSeatId]);

    const handleSeatRouteDismiss = useCallback(() => {
        if (movingToSeatId) {
            try { sendMessage('navigationStateSet', { movementMode: 'pointClick', autoMove: false, routeId: 'player', endPos: null, endpointPath: null }); } catch {}
            setMovingToSeatId(null);
        }
        const rid = activeSeatRouteId;
        if (!rid) return;
        if (!rid.includes(':')) {
            const parts = rid.split('-');
            if (parts.length >= 3) {
                try {
                    sendMessage('seatNavigate', {
                        section: parts[0],
                        row: parts[1],
                        seat: parts.slice(2).join('-'),
                        action: 'stop',
                    });
                } catch {}
            }
        }
        try { sendMessage('navmeshRouteStop', { routeId: 'player' }); } catch {}
        setActiveSeatRouteId(null);
        lastSeatPositionRef.current = null;
        revertWheelchairMode();
        setRouteMeasureByRouteId((prev) => {
            const next = { ...prev };
            delete next['seat_nav'];
            return next;
        });
    }, [activeSeatRouteId, movingToSeatId, revertWheelchairMode, setRouteMeasureByRouteId]);

    const handleSeatTeleport = useCallback((query: SeatQuery) => {
        if (!query.section || !query.row || !query.seat) return;
        if (movingToSeatId) {
            try { sendMessage('navigationStateSet', { movementMode: 'pointClick', autoMove: false, routeId: 'player', endPos: null, endpointPath: null }); } catch {}
            setMovingToSeatId(null);
        }
        if (activeSeatRouteId && !activeSeatRouteId.includes(':')) {
            try { sendMessage('seatNavigate', { section: activeSeatRouteId.split('-')[0], row: activeSeatRouteId.split('-')[1], seat: activeSeatRouteId.split('-').slice(2).join('-'), action: 'stop' }); } catch {}
            setActiveSeatRouteId(null);
            lastSeatPositionRef.current = null;
        }
        const seatPayload = { section: query.section, row: query.row, seat: query.seat };
        beginViewTransition({
            target: 'firstPerson',
            message: 'Teleporting\u2026',
            onFadeOutComplete: () => {
                try {
                    sendMessage('seatTeleport', seatPayload);
                } catch {
                    /* stream channel */
                }
                console.log(`Seat teleport request sent: ${query.section}-${query.row}-${query.seat}`);
            },
        });
    }, [activeSeatRouteId, movingToSeatId]);

    const handleRefreshSeatRouteMeasure = useCallback(() => {
        if (!activeSeatRouteId || activeSeatRouteId.includes(':')) return;
        const parts = activeSeatRouteId.split('-');
        if (parts.length < 3) return;
        try { sendMessage('seatNavigate', { section: parts[0], row: parts[1], seat: parts.slice(2).join('-') }); } catch {}
    }, [activeSeatRouteId]);

    const handleSeatingLayoutChange = useCallback((variant: string) => {
        try { sendMessage('seatLayoutChange', { variant }); } catch {}
        console.log(`Seating layout change request sent: ${variant}`);
    }, []);

    return {
        activeSeatRouteId, setActiveSeatRouteId,
        movingToSeatId, setMovingToSeatId,
        lastSeatPositionRef,
        seatingLayout, setSeatingLayout,
        availableSeatingLayouts, setAvailableSeatingLayouts,
        seatWidgetOpen, setSeatWidgetOpen,
        handleSeatNavigate,
        handleSeatMoveStart,
        handleSeatMoveStop,
        handleSeatRouteDismiss,
        handleSeatTeleport,
        handleRefreshSeatRouteMeasure,
        handleSeatingLayoutChange,
    };
}
