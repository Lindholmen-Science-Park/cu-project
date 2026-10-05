const CESIUM_VERSION = '1.140';
const CESIUM_BASE = `https://cesium.com/downloads/cesiumjs/releases/${CESIUM_VERSION}/Build/Cesium/`;

type CesiumCartesian = object;

export type CesiumViewer = {
  camera: {
    lookAt: (target: CesiumCartesian, offset: CesiumCartesian) => void;
    lookAtTransform: (transform: CesiumCartesian) => void;
    getPickRay: (windowPosition: { x: number; y: number }) => CesiumCartesian | undefined;
    computeViewRectangle: () => { north: number; south: number; east: number; west: number } | undefined;
    moveEnd: { addEventListener: (fn: () => void) => void; removeEventListener: (fn: () => void) => void };
  };
  entities: {
    removeAll: () => void;
    add: (entity: Record<string, unknown>) => { id?: string };
    remove: (entity: { id?: string }) => void;
    getById: (id: string) => {
      id?: string;
      position?: CesiumCartesian;
      point?: { color?: CesiumCartesian };
      label?: { text?: string };
    } | undefined;
    values: Iterable<{ id?: string }>;
  };
  scene: {
    canvas: HTMLCanvasElement;
    pick: (windowPosition: { x: number; y: number }) => { id?: { id?: string } } | undefined;
    globe: {
      pick: (ray: CesiumCartesian, scene: CesiumViewer['scene']) => CesiumCartesian | undefined;
      depthTestAgainstTerrain: boolean;
    };
    primitives: { add: (primitive: CesiumCartesian) => void };
    requestRender: () => void;
    screenSpaceCameraController: {
      enableTilt: boolean;
      enableLook: boolean;
      tiltEventTypes: unknown;
      rotateEventTypes: unknown;
      translateEventTypes: unknown;
      zoomEventTypes: unknown;
    };
  };
  destroy: () => void;
};

export type CesiumNamespace = {
  Ion: { defaultAccessToken: string };
  Cartesian2: new (x: number, y: number) => CesiumCartesian;
  Cartesian3: {
    fromDegrees: (lon: number, lat: number, height?: number) => CesiumCartesian;
    fromDegreesArray: (coords: number[]) => CesiumCartesian[];
  };
  Cartographic: {
    fromCartesian: (cartesian: CesiumCartesian) => { longitude: number; latitude: number };
  };
  Color: {
    BLACK: CesiumCartesian;
    WHITE: CesiumCartesian;
    fromCssColorString: (css: string) => CesiumCartesian;
  };
  DistanceDisplayCondition: new (near: number, far: number) => CesiumCartesian;
  HeadingPitchRange: new (heading: number, pitch: number, range: number) => CesiumCartesian;
  Matrix4: { IDENTITY: CesiumCartesian };
  ImageryLayer: new (provider: CesiumCartesian) => CesiumCartesian;
  HeightReference: { CLAMP_TO_GROUND: number };
  VerticalOrigin: { CENTER: number };
  LabelStyle: { FILL_AND_OUTLINE: number };
  Math: { toRadians: (degrees: number) => number; toDegrees: (radians: number) => number };
  OpenStreetMapImageryProvider: new (options: { url: string }) => CesiumCartesian;
  ScreenSpaceEventHandler: new (canvas: HTMLCanvasElement) => {
    setInputAction: (action: (event: { position: { x: number; y: number } }) => void, type: number) => void;
    destroy: () => void;
  };
  ScreenSpaceEventType: { LEFT_CLICK: number };
  CameraEventType: { LEFT_DRAG: number; RIGHT_DRAG: number; WHEEL: number; PINCH: number };
  KeyboardEventModifier: { CTRL: number };
  createOsmBuildingsAsync: () => Promise<{ destroy: () => void }>;
  Terrain: { fromWorldTerrain: () => CesiumCartesian };
  Viewer: new (container: HTMLElement, options: Record<string, unknown>) => CesiumViewer;
};

declare global {
  interface Window {
    CESIUM_BASE_URL?: string;
    Cesium?: CesiumNamespace;
  }
}

let loading: Promise<CesiumNamespace> | null = null;

export function loadCesium(): Promise<CesiumNamespace> {
  if (window.Cesium) return Promise.resolve(window.Cesium);
  if (loading) return loading;
  window.CESIUM_BASE_URL = CESIUM_BASE;
  if (!document.querySelector('link[data-cesium-widgets]')) {
    const link = document.createElement('link');
    link.rel = 'stylesheet';
    link.href = `${CESIUM_BASE}Widgets/widgets.css`;
    link.dataset.cesiumWidgets = 'true';
    document.head.appendChild(link);
  }
  loading = new Promise((resolve, reject) => {
    const script = document.createElement('script');
    script.src = `${CESIUM_BASE}Cesium.js`;
    script.async = true;
    script.onload = () => {
      if (window.Cesium) resolve(window.Cesium);
      else reject(new Error('Cesium missing after load'));
    };
    script.onerror = () => reject(new Error('Cesium script failed'));
    document.head.appendChild(script);
  });
  loading.catch(() => {
    loading = null;
  });
  return loading;
}
