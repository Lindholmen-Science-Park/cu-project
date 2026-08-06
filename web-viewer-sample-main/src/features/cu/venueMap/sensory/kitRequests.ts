import { sendMessage } from '../../../streaming/messaging';

export const VENUE_MAP_SENSORY_MODE = 'map_overlay' as const;

/** One-shot full-timeline crowd density for the venue schematic. */
export function requestVenueMapSensoryStart(): void {
    sendMessage('cameraDataVisualizationRequest', {
        action: 'start',
        mode: VENUE_MAP_SENSORY_MODE,
        playback: 'timeline',
    });
}

export function requestVenueMapSensoryStop(): void {
    sendMessage('cameraDataVisualizationRequest', {
        action: 'stop',
        mode: VENUE_MAP_SENSORY_MODE,
    });
}
