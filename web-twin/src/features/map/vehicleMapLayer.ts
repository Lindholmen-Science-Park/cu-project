import type { Map as MapboxMap } from 'mapbox-gl';

import type { VtVehicleView } from '../../services/vtLabsStream';

const SOURCE_ID = 'vt-labs-vehicles';
export const VEHICLE_LAYER_ID = 'vt-labs-vehicles-badge';
const HEADING_LAYER_ID = 'vt-labs-vehicles-heading';
const HEADING_IMAGE = 'vt-labs-heading';

const badgeIds = new Set<string>();

function badgeImageId(vehicle: VtVehicleView): string {
  const mark = vehicle.designation || 'dot';
  return `vt-badge-${vehicle.color.slice(1)}-${vehicle.textColor.slice(1)}-${mark}`;
}

function drawBadge(vehicle: VtVehicleView): ImageData {
  const canvas = document.createElement('canvas');
  canvas.width = 64;
  canvas.height = 64;
  const ctx = canvas.getContext('2d');
  if (!ctx) return new ImageData(64, 64);
  ctx.beginPath();
  ctx.arc(32, 32, 26, 0, Math.PI * 2);
  ctx.fillStyle = vehicle.color;
  ctx.fill();
  ctx.lineWidth = 4;
  ctx.strokeStyle = '#ffffff';
  ctx.stroke();
  const label = vehicle.designation || '●';
  ctx.fillStyle = vehicle.textColor;
  ctx.font = `700 ${label.length >= 4 ? 16 : 22}px sans-serif`;
  ctx.textAlign = 'center';
  ctx.textBaseline = 'middle';
  ctx.fillText(label, 32, 33);
  return ctx.getImageData(0, 0, 64, 64);
}

function ensureHeading(map: MapboxMap): void {
  if (map.hasImage(HEADING_IMAGE)) return;
  const canvas = document.createElement('canvas');
  canvas.width = 32;
  canvas.height = 32;
  const ctx = canvas.getContext('2d');
  if (!ctx) return;
  ctx.fillStyle = '#1e1e1e';
  ctx.beginPath();
  ctx.moveTo(16, 4);
  ctx.lineTo(26, 24);
  ctx.lineTo(6, 24);
  ctx.closePath();
  ctx.fill();
  map.addImage(HEADING_IMAGE, ctx.getImageData(0, 0, 32, 32), { pixelRatio: 2 });
}

function ensureBadge(map: MapboxMap, vehicle: VtVehicleView): string {
  const id = badgeImageId(vehicle);
  if (!map.hasImage(id)) {
    map.addImage(id, drawBadge(vehicle), { pixelRatio: 2 });
    badgeIds.add(id);
  }
  return id;
}

export function setVehicleFeatures(map: MapboxMap, vehicles: VtVehicleView[]): boolean {
  let existing: { setData: (data: { type: 'FeatureCollection'; features: unknown[] }) => void } | undefined;
  try {
    const source = map.getSource(SOURCE_ID);
    if (source && 'setData' in source) {
      existing = source as { setData: (data: { type: 'FeatureCollection'; features: unknown[] }) => void };
    }
  } catch {
    return false;
  }
  if (!existing) {
    try {
      if (!map.isStyleLoaded()) return false;
    } catch {
      return false;
    }
  }
  ensureHeading(map);
  const features = vehicles.map((vehicle) => ({
    type: 'Feature' as const,
    geometry: { type: 'Point' as const, coordinates: [vehicle.lon, vehicle.lat] },
    properties: {
      icon: ensureBadge(map, vehicle),
      course: vehicle.course ?? 0,
      hasCourse: vehicle.course == null ? 0 : 1,
    },
  }));
  const data = { type: 'FeatureCollection' as const, features };
  if (existing) {
    existing.setData(data);
    return true;
  }
  map.addSource(SOURCE_ID, { type: 'geojson', data });
  map.addLayer({
    id: HEADING_LAYER_ID,
    type: 'symbol',
    source: SOURCE_ID,
    layout: {
      'icon-image': HEADING_IMAGE,
      'icon-rotate': ['get', 'course'],
      'icon-rotation-alignment': 'map',
      'icon-allow-overlap': true,
      'icon-ignore-placement': true,
      'icon-offset': [0, -1.35],
      'icon-size': 0.85,
    },
    paint: {
      'icon-opacity': ['case', ['==', ['get', 'hasCourse'], 1], 0.9, 0],
    },
  });
  map.addLayer({
    id: VEHICLE_LAYER_ID,
    type: 'symbol',
    source: SOURCE_ID,
    layout: {
      'icon-image': ['get', 'icon'],
      'icon-allow-overlap': true,
      'icon-ignore-placement': true,
      'icon-size': 0.72,
    },
  });
  return true;
}

export function clearVehicleFeatures(map: MapboxMap): void {
  let styleReady = false;
  try {
    styleReady = map.isStyleLoaded();
  } catch {
    styleReady = false;
  }
  if (!styleReady) {
    badgeIds.clear();
    return;
  }
  if (map.getLayer(VEHICLE_LAYER_ID)) map.removeLayer(VEHICLE_LAYER_ID);
  if (map.getLayer(HEADING_LAYER_ID)) map.removeLayer(HEADING_LAYER_ID);
  if (map.getSource(SOURCE_ID)) map.removeSource(SOURCE_ID);
  for (const id of badgeIds) {
    if (map.hasImage(id)) map.removeImage(id);
  }
  badgeIds.clear();
  if (map.hasImage(HEADING_IMAGE)) map.removeImage(HEADING_IMAGE);
}
