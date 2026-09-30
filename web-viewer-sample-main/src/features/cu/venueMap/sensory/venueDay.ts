/** Venue clock for the sensory calendar. The events store keeps 90 days. A period is at most a week. */
export const VENUE_TIME_ZONE = 'Europe/Stockholm';
export const SENSORY_HISTORY_DAYS = 90;
export const SENSORY_RANGE_DAYS = 7;

/** Stockholm calendar day as YYYY-MM-DD, shifted by whole days from today. */
export function venueCalendarDay(offsetDays = 0): string {
    const today = new Intl.DateTimeFormat('en-CA', {
        timeZone: VENUE_TIME_ZONE,
        year: 'numeric',
        month: '2-digit',
        day: '2-digit',
    }).format(new Date());
    return shiftIsoDay(today, offsetDays);
}

export function shiftIsoDay(iso: string, offsetDays: number): string {
    const [year, month, day] = iso.split('-').map(Number);
    const shifted = new Date(Date.UTC(year, month - 1, day + offsetDays));
    const y = shifted.getUTCFullYear();
    const m = String(shifted.getUTCMonth() + 1).padStart(2, '0');
    const d = String(shifted.getUTCDate()).padStart(2, '0');
    return `${y}-${m}-${d}`;
}

/** Keep a from/to pair inside the store and at most a week long. */
export function clampVenueRange(
    from: string,
    to: string,
    edited: 'from' | 'to',
): { from: string; to: string } {
    const min = venueCalendarDay(-SENSORY_HISTORY_DAYS);
    const max = venueCalendarDay(0);
    const clip = (value: string) => (value < min ? min : value > max ? max : value);
    let start = clip(from);
    let end = clip(to);
    if (edited === 'from') {
        if (end < start) end = start;
        const latest = shiftIsoDay(start, SENSORY_RANGE_DAYS - 1);
        if (end > latest) end = latest > max ? max : latest;
    } else {
        if (start > end) start = end;
        const earliest = shiftIsoDay(end, 1 - SENSORY_RANGE_DAYS);
        if (start < earliest) start = earliest < min ? min : earliest;
    }
    return { from: start, to: end };
}

export function formatVenueDay(iso: string, language: string): string {
    const [year, month, day] = iso.split('-').map(Number);
    if (!year || !month || !day) return iso;
    return new Date(Date.UTC(year, month - 1, day, 12)).toLocaleDateString(language, {
        timeZone: 'UTC',
        weekday: 'short',
        day: 'numeric',
        month: 'short',
    });
}
