export type CityEngine = 'mapbox' | 'cesium';

/** Session-only. Not a shared prefs or share-bundle key. */
const STORAGE_KEY = 'goteverse.webTwin.cityEngine';

export function readCityEngine(): CityEngine {
  try {
    return sessionStorage.getItem(STORAGE_KEY) === 'cesium' ? 'cesium' : 'mapbox';
  } catch {
    return 'mapbox';
  }
}

export function writeCityEngine(engine: CityEngine): void {
  try {
    sessionStorage.setItem(STORAGE_KEY, engine);
  } catch {
    /* private mode */
  }
}
