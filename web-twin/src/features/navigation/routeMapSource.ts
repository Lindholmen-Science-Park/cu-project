import type { Map as MapboxMap } from 'mapbox-gl';

import type { WalkingRoute } from './routeTypes';

const ROUTE_SOURCE_ID = 'web-twin-route';
const ROUTE_LAYER_CASING = 'web-twin-route-casing';
const ROUTE_LAYER_LINE = 'web-twin-route-line';

/** Strip the old Mapbox polyline so OSM and Gate share the crumb trail. */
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
