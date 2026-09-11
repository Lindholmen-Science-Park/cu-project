import mapboxgl, { type Map as MapboxMap } from 'mapbox-gl';

import { distanceMeters } from '../map/walkGeo';

/** Same node-like spacing for OSM city hops and Gate indoor hops. */
export const ROUTE_CRUMB_SPACING_M = 16;

export function crumbLngLats(coordinates: [number, number][]): [number, number][] {
  if (coordinates.length === 0) return [];
  const sampled: [number, number][] = [coordinates[0]];
  for (let i = 1; i < coordinates.length; i += 1) {
    const prev = sampled[sampled.length - 1];
    const next = coordinates[i];
    const gap = distanceMeters({ lng: prev[0], lat: prev[1] }, { lng: next[0], lat: next[1] });
    const isDest = i === coordinates.length - 1;
    if (!isDest && gap < ROUTE_CRUMB_SPACING_M * 0.7) continue;
    sampled.push(next);
  }
  return sampled.length > 1 ? sampled.slice(1) : sampled;
}

export function attachRouteTrail(map: MapboxMap, coordinates: [number, number][]): () => void {
  const markers = crumbLngLats(coordinates).map((lngLat, index, points) => {
    const el = document.createElement('div');
    el.className = 'route-crumb';
    el.setAttribute('aria-hidden', 'true');
    if (index === points.length - 1) el.classList.add('route-crumb--end');
    return new mapboxgl.Marker({
      element: el,
      anchor: 'center',
      pitchAlignment: 'viewport',
      rotationAlignment: 'viewport',
    })
      .setLngLat(lngLat)
      .addTo(map);
  });
  return () => {
    markers.forEach((marker) => marker.remove());
  };
}
