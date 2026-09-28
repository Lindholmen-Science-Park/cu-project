/** Skandinavium CesiumGeoreference origin (`city_tile_georef.json` runtimeAnchor). */
export const SKANDINAVIUM_WGS84 = {
  longitude: 11.987666514336354,
  latitude: 57.69924423840406,
} as const;

/** Current main_scene `metersPerUnit` (cm stage). */
const USD_METERS_PER_UNIT = 0.01;

const METERS_PER_DEG_LAT = 111_320;

/**
 * USD world XZ (Y-up, +X east, −Z north) → WGS84 lon/lat.
 * Local ENU around the Cesium origin — stadium-scale pins, not a full SWEREF pipeline.
 */
function stadiumLatRad(): number {
  return (SKANDINAVIUM_WGS84.latitude * Math.PI) / 180;
}

/**
 * USD RotateY (Y-up, −Z forward / north) → Mapbox bearing (clockwise from north).
 * Local −Z after yaw θ maps to east = −sin θ, north = cos θ, so bearing = −θ.
 */
export function usdYawDegToMapBearing(yawDeg: number): number {
  return -yawDeg;
}

export function usdXzToLonLat(worldX: number, worldZ: number): { lon: number; lat: number } {
  const eastM = worldX * USD_METERS_PER_UNIT;
  const northM = -worldZ * USD_METERS_PER_UNIT;
  const lat = SKANDINAVIUM_WGS84.latitude + northM / METERS_PER_DEG_LAT;
  const lon = SKANDINAVIUM_WGS84.longitude + eastM / (METERS_PER_DEG_LAT * Math.cos(stadiumLatRad()));
  return { lon, lat };
}

/** Inverse of `usdXzToLonLat` for schematic indoor paths. */
export function lonLatToUsdXz(lon: number, lat: number): { x: number; z: number } {
  const eastM = (lon - SKANDINAVIUM_WGS84.longitude) * METERS_PER_DEG_LAT * Math.cos(stadiumLatRad());
  const northM = (lat - SKANDINAVIUM_WGS84.latitude) * METERS_PER_DEG_LAT;
  return {
    x: eastM / USD_METERS_PER_UNIT,
    z: -northM / USD_METERS_PER_UNIT,
  };
}

/** Mapbox-style bearing (degrees CW from north) of a USD XZ segment. */
export function usdXzHeadingDeg(
  from: { x: number; z: number },
  to: { x: number; z: number },
): number {
  const eastM = (to.x - from.x) * USD_METERS_PER_UNIT;
  const northM = -(to.z - from.z) * USD_METERS_PER_UNIT;
  if (eastM === 0 && northM === 0) return Number.NaN;
  const deg = (Math.atan2(eastM, northM) * 180) / Math.PI;
  return (deg + 360) % 360;
}

export function headingDeltaDeg(fromDeg: number, toDeg: number): number {
  let delta = toDeg - fromDeg;
  while (delta > 180) delta -= 360;
  while (delta < -180) delta += 360;
  return delta;
}

export function parseUsdPosition(value: unknown): { x: number; y: number; z: number } | null {
  if (Array.isArray(value) && value.length >= 3) {
    const x = Number(value[0]);
    const y = Number(value[1]);
    const z = Number(value[2]);
    if (![x, y, z].every(Number.isFinite)) return null;
    return { x, y, z };
  }
  if (!value || typeof value !== 'object' || Array.isArray(value)) return null;
  const rec = value as Record<string, unknown>;
  const x = Number(rec.x);
  const y = Number(rec.y);
  const z = Number(rec.z);
  if (![x, y, z].every(Number.isFinite)) return null;
  return { x, y, z };
}
