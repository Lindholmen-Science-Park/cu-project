import mapboxgl, { type GeoJSONSource, type Map as MapboxMap } from 'mapbox-gl';

import type { CmsPin } from '../../services/cmsRows';
import { pinDisplayTitle, type PoiTitleTranslate } from '../../services/poiLocalizedTitle';
import { distanceMeters } from './walkGeo';

export const POI_SOURCE_ID = 'web-twin-pois';

/** CU `coin_poi_max_visible_m` — first-person coins hide beyond 50 m XZ. */
export const WALK_POI_MAX_VISIBLE_M = 50;

export function pinsWithinWalkRange(pins: CmsPin[], player: { lng: number; lat: number }): CmsPin[] {
  return pins.filter((pin) => distanceMeters(player, { lng: pin.lon, lat: pin.lat }) <= WALK_POI_MAX_VISIBLE_M);
}

const EMPTY_COLLECTION: FeatureCollection = { type: 'FeatureCollection', features: [] };

type FeatureCollection = {
  type: 'FeatureCollection';
  features: Array<{
    type: 'Feature';
    id: string;
    geometry: { type: 'Point'; coordinates: [number, number] };
    properties: { pinId: string; kind: string };
  }>;
};

export function pinColor(kind: CmsPin['kind']): string {
  if (kind === 'toilet') return '#1e1e1e';
  if (kind === 'quietArea') return '#a0ffcd';
  if (kind === 'emergencyExit') return '#c0392b';
  if (kind === 'kiosk') return '#c45c26';
  if (kind === 'ticketOffice') return '#2f6f5e';
  if (kind === 'elevator') return '#5d6d7e';
  return '#ffffff';
}

export function pinsToFeatureCollection(pins: CmsPin[]): FeatureCollection {
  return {
    type: 'FeatureCollection',
    features: pins.map((pin) => ({
      type: 'Feature',
      id: pin.id,
      geometry: { type: 'Point', coordinates: [pin.lon, pin.lat] },
      properties: { pinId: pin.id, kind: pin.kind },
    })),
  };
}

function ensurePoiLayers(map: MapboxMap): void {
  if (!map.getLayer('web-twin-pois-clusters')) {
    map.addLayer({
      id: 'web-twin-pois-clusters',
      type: 'circle',
      source: POI_SOURCE_ID,
      filter: ['has', 'point_count'],
      paint: {
        'circle-color': '#1e1e1e',
        'circle-opacity': 0,
        'circle-radius': 1,
      },
    });
  }
  if (!map.getLayer('web-twin-pois-points')) {
    map.addLayer({
      id: 'web-twin-pois-points',
      type: 'circle',
      source: POI_SOURCE_ID,
      filter: ['!', ['has', 'point_count']],
      paint: {
        'circle-opacity': 0,
        'circle-radius': 1,
      },
    });
  }
}

export function ensurePoiSource(map: MapboxMap, pins: CmsPin[]): GeoJSONSource | null {
  const data = pins.length > 0 ? pinsToFeatureCollection(pins) : EMPTY_COLLECTION;
  const existing = map.getSource(POI_SOURCE_ID);
  if (existing && existing.type === 'geojson') {
    (existing as GeoJSONSource).setData(data);
    ensurePoiLayers(map);
    return existing as GeoJSONSource;
  }
  if (!map.isStyleLoaded()) return null;
  map.addSource(POI_SOURCE_ID, {
    type: 'geojson',
    data,
    cluster: true,
    clusterMaxZoom: 17,
    clusterRadius: 64,
  });
  ensurePoiLayers(map);
  return map.getSource(POI_SOURCE_ID) as GeoJSONSource;
}

export function expandCluster(map: MapboxMap, clusterId: number, center: [number, number]): void {
  const source = map.getSource(POI_SOURCE_ID);
  if (!source || source.type !== 'geojson') return;
  const geo = source as GeoJSONSource;
  const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  const fly = (zoom: number) => {
    const nextZoom = Math.min(20, Math.max(zoom, map.getZoom() + 1));
    if (reduced) {
      map.jumpTo({ center, zoom: nextZoom });
      return;
    }
    map.easeTo({ center, zoom: nextZoom, duration: 700, essential: false });
  };
  geo.getClusterExpansionZoom(clusterId, (error, zoom) => {
    if (error || typeof zoom !== 'number') {
      fly(map.getZoom() + 1.5);
      return;
    }
    fly(zoom);
  });
}

