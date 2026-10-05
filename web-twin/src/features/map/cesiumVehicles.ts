import type { VtVehicleView } from '../../services/vtLabsStream';
import type { CesiumNamespace, CesiumViewer } from './cesiumLoader';

const PREFIX = 'vt:';

export function isVehicleEntityId(id: unknown): boolean {
  return typeof id === 'string' && id.startsWith(PREFIX);
}

export function syncCesiumVehicles(
  Cesium: CesiumNamespace,
  viewer: CesiumViewer,
  vehicles: VtVehicleView[],
): void {
  const live = new Set<string>();
  for (const vehicle of vehicles) {
    const id = `${PREFIX}${vehicle.id}`;
    live.add(id);
    const position = Cesium.Cartesian3.fromDegrees(vehicle.lon, vehicle.lat);
    const color = Cesium.Color.fromCssColorString(vehicle.color);
    const existing = viewer.entities.getById(id);
    if (existing) {
      existing.position = position;
      if (existing.point) existing.point.color = color;
      if (existing.label) existing.label.text = vehicle.designation || '●';
      continue;
    }
    viewer.entities.add({
      id,
      position,
      point: {
        pixelSize: 14,
        color,
        outlineColor: Cesium.Color.WHITE,
        outlineWidth: 2,
        heightReference: Cesium.HeightReference.CLAMP_TO_GROUND,
        disableDepthTestDistance: Number.POSITIVE_INFINITY,
      },
      label: {
        text: vehicle.designation || '●',
        font: '700 12px sans-serif',
        fillColor: Cesium.Color.fromCssColorString(vehicle.textColor),
        outlineColor: Cesium.Color.BLACK,
        outlineWidth: 3,
        style: Cesium.LabelStyle.FILL_AND_OUTLINE,
        pixelOffset: new Cesium.Cartesian2(0, -16),
        heightReference: Cesium.HeightReference.CLAMP_TO_GROUND,
        distanceDisplayCondition: new Cesium.DistanceDisplayCondition(0, 6000),
        disableDepthTestDistance: Number.POSITIVE_INFINITY,
      },
    });
  }
  const drop = [];
  for (const entity of viewer.entities.values) {
    const id = entity.id;
    if (typeof id === 'string' && id.startsWith(PREFIX) && !live.has(id)) drop.push(entity);
  }
  for (const entity of drop) viewer.entities.remove(entity);
  viewer.scene.requestRender();
}

export function clearCesiumVehicles(viewer: CesiumViewer): void {
  const drop = [];
  for (const entity of viewer.entities.values) {
    if (isVehicleEntityId(entity.id)) drop.push(entity);
  }
  for (const entity of drop) viewer.entities.remove(entity);
  viewer.scene.requestRender();
}
