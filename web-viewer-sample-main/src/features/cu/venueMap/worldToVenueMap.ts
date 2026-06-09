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

function applyScreenOffset(
    xFrac: number,
    yFrac: number,
    config: VenueMapTransformConfig,
    offset?: { x: number; y: number } | null,
): { xFrac: number; yFrac: number } {
    const dx = offset?.x ?? 0;
    const dy = offset?.y ?? 0;
    if (dx === 0 && dy === 0) return { xFrac, yFrac };
    return {
        xFrac: (xFrac * config.mapWidthSvg + dx) / config.mapWidthSvg,
        yFrac: (yFrac * config.mapHeightSvg + dy) / config.mapHeightSvg,
    };
}

export function worldXzToMapFraction(
    worldX: number,
    worldZ: number,
    config: VenueMapTransformConfig,
    originOverride?: VenueMapOriginXz | null,
    screenOffset?: { x: number; y: number } | null,
): { xFrac: number; yFrac: number } {
    const origin = originOverride ?? config.worldOriginXz;
    const { offsetX, offsetY } = worldDeltaToSvgOffset(
        worldX - origin.x,
        worldZ - origin.z,
        config,
    );
    const svgX = config.mapCenterSvg.x + offsetX;
    const svgY = config.mapCenterSvg.y + offsetY;
    return applyScreenOffset(
        svgX / config.mapWidthSvg,
        svgY / config.mapHeightSvg,
        config,
        screenOffset,
    );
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
    originOverride?: VenueMapOriginXz | null,
): VenueMapPinPlacement[] {
    return markers.map((marker) => {
        const { xFrac, yFrac } = worldXzToMapFraction(
            marker.worldX,
            marker.worldZ,
            config,
            originOverride,
            config.pinOffsetSvg,
        );
        return { marker, xFrac, yFrac };
    });
}

/** Live player arrow centre on the schematic (fractions of map viewBox). */
export function placeVenueMapPlayer(
    worldX: number,
    worldZ: number,
    config: VenueMapTransformConfig,
    originOverride?: VenueMapOriginXz | null,
): { xFrac: number; yFrac: number } {
    return worldXzToMapFraction(
        worldX,
        worldZ,
        config,
        originOverride,
        config.playerOffsetSvg,
    );
}
