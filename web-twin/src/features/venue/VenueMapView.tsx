import { useEffect, useMemo, useState, type CSSProperties } from 'react';
import { useTranslation } from 'react-i18next';

import type { CmsPin } from '../../services/cmsRows';
import { fetchCctvSnapshot, type CameraInsight } from '../../services/cctvEvents';
import { pinDisplayTitle } from '../../services/poiLocalizedTitle';
import { indoorRoutePaint, poseToVenueHeadingDeg, poseToVenuePoint } from '../navigation/venueRoutePath';
import type { PlayerPose, WalkingRoute } from '../navigation/routeTypes';
import { getSeatRecord, type SeatWorldM } from './seats/seatsLookup';
import { VENUE_MAP_CONFIG } from './venueMapConfig';
import { VENUE_CAMERAS, type VenueCamera } from './venueCameras';
import { useVenueMapViewport } from './useVenueMapViewport';
import { worldXzToMapFraction } from './worldToVenueMap';
import venueMapCorridorMaskUrl from './assets/venue_map_corridor_mask.svg';
import venueMapCorridorsUrl from './assets/venue_map_corridors.svg';
import venueMapForegroundUrl from './assets/venue_map_foreground.svg';

type VenueMapViewProps = {
  pins: CmsPin[];
  onSelectPin: (pin: CmsPin) => void;
  route?: WalkingRoute | null;
  playerPose: PlayerPose;
};

const CM_TO_M = 0.01;
const CROWD_DISPLAY_MAX = 12;
const SOUND_DISPLAY_MIN_DB = 45;
const SOUND_DISPLAY_MAX_DB = 85;
type MapLayer = 'poi' | 'cameras';
type CameraMetric = 'crowd' | 'sound';

function clamp01(value: number): number {
  return Math.min(1, Math.max(0, value));
}

function metricLevel(insight: CameraInsight | undefined, metric: CameraMetric): number | null {
  if (!insight) return null;
  if (metric === 'sound') {
    return insight.leq === null
      ? null
      : clamp01((insight.leq - SOUND_DISPLAY_MIN_DB) / (SOUND_DISPLAY_MAX_DB - SOUND_DISPLAY_MIN_DB));
  }
  return clamp01(insight.people / CROWD_DISPLAY_MAX);
}

function levelBand(level: number | null): 'none' | 'low' | 'medium' | 'high' {
  if (level === null) return 'none';
  if (level < 0.34) return 'low';
  if (level < 0.67) return 'medium';
  return 'high';
}

function cameraMapRotation(camera: VenueCamera): number {
  const yaw = (camera.yawDeg * Math.PI) / 180;
  const from = worldXzToMapFraction(camera.worldX, camera.worldZ, VENUE_MAP_CONFIG);
  const to = worldXzToMapFraction(
    camera.worldX - Math.sin(yaw) * 100,
    camera.worldZ - Math.cos(yaw) * 100,
    VENUE_MAP_CONFIG,
  );
  return (Math.atan2(to.xFrac - from.xFrac, -(to.yFrac - from.yFrac)) * 180) / Math.PI;
}

function destSeatMeters(route: WalkingRoute | null, pins: CmsPin[]): SeatWorldM | null {
  if (!route?.indoorVenue) return null;
  const seatId = route.pinId.startsWith('seat:') ? route.pinId.slice(5) : null;
  const seat = getSeatRecord(seatId);
  if (seat) return seat;
  const pin = pins.find((row) => row.id === route.pinId);
  if (!pin) return null;
  return { x: pin.worldX * CM_TO_M, y: pin.worldY * CM_TO_M, z: pin.worldZ * CM_TO_M };
}

