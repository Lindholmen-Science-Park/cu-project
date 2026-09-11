export type LngLatLike = { lng: number; lat: number };

const EARTH_RADIUS_M = 6371000;
const MIN_WALK_M = 2;
const MAX_WALK_M = 400;
const WALK_SPEED_MPS = 2.8;

function toRad(deg: number): number {
  return (deg * Math.PI) / 180;
}

export function distanceMeters(from: LngLatLike, to: LngLatLike): number {
  const dLat = toRad(to.lat - from.lat);
  const dLng = toRad(to.lng - from.lng);
  const lat1 = toRad(from.lat);
  const lat2 = toRad(to.lat);
  const a = Math.sin(dLat / 2) ** 2 + Math.cos(lat1) * Math.cos(lat2) * Math.sin(dLng / 2) ** 2;
  return 2 * EARTH_RADIUS_M * Math.asin(Math.min(1, Math.sqrt(a)));
}

/** Mapbox bearing: degrees clockwise from north (0 = north up / looking north when pitched). */
export function bearingTo(from: LngLatLike, to: LngLatLike): number {
  const lat1 = toRad(from.lat);
  const lat2 = toRad(to.lat);
  const dLng = toRad(to.lng - from.lng);
  const y = Math.sin(dLng) * Math.cos(lat2);
  const x = Math.cos(lat1) * Math.sin(lat2) - Math.sin(lat1) * Math.cos(lat2) * Math.cos(dLng);
  return (Math.atan2(y, x) * 180) / Math.PI;
}

export function lerpLngLat(from: LngLatLike, to: LngLatLike, t: number): LngLatLike {
  return {
    lng: from.lng + (to.lng - from.lng) * t,
    lat: from.lat + (to.lat - from.lat) * t,
  };
}

/** Point `meters` along Mapbox bearing (degrees clockwise from north). */
export function offsetLngLat(from: LngLatLike, bearingDeg: number, meters: number): LngLatLike {
  const angular = meters / EARTH_RADIUS_M;
  const bearing = toRad(bearingDeg);
  const lat1 = toRad(from.lat);
  const lat2 = Math.asin(Math.sin(lat1) * Math.cos(angular) + Math.cos(lat1) * Math.sin(angular) * Math.cos(bearing));
  const lng2 =
    toRad(from.lng) +
    Math.atan2(
      Math.sin(bearing) * Math.sin(angular) * Math.cos(lat1),
      Math.cos(angular) - Math.sin(lat1) * Math.sin(lat2),
    );
  return { lng: (lng2 * 180) / Math.PI, lat: (lat2 * 180) / Math.PI };
}

/** Evenly spaced points along a polyline so a walk trail can sit on the street. */
export function densifyCoordinates(
  coordinates: [number, number][],
  spacingM: number,
  maxPoints = 96,
): [number, number][] {
  if (coordinates.length < 2) return coordinates;
  const out: [number, number][] = [coordinates[0]];
  for (let i = 1; i < coordinates.length; i += 1) {
    const from = { lng: coordinates[i - 1][0], lat: coordinates[i - 1][1] };
    const to = { lng: coordinates[i][0], lat: coordinates[i][1] };
    const meters = distanceMeters(from, to);
    if (meters < 0.4) continue;
    const steps = Math.max(1, Math.round(meters / spacingM));
    for (let s = 1; s <= steps; s += 1) {
      const point = s === steps ? to : lerpLngLat(from, to, s / steps);
      out.push([point.lng, point.lat]);
    }
  }
  if (out.length <= maxPoints) return out;
  const step = (out.length - 1) / (maxPoints - 1);
  const thinned: [number, number][] = [];
  for (let i = 0; i < maxPoints; i += 1) {
    thinned.push(out[Math.round(i * step)]);
  }
  return thinned;
}

export function clampWalkDistance(from: LngLatLike, to: LngLatLike): LngLatLike | null {
  const meters = distanceMeters(from, to);
  if (meters < MIN_WALK_M) return null;
  if (meters <= MAX_WALK_M) return to;
  const t = MAX_WALK_M / meters;
  return lerpLngLat(from, to, t);
}

export function walkDurationMs(meters: number, reducedMotion: boolean): number {
  if (reducedMotion) return 0;
  return Math.round(Math.min(2800, Math.max(700, (meters / WALK_SPEED_MPS) * 1000)));
}
