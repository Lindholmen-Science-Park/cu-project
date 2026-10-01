export const TRAFFIC_SLIDER_DEBOUNCE_MS = 150;
export const JOYSTICK_INPUT_THROTTLE_MS = 33; // ~30 Hz
export const DEBUG_VERBOSE = false;
export const PRESET_COST_VALUE = 5;

export const FIXED_CAMERAS = [
    { id: 'camera_vip_entrance', label: 'VIP Entrance' },
    { id: 'camera_main_entrance_exit', label: 'Main Exit' },
    { id: 'camera_main_entrance_entry', label: 'Main Entry' },
    { id: 'camera_cctv_01', label: 'CCTV 1' },
    { id: 'camera_cctv_02', label: 'CCTV 2' },
    { id: 'camera_cctv_03', label: 'CCTV 3' },
    { id: 'camera_cctv_04', label: 'CCTV 4' },
    { id: 'camera_cctv_05', label: 'CCTV 5' },
    { id: 'camera_cctv_06', label: 'CCTV 6' },
    { id: 'camera_cctv_07', label: 'CCTV 7' },
] as const;

export function isPlacedCameraId(cameraId: string | null | undefined): boolean {
    return !!cameraId && cameraId.startsWith('placed_cam_');
}

/** Scene cameras from FIXED_CAMERAS or session placed cameras — editable in FixedCameraBar. */
export function isEditableFixedCameraId(cameraId: string | null | undefined): boolean {
    if (!cameraId) return false;
    if (isPlacedCameraId(cameraId)) return true;
    return FIXED_CAMERAS.some((c) => c.id === cameraId);
}

let _messageSender: ((eventType: string, payload: Record<string, any>) => void) | null = null;

export function setMessageSender(fn: ((eventType: string, payload: Record<string, any>) => void) | null): void {
    _messageSender = fn;
}

export function sendMessage(eventType: string, payload: Record<string, any> = {}): void {
    _messageSender?.(eventType, payload);
}

export function isMessagingAvailable(): boolean {
    return _messageSender != null;
}

/** High-frequency Kit events — silent unless DEBUG_VERBOSE (handlers may still log summaries). */
const SILENT_EVENT_TYPES = new Set([
    'loading.phase',
    'npcNearestUpdate',
    'iconNearestUpdate',
    'playerPose',
    'kitFpsSync',
    'worldStateSync',
    'environmentalSoundAudibility',
    'environmentalSoundsStatus',
    'changeResolutionConfirmation',
    'uiInteractionBoxesUpdate',
    'peopleAgentsBubbles',
    'birdEyeRouteOverlay',
    'soundLocationsSync',
    'interactionPointsSync',
    'sceneListSync',
    'cameraDataVisualizationMapOverlay',
    'cameraDataVisualizationMapEstimate',
]);

export function shouldLogEvent(event: any): boolean {
    if (!event || typeof event !== 'object') return false;
    if (DEBUG_VERBOSE) return true;
    if (event.event_type && SILENT_EVENT_TYPES.has(event.event_type)) return false;
    if (event.type === 'info' && event.title === 'unknown' && event.status === 100) return false;
    if (event.type === 'info' && event.detail && typeof event.detail === 'string') {
        if (event.detail.includes('##[') || (event.detail.includes('{') && event.detail.includes('}'))) return false;
    }
    return !!(event.event_type || event.action || event.type === 'error');
}
