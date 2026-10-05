import { useEffect, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import mapboxgl from 'mapbox-gl';
import 'mapbox-gl/dist/mapbox-gl.css';

import { usePrefs } from '../settings/PrefsContext';
import { useWebTwinState } from '../../app/WebTwinState';
import type { CmsPin } from '../../services/cmsRows';
import { poseForCamera, WALK_VIEW, type MapCameraId } from './mapCameras';
import { addFillExtrusionBuildings, MAPBOX_STANDARD_STYLE, mapboxBasemapConfig } from './mapStyle';
import { attachScandinaviumBuilding } from './scandinaviumBuilding';
import { attachWalkControls } from './walkControls';
import { attachWalkPlayerMarker, readMapPlayerPose, type WalkPlayerMarkerHandle } from './walkPlayerMarker';
import {
  clearPoiMarkers,
  ensurePoiSource,
  pinsWithinWalkRange,
  POI_SOURCE_ID,
  syncPoiMarkers,
} from './poiMapSource';
import { clearRouteLine, fitMapToRoute, setRouteLine } from '../navigation/routeMapSource';
import { bindVehicleStream, type MapBounds } from '../../services/vtLabsStream';
import { clearVehicleFeatures, setVehicleFeatures, VEHICLE_LAYER_ID } from './vehicleMapLayer';
import { attachRouteEnd } from '../navigation/routeTrail';
import type { PlayerPose, WalkingRoute } from '../navigation/routeTypes';

type MapViewProps = {
  pins: CmsPin[];
  onSelectPin: (pin: CmsPin) => void;
  camera?: MapCameraId;
  interactive?: boolean;
  showPins?: boolean;
  showRoute?: boolean;
  onCameraSettled?: (camera: MapCameraId) => void;
  route?: WalkingRoute | null;
  playerPose: PlayerPose;
  onPlayerPoseChange?: (pose: PlayerPose) => void;
  onOpenVenue?: () => void;
  onChooseMapPoint?: (point: { lon: number; lat: number }) => void;
  routePicking?: boolean;
  showLiveVehicles?: boolean;
};

function clickIsOnMapChrome(target: EventTarget | null): boolean {
  if (!(target instanceof Element)) return false;
  return Boolean(target.closest('.mapboxgl-ctrl, .map-pin, .map-pin-cluster'));
}

function whenMapReady(map: mapboxgl.Map, fn: () => void): () => void {
  let done = false;
  const run = () => {
    if (done) return;
    done = true;
    map.off('load', run);
    map.off('idle', run);
    fn();
  };
  let hasCanvas = false;
  try {
    hasCanvas = Boolean(map.getCanvas());
  } catch {
    hasCanvas = false;
  }
  if (map.loaded() || map.isStyleLoaded() || hasCanvas) {
    run();
  } else {
    map.once('load', run);
    map.once('idle', run);
  }
  return () => {
    done = true;
    map.off('load', run);
    map.off('idle', run);
  };
}

export function MapView({
  pins,
  onSelectPin,
  camera = 'city',
  interactive = true,
  showPins = true,
  showRoute = true,
  onCameraSettled,
  route = null,
  playerPose,
  onPlayerPoseChange,
  onOpenVenue,
  onChooseMapPoint,
  routePicking = true,
  showLiveVehicles = false,
}: MapViewProps) {
  const { t } = useTranslation();
  const { prefs } = usePrefs();
  const { env } = useWebTwinState();
  const containerRef = useRef<HTMLDivElement>(null);
  const mapRef = useRef<mapboxgl.Map | null>(null);
  const markersRef = useRef<Map<string, mapboxgl.Marker>>(new Map());
  const onSelectRef = useRef(onSelectPin);
  onSelectRef.current = onSelectPin;
  const onSettledRef = useRef(onCameraSettled);
  onSettledRef.current = onCameraSettled;
  const onPoseRef = useRef(onPlayerPoseChange);
  onPoseRef.current = onPlayerPoseChange;
  const onOpenVenueRef = useRef(onOpenVenue);
  onOpenVenueRef.current = onOpenVenue;
  const onChooseMapPointRef = useRef(onChooseMapPoint);
  onChooseMapPointRef.current = onChooseMapPoint;
  const routePickingRef = useRef(routePicking);
  routePickingRef.current = routePicking;
  const pinsRef = useRef(pins);
  pinsRef.current = pins;
  const scandinaviumRef = useRef<ReturnType<typeof attachScandinaviumBuilding> | null>(null);
  const walkActiveRef = useRef(false);
  const playerPoseRef = useRef(playerPose);
  const cameraRef = useRef(camera);
  cameraRef.current = camera;
  const markerHandleRef = useRef<WalkPlayerMarkerHandle | null>(null);
  const interactiveRef = useRef(interactive);
  interactiveRef.current = interactive;
  const skipFlyRef = useRef(true);
  const fittedRouteIdRef = useRef<string | null>(null);
  const routeRef = useRef(route);
  routeRef.current = route;
  const destDetachRef = useRef<(() => void) | null>(null);
  const [mapEpoch, setMapEpoch] = useState(0);

  if (!walkActiveRef.current) {
    playerPoseRef.current = playerPose;
  }

  useEffect(() => {
    if (!env.mapboxToken || !containerRef.current) return undefined;

    mapboxgl.accessToken = env.mapboxToken;
    const pose = poseForCamera(cameraRef.current);
    const startPose = cameraRef.current === 'walk' ? playerPoseRef.current : null;
    const map = new mapboxgl.Map({
      container: containerRef.current,
      style: MAPBOX_STANDARD_STYLE,
      config: mapboxBasemapConfig(prefs.theme),
      center: startPose ? [startPose.lon, startPose.lat] : pose.center,
      zoom: pose.zoom,
      pitch: pose.pitch,
      bearing: startPose ? startPose.bearing : pose.bearing,
      maxPitch: 85,
      attributionControl: true,
    });
    map.on('style.load', () => {
      map.setConfigProperty('basemap', 'show3dObjects', true);
      map.setConfigProperty('basemap', 'lightPreset', prefs.theme === 'dark' ? 'night' : 'day');
      addFillExtrusionBuildings(map);
    });
    map.addControl(new mapboxgl.NavigationControl({ showCompass: true }), 'bottom-right');
    mapRef.current = map;
    skipFlyRef.current = true;
    setMapEpoch((n) => n + 1);
    const resizeObserver = new ResizeObserver(() => map.resize());
    resizeObserver.observe(containerRef.current);

    return () => {
      resizeObserver.disconnect();
      markerHandleRef.current?.detach();
      markerHandleRef.current = null;
      clearPoiMarkers(markersRef.current);
      map.remove();
      mapRef.current = null;
    };
  }, [env.mapboxToken, prefs.theme]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map) return undefined;

    const applyHandlers = () => {
      const walk = camera === 'walk' && interactive;
      map.boxZoom.disable();
      map.scrollZoom.disable();
      map.dragPan.disable();
      map.dragRotate.disable();
      map.keyboard.disable();
      map.doubleClickZoom.disable();
      map.touchZoomRotate.disable();
      map.touchPitch.disable();
      if (interactive && !walk) {
        map.boxZoom.enable();
        map.scrollZoom.enable();
        map.dragPan.enable();
        map.dragRotate.enable();
        map.keyboard.enable();
        map.doubleClickZoom.enable();
        map.touchZoomRotate.enable();
        map.touchPitch.enable();
      }
    };

    const cancelReady = whenMapReady(map, applyHandlers);
    return () => {
      cancelReady();
    };
  }, [interactive, camera, env.mapboxToken, prefs.theme, mapEpoch]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map) return undefined;

    const pose = poseForCamera(camera);
    let cancelled = false;
    const walk = camera === 'walk';

    const applyWalkLimits = () => {
      map.setMinPitch(WALK_VIEW.minPitch);
      map.setMaxPitch(WALK_VIEW.maxPitch);
      map.setMinZoom(WALK_VIEW.minZoom);
      map.setMaxZoom(WALK_VIEW.maxZoom);
    };

    const clearWalkLimits = () => {
      map.setMinPitch(0);
      map.setMaxPitch(85);
      map.setMinZoom(0);
      map.setMaxZoom(22);
    };

    const pinMarkerToPose = (nextPose: PlayerPose) => {
      markerHandleRef.current?.setFollowMap(false);
      markerHandleRef.current?.setPose(nextPose);
    };

    const finish = () => {
      if (cancelled) return;
      if (walk) {
        applyWalkLimits();
        walkActiveRef.current = true;
        markerHandleRef.current?.setFollowMap(true);
      } else {
        pinMarkerToPose(playerPoseRef.current);
      }
      onSettledRef.current?.(camera);
    };

    const fly = () => {
      if (cancelled) return;
      if (!walk) {
        if (walkActiveRef.current) {
          const captured = readMapPlayerPose(map);
          playerPoseRef.current = captured;
          onPoseRef.current?.(captured);
          pinMarkerToPose(captured);
          walkActiveRef.current = false;
        } else {
          pinMarkerToPose(playerPoseRef.current);
        }
        clearWalkLimits();
      } else {
        markerHandleRef.current?.setFollowMap(false);
        markerHandleRef.current?.setPose(playerPoseRef.current);
      }
      const activeRoute = camera === 'city' ? routeRef.current : null;
      if (activeRoute) {
        const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
        if (skipFlyRef.current) skipFlyRef.current = false;
        else map.stop();
        fitMapToRoute(map, activeRoute, reduced);
        fittedRouteIdRef.current = `${activeRoute.pinId}:${activeRoute.coordinates.length}:${activeRoute.distanceMeters.toFixed(1)}`;
        finish();
        return;
      }
      const stored = playerPoseRef.current;
      const next = walk
        ? {
            center: [stored.lon, stored.lat] as [number, number],
            zoom: WALK_VIEW.zoom,
            pitch: WALK_VIEW.pitch,
            bearing: stored.bearing,
            duration: WALK_VIEW.duration,
          }
        : pose;
      if (skipFlyRef.current) {
        skipFlyRef.current = false;
        if (walk) {
          map.jumpTo({
            center: next.center,
            zoom: next.zoom,
            pitch: next.pitch,
            bearing: next.bearing,
          });
        }
        finish();
        return;
      }
      const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
      map.stop();
      if (reduced) {
        map.jumpTo({
          center: next.center,
          zoom: next.zoom,
          pitch: next.pitch,
          bearing: next.bearing,
        });
        finish();
        return;
      }
      map.flyTo({
        center: next.center,
        zoom: next.zoom,
        pitch: next.pitch,
        bearing: next.bearing,
        duration: next.duration,
        curve: 1.2,
        essential: true,
      });
      const onEnd = () => {
        map.off('moveend', onEnd);
        finish();
      };
      map.once('moveend', onEnd);
    };

    const cancelReady = whenMapReady(map, fly);

    return () => {
      cancelled = true;
      cancelReady();
      map.stop();
    };
  }, [camera, env.mapboxToken, prefs.theme, mapEpoch, route]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map) return undefined;
    const attach = () => {
      markerHandleRef.current?.detach();
      markerHandleRef.current = attachWalkPlayerMarker(map, t('map.playerLocation'), playerPoseRef.current);
      if (cameraRef.current === 'walk' && walkActiveRef.current) {
        markerHandleRef.current.setFollowMap(true);
      }
    };
    const cancelReady = whenMapReady(map, attach);
    return () => {
      cancelReady();
      markerHandleRef.current?.detach();
      markerHandleRef.current = null;
    };
  }, [env.mapboxToken, prefs.theme, mapEpoch, t]);

  useEffect(() => {
    if (walkActiveRef.current) return;
    markerHandleRef.current?.setFollowMap(false);
    markerHandleRef.current?.setPose(playerPose);
  }, [playerPose]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map || !interactive) return undefined;
    const attach = () => {
      scandinaviumRef.current?.detach();
      scandinaviumRef.current = attachScandinaviumBuilding(map, {
        getPins: () => pinsRef.current,
      });
    };
    const cancelReady = whenMapReady(map, attach);
    return () => {
      cancelReady();
      scandinaviumRef.current?.detach();
      scandinaviumRef.current = null;
    };
  }, [interactive, env.mapboxToken, prefs.theme, mapEpoch]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map || !interactive) return undefined;

    const onClick = (event: mapboxgl.MapMouseEvent) => {
      if (!interactiveRef.current) return;
      if (cameraRef.current === 'walk') return;
      if (clickIsOnMapChrome(event.originalEvent?.target ?? null)) return;
      if (scandinaviumRef.current?.isVenueClick(event.point, event.lngLat)) {
        onOpenVenueRef.current?.();
        return;
      }
      if (map.getLayer(VEHICLE_LAYER_ID)) {
        const vehicles = map.queryRenderedFeatures(event.point, { layers: [VEHICLE_LAYER_ID] });
        if (vehicles.length > 0) return;
      }
      if (!routePickingRef.current) return;
      onChooseMapPointRef.current?.({ lon: event.lngLat.lng, lat: event.lngLat.lat });
    };

    const attach = () => {
      map.on('click', onClick);
    };
    const cancelReady = whenMapReady(map, attach);
    return () => {
      cancelReady();
      map.off('click', onClick);
    };
  }, [interactive, env.mapboxToken, prefs.theme, mapEpoch]);

  useEffect(() => {
    scandinaviumRef.current?.refresh();
  }, [pins]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map || camera !== 'walk' || !interactive) return undefined;
    let detach: (() => void) | undefined;
    const attach = () => {
      detach = attachWalkControls(map);
    };
    const cancelReady = whenMapReady(map, attach);
    return () => {
      cancelReady();
      detach?.();
    };
  }, [camera, interactive, env.mapboxToken, prefs.theme, mapEpoch]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map || !showLiveVehicles) {
      if (map) clearVehicleFeatures(map);
      return undefined;
    }
    let latest: Parameters<typeof setVehicleFeatures>[1] = [];
    let needsPaint = false;
    const paint = () => {
      needsPaint = !setVehicleFeatures(map, latest);
    };
    const bounds = (): MapBounds | null => {
      const box = map.getBounds();
      if (!box) return null;
      return {
        north: box.getNorth(),
        south: box.getSouth(),
        east: box.getEast(),
        west: box.getWest(),
      };
    };
    let stop = () => {};
    const start = () => {
      stop();
      stop = bindVehicleStream({
        getBounds: bounds,
        subscribeMoves: (onMove) => {
          map.on('moveend', onMove);
          return () => map.off('moveend', onMove);
        },
        onVehicles: (vehicles) => {
          latest = vehicles;
          paint();
        },
      });
    };
    const flushWhenIdle = () => {
      if (needsPaint) paint();
    };
    const cancelReady = whenMapReady(map, start);
    map.on('style.load', paint);
    map.on('idle', flushWhenIdle);
    return () => {
      cancelReady();
      map.off('style.load', paint);
      map.off('idle', flushWhenIdle);
      stop();
      clearVehicleFeatures(map);
    };
  }, [showLiveVehicles, env.mapboxToken, prefs.theme, mapEpoch]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map) return undefined;

    const report = () => {
      if (!interactiveRef.current) return;
      if (!walkActiveRef.current) return;
      const next = readMapPlayerPose(map);
      playerPoseRef.current = next;
      onPoseRef.current?.(next);
    };

    map.on('moveend', report);
    return () => {
      map.off('moveend', report);
    };
  }, [camera, interactive, env.mapboxToken, prefs.theme, mapEpoch]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map || !route || camera !== 'city' || !interactive) {
      if (!route || camera !== 'city') fittedRouteIdRef.current = null;
      return undefined;
    }
    const routeId = `${route.pinId}:${route.coordinates.length}:${route.distanceMeters.toFixed(1)}`;
    if (fittedRouteIdRef.current === routeId) return undefined;
    const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    const fit = () => {
      if (!map.isStyleLoaded()) return;
      fitMapToRoute(map, route, reduced);
      fittedRouteIdRef.current = routeId;
    };
    const cancelReady = whenMapReady(map, fit);
    return () => {
      cancelReady();
    };
  }, [route, camera, interactive, env.mapboxToken, prefs.theme, mapEpoch]);

  useEffect(() => {
    const map = mapRef.current;
    const dropDest = () => {
      destDetachRef.current?.();
      destDetachRef.current = null;
    };
    if (!map || !showRoute || !route || route.coordinates.length < 2) {
      if (map) clearRouteLine(map);
      dropDest();
      return undefined;
    }
    dropDest();
    const paint = () => {
      setRouteLine(map, route.coordinates);
      if (!destDetachRef.current) destDetachRef.current = attachRouteEnd(map, route.coordinates);
    };
    const cancelReady = whenMapReady(map, paint);
    map.on('style.load', paint);
    map.on('idle', paint);
    return () => {
      cancelReady();
      map.off('style.load', paint);
      map.off('idle', paint);
      clearRouteLine(map);
      dropDest();
    };
  }, [route, showRoute, env.mapboxToken, prefs.theme, mapEpoch]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map) return undefined;

    let walkPaintTimer = 0;

    const paint = () => {
      if (!showPins) {
        clearPoiMarkers(markersRef.current);
        if (map.isStyleLoaded()) ensurePoiSource(map, []);
        return;
      }
      if (!map.isStyleLoaded()) return;
      const walk = cameraRef.current === 'walk';
      const visible = walk ? pinsWithinWalkRange(pins, map.getCenter()) : pins;
      ensurePoiSource(map, pins);
      syncPoiMarkers(
        map,
        markersRef.current,
        new Map(visible.map((pin) => [pin.id, pin])),
        t,
        (count) => t('map.cluster', { count }),
        (pin) => onSelectRef.current(pin),
        walk,
      );
    };

    const onSourceData = (event: mapboxgl.MapSourceDataEvent) => {
      if (event.sourceId !== POI_SOURCE_ID) return;
      paint();
    };

    const onWalkMove = () => {
      if (cameraRef.current !== 'walk') return;
      if (walkPaintTimer) return;
      walkPaintTimer = window.setTimeout(() => {
        walkPaintTimer = 0;
        paint();
      }, 100);
    };

    paint();
    map.on('style.load', paint);
    map.on('sourcedata', onSourceData);
    map.on('idle', paint);
    map.on('move', onWalkMove);

    return () => {
      if (walkPaintTimer) window.clearTimeout(walkPaintTimer);
      map.off('style.load', paint);
      map.off('sourcedata', onSourceData);
      map.off('idle', paint);
      map.off('move', onWalkMove);
      clearPoiMarkers(markersRef.current);
    };
  }, [pins, env.mapboxToken, prefs.theme, t, showPins, mapEpoch]);

  if (!env.mapboxToken) {
    return (
      <div className="map-fallback" role="status">
        <p>{t('map.missingToken')}</p>
      </div>
    );
  }

  return (
    <div
      className={`map-shell${interactive ? '' : ' map-shell--locked'}${showPins ? '' : ' map-shell--pins-hidden'}${
        camera === 'walk' ? ' map-shell--walk' : ''
      }`}
    >
      <div
        ref={containerRef}
        className="map-canvas"
        role="region"
        aria-label={
          camera === 'walk'
            ? t('map.walkLabel')
            : `${t('map.label')}. ${t('map.clickScandinaviumForVenue')}. ${t('map.clickForDirections')}`
        }
      />
    </div>
  );
}
