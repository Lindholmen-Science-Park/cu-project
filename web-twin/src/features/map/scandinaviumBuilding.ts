import type { Map as MapboxMap, MapLayerMouseEvent, MapboxGeoJSONFeature, PointLike } from 'mapbox-gl';

import { cuFrontSpawnPose } from '../../services/cmsEntrance';
import type { CmsPin } from '../../services/cmsRows';
import { SKANDINAVIUM_WGS84 } from '../../services/worldToWgs84';
import { distanceMeters } from './walkGeo';
import { queryBuildings } from './walkCollision';

/** Brand purple — Scandinavium `select` state vs other Standard buildings. */
export const SCANDINAVIUM_SELECT_COLOR = '#351a84';

const DOOR_EXIT_MAX_M = 40;
const MIN_VENUE_HEIGHT_M = 15;
const ORIGIN_FALLBACK_M = 70;
const PROBE_PAD_PX = 28;

type LngLat = { lon: number; lat: number };

function featureId(feature: MapboxGeoJSONFeature): string | number | undefined {
  const id = (feature as unknown as { id?: string | number }).id;
  return id;
}

function buildingHeight(feature: MapboxGeoJSONFeature): number {
  const height = Number((feature as unknown as { properties?: { height?: unknown } }).properties?.height);
  return Number.isFinite(height) ? height : 0;
}

function isVenueMesh(feature: MapboxGeoJSONFeature): boolean {
  return buildingHeight(feature) >= MIN_VENUE_HEIGHT_M;
}

function mapCanvas(map: MapboxMap): HTMLCanvasElement | null {
  try {
    return map.getCanvas() ?? null;
  } catch {
    return null;
  }
}

function setMapCursor(map: MapboxMap, cursor: string): void {
  const canvas = mapCanvas(map);
  if (!canvas) return;
  canvas.style.cursor = cursor;
}

/** CMS emergency exit at the front door, else the CU entrance spawn. */
export function scandinaviumDoorProbe(pins: CmsPin[]): LngLat {
  const spawn = cuFrontSpawnPose();
  let nearest: CmsPin | null = null;
  let nearestM = Infinity;
  for (const pin of pins) {
    if (pin.kind !== 'emergencyExit') continue;
    const meters = distanceMeters(
      { lng: spawn.lon, lat: spawn.lat },
      { lng: pin.lon, lat: pin.lat },
    );
    if (meters < nearestM) {
      nearest = pin;
      nearestM = meters;
    }
  }
  if (nearest && nearestM <= DOOR_EXIT_MAX_M) {
    return { lon: nearest.lon, lat: nearest.lat };
  }
  return { lon: spawn.lon, lat: spawn.lat };
}

function probePoints(pins: CmsPin[]): LngLat[] {
  const door = scandinaviumDoorProbe(pins);
  const spawn = cuFrontSpawnPose();
  return [
    { lon: SKANDINAVIUM_WGS84.longitude, lat: SKANDINAVIUM_WGS84.latitude },
    door,
    { lon: spawn.lon, lat: spawn.lat },
  ];
}

function projectOnCanvas(map: MapboxMap, point: LngLat): { x: number; y: number } | null {
  const canvas = mapCanvas(map);
  if (!canvas) return null;
  const screen = map.project([point.lon, point.lat]);
  const width = canvas.clientWidth;
  const height = canvas.clientHeight;
  if (!width || !height) return null;
  if (screen.x < -8 || screen.y < -8 || screen.x > width + 8 || screen.y > height + 8) return null;
  return { x: screen.x, y: screen.y };
}

function probeBox(screen: { x: number; y: number }): [PointLike, PointLike] {
  return [
    [screen.x - PROBE_PAD_PX, screen.y - PROBE_PAD_PX],
    [screen.x + PROBE_PAD_PX, screen.y + PROBE_PAD_PX],
  ];
}

function collectVenueFeatures(map: MapboxMap, pins: CmsPin[]): MapboxGeoJSONFeature[] {
  const byId = new Map<string, MapboxGeoJSONFeature>();
  for (const probe of probePoints(pins)) {
    const screen = projectOnCanvas(map, probe);
    if (!screen) continue;
    for (const feature of queryBuildings(map, probeBox(screen))) {
      const id = featureId(feature);
      if (id == null || !isVenueMesh(feature)) continue;
      byId.set(String(id), feature);
    }
  }
  return [...byId.values()];
}

function setSelect(map: MapboxMap, feature: MapboxGeoJSONFeature, on: boolean): void {
  try {
    map.setFeatureState(feature, { select: on, highlight: false });
  } catch {
    /* featureset state is optional */
  }
}

function clickIsScandinavium(
  map: MapboxMap,
  point: PointLike,
  venueIds: Set<string>,
  lngLat: { lng: number; lat: number },
): boolean {
  const hits = queryBuildings(map, point);
  if (hits.some((feature) => {
    const id = featureId(feature);
    return id != null && venueIds.has(String(id));
  })) {
    return true;
  }
  if (venueIds.size > 0) return false;
  if (!hits.some(isVenueMesh)) return false;
  return (
    distanceMeters(lngLat, {
      lng: SKANDINAVIUM_WGS84.longitude,
      lat: SKANDINAVIUM_WGS84.latitude,
    }) <= ORIGIN_FALLBACK_M
  );
}

export type ScandinaviumBuildingHandle = {
  detach: () => void;
  refresh: () => void;
  isVenueClick: (point: PointLike, lngLat: { lng: number; lat: number }) => boolean;
};

export function attachScandinaviumBuilding(
  map: MapboxMap,
  options: {
    getPins: () => CmsPin[];
  },
): ScandinaviumBuildingHandle {
  const venueIds = new Set<string>();
  let painted: MapboxGeoJSONFeature[] = [];
  let colorApplied = false;
  let detached = false;

  const applyColor = () => {
    if (colorApplied || detached) return;
    try {
      map.setConfigProperty('basemap', 'colorBuildingSelect', SCANDINAVIUM_SELECT_COLOR);
      colorApplied = true;
    } catch {
      colorApplied = true;
    }
  };

  const paint = () => {
    if (detached) return;
    applyColor();
    const next = collectVenueFeatures(map, options.getPins());
    if (next.length === 0) return;
    painted = next;
    for (const feature of painted) {
      const id = featureId(feature);
      if (id != null) venueIds.add(String(id));
      setSelect(map, feature, true);
    }
  };

  const onMove = (event: MapLayerMouseEvent) => {
    if (detached) return;
    const over = clickIsScandinavium(map, event.point, venueIds, event.lngLat);
    setMapCursor(map, over ? 'pointer' : '');
  };

  applyColor();
  paint();
  map.once('idle', paint);
  const retry = window.setTimeout(paint, 900);
  map.on('moveend', paint);
  map.on('style.load', paint);
  map.on('mousemove', onMove);

  return {
    refresh: paint,
    isVenueClick: (point, lngLat) => clickIsScandinavium(map, point, venueIds, lngLat),
    detach: () => {
      detached = true;
      window.clearTimeout(retry);
      try {
        map.off('idle', paint);
        map.off('moveend', paint);
        map.off('style.load', paint);
        map.off('mousemove', onMove);
        for (const feature of painted) setSelect(map, feature, false);
        setMapCursor(map, '');
      } catch {
        /* map may already be removed */
      }
    },
  };
}
