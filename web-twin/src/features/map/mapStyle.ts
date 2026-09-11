import type { Map as MapboxMap } from 'mapbox-gl';

export const MAPBOX_STANDARD_STYLE = 'mapbox://styles/mapbox/standard';

export function mapboxBasemapConfig(theme: 'light' | 'dark') {
  return {
    basemap: {
      lightPreset: theme === 'dark' ? 'night' : 'day',
      show3dObjects: true,
      showPointOfInterestLabels: false,
    },
  };
}

/** Streets/dark styles: OSM footprints if Standard 3D is unavailable. */
export function addFillExtrusionBuildings(map: MapboxMap): void {
  if (map.getLayer('goteverse-3d-buildings')) return;
  const style = map.getStyle();
  if (!style?.sources || !('composite' in style.sources)) return;
  if (style.layers?.some((layer) => layer.type === 'fill-extrusion')) return;
  map.addLayer({
    id: 'goteverse-3d-buildings',
    source: 'composite',
    'source-layer': 'building',
    filter: ['==', ['get', 'extrude'], 'true'],
    type: 'fill-extrusion',
    minzoom: 14,
    paint: {
      'fill-extrusion-color': '#d8d2e8',
      'fill-extrusion-height': ['coalesce', ['get', 'height'], 8],
      'fill-extrusion-base': ['coalesce', ['get', 'min_height'], 0],
      'fill-extrusion-opacity': 0.85,
    },
  });
}
