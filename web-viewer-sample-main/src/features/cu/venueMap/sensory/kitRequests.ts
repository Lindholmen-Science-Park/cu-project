import { sendMessage } from '../../../streaming/messaging';

export const VENUE_MAP_SENSORY_MODE = 'map_overlay' as const;

export type VenueMapSensoryWindow = 'live' | 'range';

export interface VenueMapSensoryStartOptions {
    window?: VenueMapSensoryWindow;
    day?: string;
    end?: string;
    refresh?: boolean;
}

/** Crowd density for the venue schematic. Live is a short snapshot; a period is up to a week. */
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
        ...(options.refresh ? { refresh: true } : {}),
    });
}

export function requestVenueMapSensoryStop(): void {
    sendMessage('cameraDataVisualizationRequest', {
        action: 'stop',
        mode: VENUE_MAP_SENSORY_MODE,
    });
}