export function createPinButton(
  pin: CmsPin,
  t: PoiTitleTranslate,
  onSelect: (pin: CmsPin) => void,
): HTMLButtonElement {
  const el = document.createElement('button');
  el.type = 'button';
  el.className = `map-pin map-pin--${pin.kind}`;
  el.setAttribute('aria-label', pinDisplayTitle(pin, t));
  el.style.background = pinColor(pin.kind);
  el.addEventListener('click', (event) => {
    event.stopPropagation();
    onSelect(pin);
  });
  return el;
}

export function createClusterButton(count: number, label: string): HTMLButtonElement {
  const el = document.createElement('button');
  el.type = 'button';
  el.className = 'map-pin-cluster';
  el.setAttribute('aria-label', label);
  const countEl = document.createElement('span');
  countEl.className = 'map-pin-cluster__count';
  countEl.textContent = String(count);
  el.appendChild(countEl);
  return el;
}

export function syncPoiMarkers(
  map: MapboxMap,
  markers: Map<string, mapboxgl.Marker>,
  pinsById: Map<string, CmsPin>,
  t: PoiTitleTranslate,
  clusterLabel: (count: number) => string,
  onSelect: (pin: CmsPin) => void,
  hideClusters = false,
): void {
  if (!map.getSource(POI_SOURCE_ID)) return;
  const features = map.querySourceFeatures(POI_SOURCE_ID);
  const nextIds = new Set<string>();

  for (const raw of features) {
    const feature = raw as {
      geometry?: { type?: string; coordinates?: [number, number] };
      properties?: Record<string, unknown> | null;
    };
    if (feature.geometry?.type !== 'Point' || !feature.geometry.coordinates) continue;
    const coords = feature.geometry.coordinates;
    const props = feature.properties ?? {};
    if (props.cluster) {
      if (hideClusters) continue;
      const clusterId = Number(props.cluster_id);
      const count = Number(props.point_count);
      const id = `cluster-${clusterId}`;
      nextIds.add(id);
      const existing = markers.get(id);
      if (existing) {
        existing.setLngLat(coords);
        const countEl = existing.getElement().querySelector('.map-pin-cluster__count');
        if (countEl) countEl.textContent = String(count);
        existing.getElement().setAttribute('aria-label', clusterLabel(count));
      } else {
        const el = createClusterButton(count, clusterLabel(count));
        const marker = new mapboxgl.Marker({ element: el, anchor: 'center' }).setLngLat(coords).addTo(map);
        el.addEventListener('click', (event) => {
          event.stopPropagation();
          const ll = marker.getLngLat();
          expandCluster(map, clusterId, [ll.lng, ll.lat]);
        });
        markers.set(id, marker);
      }
      continue;
    }
    const pin = pinsById.get(String(props.pinId ?? ''));
    if (!pin) continue;
    const id = `pin-${pin.id}`;
    nextIds.add(id);
    // Pin GPS from CMS world XZ — not querySourceFeatures geometry (cluster tiles can
    // collapse every point onto one coordinate, stacking markers).
    const lngLat: [number, number] = [pin.lon, pin.lat];
    const existing = markers.get(id);
    if (existing) {
      existing.setLngLat(lngLat);
    } else {
      const el = createPinButton(pin, t, onSelect);
      markers.set(id, new mapboxgl.Marker({ element: el, anchor: 'bottom' }).setLngLat(lngLat).addTo(map));
    }
  }

  for (const [id, marker] of markers) {
    if (nextIds.has(id)) continue;
    marker.remove();
    markers.delete(id);
  }
}

export function clearPoiMarkers(markers: Map<string, mapboxgl.Marker>): void {
  for (const marker of markers.values()) marker.remove();
  markers.clear();
}
