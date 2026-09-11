import type { Map as MapboxMap, MapboxGeoJSONFeature, PointLike } from 'mapbox-gl';

export const BUILDING_FEATURESET = { featuresetId: 'buildings', importId: 'basemap' };

function layerType(feature: MapboxGeoJSONFeature): string {
  const layer = feature.layer as { type?: string } | undefined;
  return String(layer?.type ?? '');
}

function layerId(feature: MapboxGeoJSONFeature): string {
  const layer = feature.layer as { id?: string } | undefined;
  return String(layer?.id ?? feature.sourceLayer ?? '');
}

function isBuildingsFeatureset(feature: MapboxGeoJSONFeature): boolean {
  const target = (feature as { target?: { featuresetId?: string } }).target;
  return target?.featuresetId === 'buildings';
}

function isBuildingFeature(feature: MapboxGeoJSONFeature): boolean {
  if (isBuildingsFeatureset(feature)) return true;
  if (layerType(feature) === 'fill-extrusion') return true;
  const id = layerId(feature);
  if (/building/i.test(id) && !/poi|label|icon/i.test(id)) return true;
  const sourceLayer = String(feature.sourceLayer ?? '');
  return sourceLayer === 'building' || sourceLayer === 'building_clip';
}

export function queryBuildings(
  map: MapboxMap,
  geometry: PointLike | [PointLike, PointLike],
): MapboxGeoJSONFeature[] {
  try {
    const hits = map.queryRenderedFeatures(geometry, { target: BUILDING_FEATURESET } as never) as MapboxGeoJSONFeature[];
    return hits.filter(isBuildingFeature);
  } catch {
    try {
      return (map.queryRenderedFeatures(geometry) as MapboxGeoJSONFeature[]).filter(isBuildingFeature);
    } catch {
      return [];
    }
  }
}

/** Block only when the click pixel is a building facade — not OSM footprints on plazas or grass. */
export function screenHitIsBuilding(map: MapboxMap, pixel: PointLike): boolean {
  return queryBuildings(map, pixel).length > 0;
}
