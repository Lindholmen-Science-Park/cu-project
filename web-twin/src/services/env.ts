import { DEFAULT_GATE_ROUTE_URL } from './gateWayfinding';

export type WebTwinEnv = {
  mapboxToken: string;
  cmsApiBaseUrl: string;
  shareApiEndpoint: string;
  sharePublicBaseUrl: string;
  aiAgentApiUrl: string;
  cesiumIonToken: string;
  waqiToken: string;
  gbfsBikeUrl: string;
  gateWayfindingApiUrl: string;
  gateWayfindingApiKey: string;
  foyerSplatUrl: string;
};

function read(name: keyof ImportMetaEnv | 'CMS_API_BASE_URL'): string {
  return String((import.meta.env as Record<string, string | undefined>)[name] ?? '').trim();
}

export function readWebTwinEnv(): WebTwinEnv {
  const cms = read('VITE_CMS_API_BASE_URL') || read('CMS_API_BASE_URL');
  const gateUrl = read('VITE_GATE_WAYFINDING_API_URL') || DEFAULT_GATE_ROUTE_URL;
  return {
    mapboxToken: read('VITE_MAPBOX_TOKEN'),
    cmsApiBaseUrl: import.meta.env.DEV && cms ? '/cms-api' : cms,
    shareApiEndpoint: read('VITE_SHARE_API_ENDPOINT'),
    sharePublicBaseUrl: read('VITE_SHARE_PUBLIC_BASE_URL'),
    aiAgentApiUrl: read('VITE_AI_AGENT_API_URL'),
    cesiumIonToken: read('VITE_CESIUM_ION_TOKEN'),
    waqiToken: read('VITE_WAQI_TOKEN'),
    gbfsBikeUrl: read('VITE_GBFS_BIKE_URL'),
    gateWayfindingApiUrl: import.meta.env.DEV ? '/gate-wayfinding' : gateUrl,
    gateWayfindingApiKey: read('VITE_GATE_WAYFINDING_API_KEY'),
    foyerSplatUrl: read('VITE_FOYER_SPLAT_URL'),
  };
}

