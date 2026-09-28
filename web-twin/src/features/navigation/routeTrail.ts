import mapboxgl, { type Map as MapboxMap } from 'mapbox-gl';

/** Destination disc only — the path itself is the Mapbox line / indoor tube. */
export function attachRouteEnd(map: MapboxMap, coordinates: [number, number][]): () => void {
  const dest = coordinates[coordinates.length - 1];
  if (!dest) return () => undefined;
  const el = document.createElement('div');
  el.className = 'route-crumb route-crumb--end';
  el.setAttribute('aria-hidden', 'true');
  const marker = new mapboxgl.Marker({
    element: el,
    anchor: 'center',
    pitchAlignment: 'viewport',
    rotationAlignment: 'viewport',
  })
    .setLngLat(dest)
    .addTo(map);
  return () => {
    marker.remove();
  };
}
