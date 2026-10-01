import { sendMessage } from '../../../streaming/messaging';

export const VENUE_MAP_SENSORY_MODE = 'map_overlay' as const;

export type VenueMapSensoryWindow = 'live' | 'range';

export interface VenueMapSensoryStartOptions {
    window?: VenueMapSensoryWindow;
    day?: string;
    end?: string;
    /** Stockholm hour for the estimate map. Omit on Live for the last few minutes. */
    hour?: number | null;
    refresh?: boolean;
}

/** Crowd + sound layers for the venue schematic, and the hourly estimate for the window. */
export function requestVenueMapSensoryStart(options: VenueMapSensoryStartOptions = {}): void {
    const range = options.window ?? 'live';
    sendMessage('cameraDataVisualizationRequest', {
        action: 'start',
        mode: VENUE_MAP_SENSORY_MODE,
        playback: 'timeline',
        window: range,
        ...(range === 'range' && options.day && options.end
            ? { day: options.day, end: options.end }
            : {}),
        ...(options.hour != null ? { hour: options.hour } : {}),
        ...(options.refresh ? { refresh: true } : {}),
    });
}

export function requestVenueMapSensoryStop(): void {
    sendMessage('cameraDataVisualizationRequest', {
        action: 'stop',
        mode: VENUE_MAP_SENSORY_MODE,
    });
}
