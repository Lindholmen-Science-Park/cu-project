/** v3 environmental sound types — Kit LOS audibility drives per-group gain. */

import { CU_DEFAULT_CAMERA_HEIGHT_M } from '../../cu/constants';

export const DEFAULT_LISTENER_HEIGHT_M = CU_DEFAULT_CAMERA_HEIGHT_M;

export type EnvironmentalSoundAnchor = {
    id: string;
    primPath?: string;
    position: [number, number, number];
};

export type EnvironmentalSoundDef = {
    id: string;
    file: string;
    volume?: number;
    anchors: EnvironmentalSoundAnchor[];
};

export type EnvironmentalSoundsConfig = {
    enabled: boolean;
    schemaVersion: 3;
    listenerHeightM?: number;
    checkIntervalSec?: number;
    losMaxRadiusM?: number;
    falloffStartM?: number;
    falloffEndM?: number;
    zones: EnvironmentalSoundDef[];
};

export function isLosZonesConfig(
    config: EnvironmentalSoundsConfig | null | undefined,
): config is EnvironmentalSoundsConfig {
    return Boolean(config?.enabled && config.schemaVersion === 3);
}

export function zoneVoiceDefs(config: EnvironmentalSoundsConfig): Array<{
    id: string;
    file: string;
    volume?: number;
}> {
    return config.zones.map((z) => ({
        id: z.id,
        file: z.file,
        volume: z.volume,
    }));
}
