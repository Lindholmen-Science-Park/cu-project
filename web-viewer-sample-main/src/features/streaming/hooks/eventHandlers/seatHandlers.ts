import { sendMessage } from '../../messaging';
import type { EventStateSetters } from './types';
import { showTriggerNotification, scheduleSeatArrivalCelebration, schedulePoiArrival, revertWheelchairMode } from './helpers';

export function handleSeatEvents(event: any, s: EventStateSetters): void {
    if (event.event_type === 'seatNavigateResult') {
        const seatNum = event.payload?.seatNumber;
        if (event.payload?.success === false) {
            const errorType = event.payload?.error === 'not_available' ? 'not_available' : 'not_found';
            s.setActiveSeatRouteId(`${errorType}:${seatNum}`);
            s.lastSeatPositionRef.current = null;
            setTimeout(() => s.setActiveSeatRouteId((prev) => prev === `${errorType}:${seatNum}` ? null : prev), 3000);
        } else if (event.payload?.success && Array.isArray(event.payload?.position)) {
            s.lastSeatPositionRef.current = event.payload.position;
        }
        return;
    }

    if (event.event_type === 'seatTeleportResult') {
        const seatNum = event.payload?.seatNumber;
        if (event.payload?.success) {
            s.setSeatArrivalLabel(String(seatNum || ''));
            s.setActiveSeatRouteId(null);
            s.setMovingToSeatId(null);
            s.lastSeatPositionRef.current = null;
            revertWheelchairMode(s);
            if (s.appModeRef.current === 'cu') {
                scheduleSeatArrivalCelebration(s, { skipFaceTowardCenter: true });
            } else {
                showTriggerNotification(s, `Teleported to seat ${seatNum}`, 'navigation_arrival');
            }
        } else if (event.payload?.success === false) {
            const errorType = event.payload?.error === 'not_available' ? 'not_available' : 'not_found';
            s.setActiveSeatRouteId(`${errorType}:${seatNum}`);
            setTimeout(() => s.setActiveSeatRouteId((prev) => prev === `${errorType}:${seatNum}` ? null : prev), 3000);
        }
        return;
    }

    if (event.event_type === 'poiTeleportResult') {
        if (event.payload?.success) {
            const primPath = event.payload?.primPath || '';
            const label = primPath ? primPath.replace(/^.*\//, '') : 'location';
            if (s.appModeRef.current === 'cu') {
                schedulePoiArrival(s, label);
            } else {
                showTriggerNotification(s, `Teleported to ${label}`, 'navigation_arrival');
            }
        }
        return;
    }

    if (event.event_type === 'geoTeleportResult') {
        const p = event.payload;
        console.log('[geoTeleportResult] Kit spawn outcome', {
            success: p?.success,
            latitude: p?.latitude,
            longitude: p?.longitude,
            height: p?.height,
            positionSceneCm: p?.position,
            error: p?.success === false ? p?.error : undefined,
        });
        if (p?.success) {
            if (s.appModeRef.current === 'cu') {
                schedulePoiArrival(s, 'map location');
            } else {
                showTriggerNotification(s, 'Teleported to map location', 'navigation_arrival');
            }
        }
        return;
    }

    if (event.event_type === 'seatLayoutChanged') {
        if (event.payload?.success) {
            s.setSeatingLayout(event.payload.variant);
            if (Array.isArray(event.payload.variants) && event.payload.variants.length > 0) {
                s.setAvailableSeatingLayouts(event.payload.variants);
            }
            console.log(`Seating layout switched to: ${event.payload.variant}`);
        } else {
            console.warn(`Seating layout switch failed: ${event.payload?.error}`);
        }
        return;
    }
}
