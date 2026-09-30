/// <reference types="vite/client" />

interface ImportMetaEnv {
  readonly VITE_MAPBOX_TOKEN?: string;
  readonly VITE_CMS_API_BASE_URL?: string;
  readonly VITE_SHARE_API_ENDPOINT?: string;
  readonly VITE_SHARE_PUBLIC_BASE_URL?: string;
  readonly VITE_AI_AGENT_API_URL?: string;
  readonly VITE_CESIUM_ION_TOKEN?: string;
  readonly CESIUM_ION_TOKEN?: string;
  readonly VITE_WAQI_TOKEN?: string;
  readonly VITE_GBFS_BIKE_URL?: string;
  readonly VITE_GATE_WAYFINDING_API_KEY?: string;
  readonly VITE_GATE_WAYFINDING_API_URL?: string;
  readonly VITE_FOYER_SPLAT_URL?: string;
  readonly CMS_API_BASE_URL?: string;
}

interface ImportMeta {
  readonly env: ImportMetaEnv;
}

declare module '@mkkellogg/gaussian-splats-3d';

declare module '*.svg' {
  const src: string;
  export default src;
}

