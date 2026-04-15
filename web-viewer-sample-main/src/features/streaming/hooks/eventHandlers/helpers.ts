/**
 * Shared utility functions extracted from event handler logic to avoid
 * repeating the same timer-based notification / celebration patterns.
 */

import { sendMessage } from '../../messaging';

export function revertWheelchairMode(ctx: { setNavmeshMode: React.Dispatch<React.SetStateAction<'wheelchair' | 'walking'>> }): void {
    ctx.setNavmeshMode((prev) => {
        if (prev !== 'wheelchair') return prev;
        try { sendMessage('navmeshModeSet', { mode: 'walking' }); } catch {}
        return 'walking';
    });
}

export interface TriggerNotificationContext {
    setTriggerZoneNotification: React.Dispatch<React.SetStateAction<{ message: string; zoneType: string } | null>>;
    triggerZoneTimerRef: React.MutableRefObject<number | null>;
}

export function showTriggerNotification(
    ctx: TriggerNotificationContext,
    message: string,
    zoneType: string,
    durationMs = 5000,
): void {
    if (ctx.triggerZoneTimerRef.current) window.clearTimeout(ctx.triggerZoneTimerRef.current);
    ctx.setTriggerZoneNotification({ message, zoneType });
    ctx.triggerZoneTimerRef.current = window.setTimeout(() => {
        ctx.setTriggerZoneNotification(null);
        ctx.triggerZoneTimerRef.current = null;
    }, durationMs);
}

export interface SeatCelebrationContext {
    setSeatArrivalCelebrationVisible: React.Dispatch<React.SetStateAction<boolean>>;
    seatArrivalCelebrationTimerRef: React.MutableRefObject<number | null>;
}

/** Seat teleport sets facing on Kit; skip smooth turn to avoid double-rotation. */
export interface SeatArrivalCelebrationOptions {
    skipFaceTowardCenter?: boolean;
}

export function scheduleSeatArrivalCelebration(
    ctx: SeatCelebrationContext,
    options?: SeatArrivalCelebrationOptions,
): void {
    if (ctx.seatArrivalCelebrationTimerRef.current) window.clearTimeout(ctx.seatArrivalCelebrationTimerRef.current);
    ctx.setSeatArrivalCelebrationVisible(true);
    if (!options?.skipFaceTowardCenter) {
        try {
            sendMessage('playerFaceStadiumCenter', {});
        } catch {
            /* stream may not be ready */
        }
    }
    ctx.seatArrivalCelebrationTimerRef.current = window.setTimeout(() => {
        ctx.setSeatArrivalCelebrationVisible(false);
        ctx.seatArrivalCelebrationTimerRef.current = null;
    }, 5000);
}

export interface PoiArrivalContext {
    setPoiArrivalVisible: React.Dispatch<React.SetStateAction<boolean>>;
    poiArrivalTimerRef: React.MutableRefObject<number | null>;
    setPoiArrivalLabel: React.Dispatch<React.SetStateAction<string | null>>;
}

export function schedulePoiArrival(
    ctx: PoiArrivalContext,
    label: string,
    durationMs = 5000,
): void {
    if (ctx.poiArrivalTimerRef.current) window.clearTimeout(ctx.poiArrivalTimerRef.current);
    ctx.setPoiArrivalLabel(label);
    ctx.setPoiArrivalVisible(true);
    ctx.poiArrivalTimerRef.current = window.setTimeout(() => {
        ctx.setPoiArrivalVisible(false);
        ctx.poiArrivalTimerRef.current = null;
    }, durationMs);
}
