export const TRAFFIC_SLIDER_DEBOUNCE_MS = 150;
export const JOYSTICK_INPUT_THROTTLE_MS = 33; // ~30 Hz
export const DEBUG_VERBOSE = false;
export const PRESET_COST_VALUE = 5;

export const FIXED_CAMERAS = [
    { id: 'camera_vip_entrance', label: 'VIP Entrance' },
    { id: 'camera_main_entrance_exit', label: 'Main Exit' },
    { id: 'camera_main_entrance_entry', label: 'Main Entry' },
];

export function sendMessage(eventType: string, payload: Record<string, any> = {}): void {
    (window as any).sendCustomMessage?.(eventType, payload);
}

export function shouldLogEvent(event: any): boolean {
    if (!event || typeof event !== 'object') return false;
    if (DEBUG_VERBOSE) return true;
    if (event.type === 'info' && event.title === 'unknown' && event.status === 100) return false;
    if (event.type === 'info' && event.detail && typeof event.detail === 'string') {
        if (event.detail.includes('##[') || (event.detail.includes('{') && event.detail.includes('}'))) return false;
    }
    if (event.event_type === 'uiInteractionBoxesUpdate') return false;
    return !!(event.event_type || event.action || event.type === 'error');
}

export interface RouteMeasure {
    success: boolean;
    error?: string;
    distanceMetersBase: number;
    estimatedTimeSecondsBase: number;
    distanceMetersActual?: number;
    estimatedTimeSecondsActual?: number;
    distanceMetersCrowdDelta?: number;
    estimatedTimeSecondsCrowdDelta?: number;
    distanceMetersSoundDelta?: number;
    estimatedTimeSecondsSoundDelta?: number;
}

export interface ExitResult {
    exitRef: string | number[];
    exitId: string;
    success: boolean;
    error?: string;
    distanceMetersBase: number;
    estimatedTimeSecondsBase: number;
    distanceMetersActual: number;
    estimatedTimeSecondsActual: number;
}

export interface PoiResult {
    poiRef: string | number[];
    poiId: string;
    success: boolean;
    error?: string;
    distanceMetersBase: number;
    estimatedTimeSecondsBase: number;
    distanceMetersActual: number;
    estimatedTimeSecondsActual: number;
}

export interface OsmRouteInfo {
    distanceMeters: number;
    estimatedTimeSeconds: number;
    poiId: string;
}

export interface CameraDataStats {
    current: number;
    unique_last_1m: number;
    avg_concurrent_1m: number;
    traffic_level?: string;
}

export type CameraDepthStatus = 'idle' | 'capturing' | 'done' | 'detecting' | 'obstacles_done' | 'error';
