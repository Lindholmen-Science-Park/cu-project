/** v3 ambient zone types — Kit LOS audibility drives per-group gain. */

import { CU_DEFAULT_CAMERA_HEIGHT_CM } from '../../cu/constants';

export const DEFAULT_LISTENER_HEIGHT_CM = CU_DEFAULT_CAMERA_HEIGHT_CM;

export type AmbientZoneAnchor = {
    id: string;
    primPath?: string;
    position: [number, number, number];
};

export type AmbientZoneDef = {
    id: string;
    file: string;
    volume?: number;
    anchors: AmbientZoneAnchor[];
};

export type AmbientZonesConfig = {
    enabled: boolean;
    schemaVersion: 3;
    listenerHeightCm?: number;
    checkIntervalSec?: number;
    losMaxRadiusCm?: number;
    falloffStartCm?: number;
    falloffEndCm?: number;
    zones: AmbientZoneDef[];
};

export function isLosZonesConfig(
    config: AmbientZonesConfig | null | undefined,
): config is AmbientZonesConfig {
    return Boolean(config?.enabled && config.schemaVersion === 3);
}

export function zoneVoiceDefs(config: AmbientZonesConfig): Array<{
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
