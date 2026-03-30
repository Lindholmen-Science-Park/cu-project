/**
 * Shared utility functions extracted from event handler logic to avoid
 * repeating the same timer-based notification / celebration patterns.
 */

import { sendMessage } from '../../streamConstants';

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

export function scheduleSeatArrivalCelebration(ctx: SeatCelebrationContext): void {
    if (ctx.seatArrivalCelebrationTimerRef.current) window.clearTimeout(ctx.seatArrivalCelebrationTimerRef.current);
    ctx.setSeatArrivalCelebrationVisible(true);
    ctx.seatArrivalCelebrationTimerRef.current = window.setTimeout(() => {
        ctx.setSeatArrivalCelebrationVisible(false);
        ctx.seatArrivalCelebrationTimerRef.current = null;
    }, 5000);
}