export function VenueMapView({ pins, onSelectPin, route = null, playerPose }: VenueMapViewProps) {
  const { t } = useTranslation();
  const viewport = useVenueMapViewport();
  const [mapLayer, setMapLayer] = useState<MapLayer>('poi');
  const [cameraData, setCameraData] = useState<Map<string, CameraInsight>>(new Map());
  const [selectedCamera, setSelectedCamera] = useState<VenueCamera | null>(null);
  const [cameraMetric, setCameraMetric] = useState<CameraMetric>('crowd');
  const pinScale = 1 / viewport.scale;
  const destSeat = useMemo(() => destSeatMeters(route, pins), [pins, route]);
  const routePaint = useMemo(() => indoorRoutePaint(route, destSeat), [destSeat, route]);
  const playerOnMap = poseToVenuePoint(playerPose);
  const playerHeading = poseToVenueHeadingDeg(playerPose);
  const routeEnd = routePaint.end;

  useEffect(() => {
    if (mapLayer !== 'cameras') return undefined;
    let active = true;
    const load = () => {
      void fetchCctvSnapshot(
        undefined,
        VENUE_CAMERAS.filter((camera) => camera.serial.startsWith('B8A44F')).map((camera) => camera.serial),
      ).then((snapshot) => {
        if (active) setCameraData(new Map(snapshot.cameras.map((camera) => [camera.serial, camera])));
      }).catch(() => undefined);
    };
    load();
    const timer = window.setInterval(load, 30_000);
    return () => {
      active = false;
      window.clearInterval(timer);
    };
  }, [mapLayer]);

  return (
    <div className={`venue-stage venue-stage--map${viewport.dragging ? ' venue-stage--dragging' : ''}`}>
      <div
        ref={viewport.viewportRef}
        className="venue-stage__viewport"
        role="region"
        aria-label={t('venue.label')}
        tabIndex={0}
        onKeyDown={viewport.onKeyDown}
      >
        <div
          ref={viewport.worldRef}
          className="venue-stage__world"
          style={{
            transform: `translate(-50%, -50%) translate(${viewport.panX}px, ${viewport.panY}px) scale(${viewport.scale})`,
          }}
        >
          <div className="venue-stage__map-wrap">
            <img className="venue-stage__map venue-stage__map--corridors" src={venueMapCorridorsUrl} alt="" draggable={false} />
            {mapLayer === 'cameras' ? (
              <div
                className="venue-camera-heat-layer"
                style={{ '--venue-corridor-mask': `url("${venueMapCorridorMaskUrl}")` } as CSSProperties}
                aria-hidden="true"
              >
                <div className="venue-camera-heat-field">
                  {VENUE_CAMERAS.map((camera) => {
                    const { xFrac, yFrac } = worldXzToMapFraction(camera.worldX, camera.worldZ, VENUE_MAP_CONFIG);
                    const level = metricLevel(cameraData.get(camera.serial), cameraMetric);
                    return (
                      <span
                        key={camera.id}
                        className="venue-camera-heat"
                        data-level={levelBand(level)}
                        style={{
                          left: `${xFrac * 100}%`,
                          top: `${yFrac * 100}%`,
                          transform: `translate(-50%, -50%) rotate(${cameraMapRotation(camera)}deg) scale(${pinScale})`,
                          '--camera-level': level ?? 0,
                          '--camera-area-scale': viewport.scale,
                        } as CSSProperties}
                      >
                        <span className="venue-camera__area" />
                      </span>
                    );
                  })}
                </div>
              </div>
            ) : null}
            <img className="venue-stage__map venue-stage__map--foreground" src={venueMapForegroundUrl} alt="" draggable={false} />
            {routePaint.runs.length > 0 ? (
              <svg className="venue-route" viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">
                {routePaint.runs.map((run, runIndex) => (
                  <g key={runIndex}>
                    <polyline className="venue-route__ink" points={run.ink} />
                    {run.bands.map((band, bandIndex) => (
                      <polyline
                        key={bandIndex}
                        className="venue-route__seg"
                        points={band.points}
                        style={{
                          opacity: 0.48 + band.t * 0.52,
                          strokeWidth: 0.95 + band.t * 0.95,
                        }}
                      />
                    ))}
                  </g>
                ))}
              </svg>
            ) : null}
            {routeEnd ? (
              <div
                className="route-crumb route-crumb--end venue-route-end"
                aria-hidden="true"
                style={{
                  left: `${routeEnd.xFrac * 100}%`,
                  top: `${routeEnd.yFrac * 100}%`,
                  transform: `translate(-50%, -50%) scale(${pinScale})`,
                }}
              />
            ) : null}
            {mapLayer === 'poi' ? pins.map((pin) => {
              const { xFrac, yFrac } = worldXzToMapFraction(pin.worldX, pin.worldZ, VENUE_MAP_CONFIG);
              return (
                <button
                  key={pin.id}
                  type="button"
                  className={`venue-pin venue-pin--${pin.kind}${route?.pinId === pin.id ? ' venue-pin--route-end' : ''}`}
                  style={{
                    left: `${xFrac * 100}%`,
                    top: `${yFrac * 100}%`,
                    transform: `translate(-50%, -90%) scale(${pinScale})`,
                  }}
                  onClick={() => onSelectPin(pin)}
                >
                  <span className="sr-only">{pinDisplayTitle(pin, t)}</span>
                </button>
              );
            }) : null}
            {mapLayer === 'cameras' ? VENUE_CAMERAS.map((camera) => {
              const { xFrac, yFrac } = worldXzToMapFraction(camera.worldX, camera.worldZ, VENUE_MAP_CONFIG);
              const insight = cameraData.get(camera.serial);
              const level = metricLevel(insight, cameraMetric);
              const cameraStyle = {
                left: `${xFrac * 100}%`,
                top: `${yFrac * 100}%`,
                transform: `translate(-50%, -50%) rotate(${cameraMapRotation(camera)}deg) scale(${pinScale})`,
                '--camera-level': level ?? 0,
                '--camera-area-scale': viewport.scale,
              } as CSSProperties;
              return (
                <button
                  key={camera.id}
                  type="button"
                  className={`venue-camera${selectedCamera?.id === camera.id ? ' venue-camera--selected' : ''}`}
                  data-level={levelBand(level)}
                  style={cameraStyle}
                  aria-label={t('venue.cameraLabel', { id: camera.id })}
                  onClick={() => setSelectedCamera(camera)}
                >
                  <span className="venue-camera__cone" aria-hidden="true" />
                  <span className={`venue-camera__dot${insight ? ' venue-camera__dot--online' : ''}`} aria-hidden="true" />
                </button>
              );
            }) : null}
            <div
              className="walk-player venue-player"
              role="img"
              aria-label={t('map.playerLocation')}
              style={{
                left: `${playerOnMap.xFrac * 100}%`,
                top: `${playerOnMap.yFrac * 100}%`,
                transform: `translate(-50%, -50%) rotate(${playerHeading}deg) scale(${pinScale})`,
              }}
            >
              <span className="walk-player__arrow" aria-hidden="true" />
            </div>
          </div>
        </div>
      </div>
      <div className="venue-map-layers" role="group" aria-label={t('venue.mapContent')}>
        <button type="button" aria-pressed={mapLayer === 'poi'} onClick={() => { setMapLayer('poi'); setSelectedCamera(null); }}>{t('venue.pois')}</button>
        <button type="button" aria-pressed={mapLayer === 'cameras'} onClick={() => setMapLayer('cameras')}>{t('venue.cameras')}</button>
      </div>
      {mapLayer === 'cameras' ? (
        <div className="venue-camera-metrics" role="group" aria-label={t('venue.sensorMetric')}>
          <button type="button" aria-pressed={cameraMetric === 'crowd'} onClick={() => setCameraMetric('crowd')}>{t('venue.crowdDensity')}</button>
          <button type="button" aria-pressed={cameraMetric === 'sound'} onClick={() => setCameraMetric('sound')}>{t('venue.soundLevel')}</button>
          <span className="venue-camera-metrics__legend" aria-hidden="true"><i />{t('venue.low')}<b />{t('venue.high')}</span>
        </div>
      ) : null}
      {mapLayer === 'cameras' && selectedCamera ? (() => {
        const insight = cameraData.get(selectedCamera.serial);
        return (
          <aside className="venue-camera-card">
            <button type="button" className="venue-camera-card__close" aria-label={t('venue.closeCamera')} onClick={() => setSelectedCamera(null)}>×</button>
            <strong>{selectedCamera.id}</strong>
            <span>{insight ? t('venue.cameraOnline') : t('venue.cameraNoRecentData')}</span>
            {insight ? (
              <div className="venue-camera-card__metrics">
                <div className="venue-camera-meter">
                  <div><span>{t('venue.crowdDensity')}</span><strong>{t(`venue.level.${levelBand(metricLevel(insight, 'crowd'))}`)}</strong></div>
                  <span className="venue-camera-meter__track" role="meter" aria-label={t('venue.crowdDensity')} aria-valuemin={0} aria-valuemax={CROWD_DISPLAY_MAX} aria-valuenow={Math.min(insight.people, CROWD_DISPLAY_MAX)}>
                    <i style={{ width: `${(metricLevel(insight, 'crowd') ?? 0) * 100}%` }} />
                  </span>
                  <small>{t('venue.peopleObserved', { count: insight.people })}</small>
                </div>
                <div className="venue-camera-meter">
                  <div><span>{t('venue.soundLevel')}</span><strong>{insight.leq === null ? '–' : `${Math.round(insight.leq)} dB`}</strong></div>
                  <span className="venue-camera-meter__track" role="meter" aria-label={t('venue.soundLevel')} aria-valuemin={SOUND_DISPLAY_MIN_DB} aria-valuemax={SOUND_DISPLAY_MAX_DB} aria-valuenow={insight.leq ?? undefined}>
                    <i style={{ width: `${(metricLevel(insight, 'sound') ?? 0) * 100}%` }} />
                  </span>
                </div>
                <small>{t('venue.liveEstimateNote')}</small>
              </div>
            ) : null}
          </aside>
        );
      })() : null}
      <div className="venue-zoom">
        <button
          type="button"
          className="icon-button venue-zoom__btn"
          onClick={viewport.zoomIn}
          disabled={!viewport.canZoomIn}
          aria-label={t('venue.zoomIn')}
        >
          <span aria-hidden="true">+</span>
        </button>
        <button
          type="button"
          className="icon-button venue-zoom__btn"
          onClick={viewport.zoomOut}
          disabled={!viewport.canZoomOut}
          aria-label={t('venue.zoomOut')}
        >
          <span aria-hidden="true">−</span>
        </button>
      </div>
    </div>
  );
}
