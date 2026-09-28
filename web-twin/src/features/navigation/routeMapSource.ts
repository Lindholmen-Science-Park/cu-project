import type { GeoJSONSource, Map as MapboxMap } from 'mapbox-gl';

import type { WalkingRoute } from './routeTypes';

const ROUTE_SOURCE_ID = 'web-twin-route';
const ROUTE_LAYER_CASING = 'web-twin-route-casing';
const ROUTE_LAYER_LINE = 'web-twin-route-line';

/** Same mint + charcoal as the indoor tube and venue schematic polyline. */
const ROUTE_MINT = '#a0ffcd';
const ROUTE_CHARCOAL = '#1e1e1e';

type RouteLineData = {
  type: 'Feature';
  properties: Record<string, never>;
  geometry: { type: 'LineString'; coordinates: [number, number][] };
};

function routeFeature(coordinates: [number, number][]): RouteLineData {
  return {
    type: 'Feature',
    properties: {},
    geometry: { type: 'LineString', coordinates },
  };
}

function addRouteLayer(map: MapboxMap, id: string, paint: Record<string, unknown>): void {
  if (map.getLayer(id)) return;
  map.addLayer({
    id,
    type: 'line',
    source: ROUTE_SOURCE_ID,
    slot: 'top',
    layout: { 'line-join': 'round', 'line-cap': 'round' },
    paint,
  });
}

function ensureRouteLayers(map: MapboxMap): void {
  addRouteLayer(map, ROUTE_LAYER_CASING, {
    'line-color': ROUTE_CHARCOAL,
    'line-width': ['interpolate', ['linear'], ['zoom'], 12, 5, 15, 8, 18, 12, 21, 16],
    'line-opacity': 0.92,
  });
  addRouteLayer(map, ROUTE_LAYER_LINE, {
    'line-color': ROUTE_MINT,
    'line-width': ['interpolate', ['linear'], ['zoom'], 12, 3, 15, 5, 18, 8, 21, 11],
    'line-emissive-strength': 0.7,
  });
}

/** OSM city overview and Gate hops share the schematic line, not the crumb trail. */
export function setRouteLine(map: MapboxMap, coordinates: [number, number][]): void {
  if (coordinates.length < 2 || !map.getStyle()) return;
  const data = {
    type: 'FeatureCollection' as const,
    features: [routeFeature(coordinates)],
  };
  try {
    const existing = map.getSource(ROUTE_SOURCE_ID);
    if (existing && existing.type === 'geojson') {
      (existing as GeoJSONSource).setData(data);
    } else {
      map.addSource(ROUTE_SOURCE_ID, { type: 'geojson', data });
    }
    ensureRouteLayers(map);
  } catch (error) {
    console.error('[web-twin] route line', error);
  }
}

export function clearRouteLine(map: MapboxMap): void {
  try {
    if (map.getLayer(ROUTE_LAYER_LINE)) map.removeLayer(ROUTE_LAYER_LINE);
    if (map.getLayer(ROUTE_LAYER_CASING)) map.removeLayer(ROUTE_LAYER_CASING);
    if (map.getSource(ROUTE_SOURCE_ID)) map.removeSource(ROUTE_SOURCE_ID);
  } catch {
    /* style may still be swapping */
  }
}

export function fitMapToRoute(map: MapboxMap, route: WalkingRoute, reducedMotion: boolean): void {
  if (route.coordinates.length < 2) return;
  const dest = route.coordinates[route.coordinates.length - 1];
  const lngs = route.coordinates.map((c) => c[0]);
  const lats = route.coordinates.map((c) => c[1]);
  const span = Math.max(Math.max(...lngs) - Math.min(...lngs), Math.max(...lats) - Math.min(...lats));
  const duration = reducedMotion ? 0 : 900;
  if (span < 0.004) {
    map.easeTo({
      center: dest,
      zoom: 17.2,
      pitch: 0,
      bearing: 0,
      duration,
      essential: true,
    });
    return;
  }
  map.fitBounds(
    [
      [Math.min(...lngs), Math.min(...lats)],
      [Math.max(...lngs), Math.max(...lats)],
    ],
    {
      padding: 72,
      duration,
      maxZoom: 17.4,
      essential: true,
    },
  );
}
