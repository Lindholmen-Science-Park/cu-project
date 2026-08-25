/**
 * First-person look: three equal-height bands of `#remote-video`.
 * Y is 0 at the top of the element. Bird-eye must not use these.
 */
export type TouchLookZoneSpeeds = {
    top: number;
    mid: number;
    bottom: number;
};

export const TOUCH_LOOK_ZONE_SPEED_TOP = 1.6;
export const TOUCH_LOOK_ZONE_SPEED_MID = 1.0;
export const TOUCH_LOOK_ZONE_SPEED_BOTTOM = 0.5;

export const TOUCH_LOOK_ZONE_SPEED_DEFAULTS: TouchLookZoneSpeeds = {
    top: TOUCH_LOOK_ZONE_SPEED_TOP,
    mid: TOUCH_LOOK_ZONE_SPEED_MID,
    bottom: TOUCH_LOOK_ZONE_SPEED_BOTTOM,
};

export function clampTouchLookZoneSpeed(value: number): number {
    return Math.max(0.1, Math.min(3.0, value));
}

export function touchLookZoneSpeedFromY01(
    yFromTop01: number,
    speeds: TouchLookZoneSpeeds = TOUCH_LOOK_ZONE_SPEED_DEFAULTS,
): number {
    const y = Number.isFinite(yFromTop01) ? Math.max(0, Math.min(1, yFromTop01)) : 0.5;
    if (y < 1 / 3) return clampTouchLookZoneSpeed(speeds.top);
    if (y < 2 / 3) return clampTouchLookZoneSpeed(speeds.mid);
    return clampTouchLookZoneSpeed(speeds.bottom);
}

export function touchLookZoneSpeedFromClientY(
    clientY: number,
    element: Element,
    speeds: TouchLookZoneSpeeds = TOUCH_LOOK_ZONE_SPEED_DEFAULTS,
): number {
    const rect = element.getBoundingClientRect();
    if (rect.height <= 0) return clampTouchLookZoneSpeed(speeds.mid);
    return touchLookZoneSpeedFromY01((clientY - rect.top) / rect.height, speeds);
}
