import { useEffect, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';

import type { CmsPin } from '../../services/cmsRows';
import { readWebTwinEnv } from '../../services/env';
import { SKANDINAVIUM_WGS84 } from '../../services/worldToWgs84';
import type { PlayerPose, WalkingRoute } from '../navigation/routeTypes';
import { clearCesiumVehicles, isVehicleEntityId, syncCesiumVehicles } from './cesiumVehicles';
import { loadCesium, type CesiumNamespace, type CesiumViewer } from './cesiumLoader';
import { CITY_MAP_CAMERA } from './mapCameras';
import { bindVehicleStream, type MapBounds } from '../../services/vtLabsStream';

type CesiumCityViewProps = {
  pins: CmsPin[];
  onSelectPin: (pin: CmsPin) => void;
  showPins?: boolean;
  showRoute?: boolean;
  route?: WalkingRoute | null;
  playerPose: PlayerPose;
  onChooseMapPoint?: (point: { lon: number; lat: number }) => void;
  routePicking?: boolean;
  showLiveVehicles?: boolean;
};

const CITY_HEIGHT_M = 1600;
/** Screen pixels, not metres. Cesium Y grows downward, so negative moves the pin up in view. */
const MARKER_SCREEN_LIFT_PX = 28;

let pinMarker: HTMLCanvasElement | null = null;

function pinMarkerImage(): HTMLCanvasElement {
  if (pinMarker) return pinMarker;
  const canvas = document.createElement('canvas');
  canvas.width = 24;
  canvas.height = 24;
  const ctx = canvas.getContext('2d');
  if (!ctx) return canvas;
  ctx.beginPath();
  ctx.arc(12, 12, 8, 0, Math.PI * 2);
  ctx.fillStyle = '#a0ffcd';
  ctx.fill();
  ctx.lineWidth = 2;
  ctx.strokeStyle = '#1e1e1e';
  ctx.stroke();
  pinMarker = canvas;
  return canvas;
}

function paintScene(
  Cesium: CesiumNamespace,
  viewer: CesiumViewer,
  pins: CmsPin[],
  showPins: boolean,
  route: WalkingRoute | null | undefined,
  showRoute: boolean,
  playerPose: PlayerPose,
) {
  const drop = [];
  for (const entity of viewer.entities.values) {
    if (isVehicleEntityId(entity.id)) continue;
    drop.push(entity);
  }
  for (const entity of drop) viewer.entities.remove(entity);
  const marker = pinMarkerImage();
  if (showPins) {
    for (const pin of pins) {
      viewer.entities.add({
        id: pin.id,
        position: Cesium.Cartesian3.fromDegrees(pin.lon, pin.lat),
        billboard: {
          image: marker,
          heightReference: Cesium.HeightReference.CLAMP_TO_GROUND,
          verticalOrigin: Cesium.VerticalOrigin.CENTER,
          pixelOffset: new Cesium.Cartesian2(0, -MARKER_SCREEN_LIFT_PX),
          disableDepthTestDistance: Number.POSITIVE_INFINITY,
        },
        label: {
          text: pin.title,
          font: '14px sans-serif',
          fillColor: Cesium.Color.WHITE,
          outlineColor: Cesium.Color.BLACK,
          outlineWidth: 2,
          style: Cesium.LabelStyle.FILL_AND_OUTLINE,
          pixelOffset: new Cesium.Cartesian2(0, -(MARKER_SCREEN_LIFT_PX + 18)),
          heightReference: Cesium.HeightReference.CLAMP_TO_GROUND,
          distanceDisplayCondition: new Cesium.DistanceDisplayCondition(0, 4000),
          disableDepthTestDistance: Number.POSITIVE_INFINITY,
        },
      });
    }
  }
  if (showRoute && route && route.coordinates.length > 1) {
    const flat: number[] = [];
    for (const [lon, lat] of route.coordinates) {
      flat.push(lon, lat);
    }
    viewer.entities.add({
      polyline: {
        positions: Cesium.Cartesian3.fromDegreesArray(flat),
        width: 4,
        clampToGround: true,
        material: Cesium.Color.fromCssColorString('#a0ffcd'),
      },
    });
  }
  viewer.entities.add({
    position: Cesium.Cartesian3.fromDegrees(playerPose.lon, playerPose.lat),
    point: {
      pixelSize: 14,
      color: Cesium.Color.fromCssColorString('#1e1e1e'),
      outlineColor: Cesium.Color.fromCssColorString('#a0ffcd'),
      outlineWidth: 3,
      disableDepthTestDistance: Number.POSITIVE_INFINITY,
    },
  });
  viewer.scene.requestRender();
}

export function CesiumCityView({
  pins,
  onSelectPin,
  showPins = true,
  showRoute = true,
  route = null,
  playerPose,
  onChooseMapPoint,
  routePicking = true,
  showLiveVehicles = false,
}: CesiumCityViewProps) {
  const { t } = useTranslation();
  const hostRef = useRef<HTMLDivElement>(null);
  const viewerRef = useRef<CesiumViewer | null>(null);
  const pinsRef = useRef(pins);
  const onSelectPinRef = useRef(onSelectPin);
  const onChooseRef = useRef(onChooseMapPoint);
  const routePickingRef = useRef(routePicking);
  pinsRef.current = pins;
  onSelectPinRef.current = onSelectPin;
  onChooseRef.current = onChooseMapPoint;
  routePickingRef.current = routePicking;
  const [phase, setPhase] = useState<'loading' | 'ready' | 'error'>('loading');
  const ionToken = readWebTwinEnv().cesiumIonToken;

  useEffect(() => {
    const host = hostRef.current;
    if (!host) return undefined;
    let cancelled = false;
    let viewer: CesiumViewer | null = null;
    let handler: InstanceType<CesiumNamespace['ScreenSpaceEventHandler']> | null = null;

    loadCesium()
      .then((Cesium) => {
        if (cancelled) return;
        if (ionToken) Cesium.Ion.defaultAccessToken = ionToken;
        const [lon, lat] = CITY_MAP_CAMERA.center;
        const viewerOptions: Record<string, unknown> = {
          animation: false,
          timeline: false,
          baseLayerPicker: false,
          geocoder: false,
          homeButton: false,
          sceneModePicker: false,
          navigationHelpButton: false,
          fullscreenButton: false,
          infoBox: false,
          selectionIndicator: false,
          requestRenderMode: true,
        };
        if (ionToken) viewerOptions.terrain = Cesium.Terrain.fromWorldTerrain();
        else {
          viewerOptions.baseLayer = new Cesium.ImageryLayer(
            new Cesium.OpenStreetMapImageryProvider({ url: 'https://tile.openstreetmap.org/' }),
          );
        }
        viewer = new Cesium.Viewer(host, viewerOptions);
        const lookLat = lat || SKANDINAVIUM_WGS84.latitude;
        const lookLon = lon || SKANDINAVIUM_WGS84.longitude;
        const pitchRad = Cesium.Math.toRadians(CITY_MAP_CAMERA.pitch);
        viewer.camera.lookAt(
          Cesium.Cartesian3.fromDegrees(lookLon, lookLat),
          new Cesium.HeadingPitchRange(
            Cesium.Math.toRadians(CITY_MAP_CAMERA.bearing),
            Cesium.Math.toRadians(-CITY_MAP_CAMERA.pitch),
            CITY_HEIGHT_M / Math.sin(pitchRad),
          ),
        );
        viewer.camera.lookAtTransform(Cesium.Matrix4.IDENTITY);
        const controller = viewer.scene.screenSpaceCameraController;
        // 3D pan is rotateEventTypes → spin3D. translateEventTypes only pans in 2D.
        controller.rotateEventTypes = Cesium.CameraEventType.LEFT_DRAG;
        controller.tiltEventTypes = [
          Cesium.CameraEventType.RIGHT_DRAG,
          Cesium.CameraEventType.PINCH,
          { eventType: Cesium.CameraEventType.LEFT_DRAG, modifier: Cesium.KeyboardEventModifier.CTRL },
        ];
        controller.zoomEventTypes = [Cesium.CameraEventType.WHEEL, Cesium.CameraEventType.PINCH];
        controller.enableTilt = true;
        viewer.scene.globe.depthTestAgainstTerrain = true;
        if (ionToken) {
          Cesium.createOsmBuildingsAsync()
            .then((tileset) => {
              if (cancelled) {
                tileset.destroy();
                return;
              }
              viewer?.scene.primitives.add(tileset);
              viewer?.scene.requestRender();
            })
            .catch(() => undefined);
        }
        viewer.scene.requestRender();
        handler = new Cesium.ScreenSpaceEventHandler(viewer.scene.canvas);
        handler.setInputAction((movement) => {
          if (!viewer) return;
          const picked = viewer.scene.pick(movement.position);
          const id = picked?.id?.id;
          if (typeof id === 'string') {
            if (isVehicleEntityId(id)) return;
            const pin = pinsRef.current.find((item) => item.id === id);
            if (pin) {
              onSelectPinRef.current(pin);
              return;
            }
          }
          if (!routePickingRef.current || !onChooseRef.current) return;
          const ray = viewer.camera.getPickRay(movement.position);
          const cartesian = ray && viewer.scene.globe.pick(ray, viewer.scene);
          if (!cartesian) return;
          const carto = Cesium.Cartographic.fromCartesian(cartesian);
          onChooseRef.current({
            lon: Cesium.Math.toDegrees(carto.longitude),
            lat: Cesium.Math.toDegrees(carto.latitude),
          });
        }, Cesium.ScreenSpaceEventType.LEFT_CLICK);
        viewerRef.current = viewer;
        setPhase('ready');
      })
      .catch(() => {
        if (!cancelled) setPhase('error');
      });

    return () => {
      cancelled = true;
      handler?.destroy();
      viewer?.destroy();
      viewerRef.current = null;
    };
  }, [ionToken]);

  useEffect(() => {
    const viewer = viewerRef.current;
    const Cesium = window.Cesium;
    if (!viewer || !Cesium || phase !== 'ready') return;
    paintScene(Cesium, viewer, pins, showPins, route, showRoute, playerPose);
  }, [pins, showPins, route, showRoute, playerPose, phase]);

  useEffect(() => {
    const viewer = viewerRef.current;
    const Cesium = window.Cesium;
    if (!viewer || !Cesium || phase !== 'ready' || !showLiveVehicles) {
      if (viewer && phase === 'ready') clearCesiumVehicles(viewer);
      return undefined;
    }
    const bounds = (): MapBounds | null => {
      const rect = viewer.camera.computeViewRectangle();
      if (!rect) return null;
      return {
        north: Cesium.Math.toDegrees(rect.north),
        south: Cesium.Math.toDegrees(rect.south),
        east: Cesium.Math.toDegrees(rect.east),
        west: Cesium.Math.toDegrees(rect.west),
      };
    };
    const stop = bindVehicleStream({
      getBounds: bounds,
      subscribeMoves: (onMove) => {
        viewer.camera.moveEnd.addEventListener(onMove);
        return () => viewer.camera.moveEnd.removeEventListener(onMove);
      },
      onVehicles: (vehicles) => syncCesiumVehicles(Cesium, viewer, vehicles),
    });
    return () => {
      stop();
      clearCesiumVehicles(viewer);
    };
  }, [showLiveVehicles, phase]);

  return (
    <div className="cesium-city">
      <div
        ref={hostRef}
        className="cesium-city__host"
        role="region"
        aria-label={`${t('map.label')}. ${t('map.clickForDirections')}`}
      />
      {phase === 'loading' ? (
        <p className="cesium-city__status" role="status">
          {t('map.cesiumLoading')}
        </p>
      ) : null}
      {phase === 'error' ? (
        <p className="cesium-city__status" role="alert">
          {t('map.cesiumFailed')}
        </p>
      ) : null}
    </div>
  );
}
