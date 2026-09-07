import type {
    VenueMapOriginXz,
    VenueMapPinPlacement,
    VenueMapMarker,
    VenueMapTransformConfig,
} from './venueMapTypes';

function worldDeltaToSvgOffset(
    deltaX: number,
    deltaZ: number,
    config: VenueMapTransformConfig,
): { offsetX: number; offsetY: number } {
    let offsetX = deltaX * config.svgUnitsPerWorldUnit * config.axis.x;
    let offsetY = deltaZ * config.svgUnitsPerWorldUnit * config.axis.z;

    const rotationDeg = config.layoutRotationDeg ?? 0;
    if (rotationDeg !== 0) {
        const rad = (rotationDeg * Math.PI) / 180;
        const cos = Math.cos(rad);
        const sin = Math.sin(rad);
        const rotatedX = offsetX * cos + offsetY * sin;
        const rotatedY = -offsetX * sin + offsetY * cos;
        offsetX = rotatedX;
        offsetY = rotatedY;
    }

    if (config.layoutMirrorX) {
        offsetX = -offsetX;
    }

    return { offsetX, offsetY };
}

export function worldXzToMapFraction(
    worldX: number,
    worldZ: number,
    config: VenueMapTransformConfig,
    origin: VenueMapOriginXz | null | undefined,
): { xFrac: number; yFrac: number } | null {
    if (!origin) return null;
    const { offsetX, offsetY } = worldDeltaToSvgOffset(
        worldX - origin.x,
        worldZ - origin.z,
        config,
    );
    const svgX = config.mapCenterSvg.x + offsetX;
    const svgY = config.mapCenterSvg.y + offsetY;
    return {
        xFrac: svgX / config.mapWidthSvg,
        yFrac: svgY / config.mapHeightSvg,
    };
}

/** World forward (XZ unit vector) → map-plane offset; used for player arrow heading. */
export function worldForwardToMapPlaneOffset(
    forwardX: number,
    forwardZ: number,
    config: VenueMapTransformConfig,
): { offsetX: number; offsetY: number } {
    return worldDeltaToSvgOffset(forwardX, forwardZ, config);
}

export function placeVenueMapMarkers(
    markers: VenueMapMarker[],
    config: VenueMapTransformConfig,
    origin: VenueMapOriginXz | null | undefined,
): VenueMapPinPlacement[] {
    if (!origin) return [];
    const out: VenueMapPinPlacement[] = [];
    for (const marker of markers) {
        const frac = worldXzToMapFraction(marker.worldX, marker.worldZ, config, origin);
        if (!frac) continue;
        out.push({ marker, xFrac: frac.xFrac, yFrac: frac.yFrac });
    }
    return out;
}

/** Live player arrow centre on the schematic (fractions of map viewBox). */
export function placeVenueMapPlayer(
    worldX: number,
    worldZ: number,
    config: VenueMapTransformConfig,
    origin: VenueMapOriginXz | null | undefined,
): { xFrac: number; yFrac: number } | null {
    return worldXzToMapFraction(worldX, worldZ, config, origin);
}
