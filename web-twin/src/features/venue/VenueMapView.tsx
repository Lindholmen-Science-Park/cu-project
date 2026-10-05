import { useEffect, useMemo, useRef, useState, type CSSProperties } from 'react';
import { useTranslation } from 'react-i18next';

import type { CmsPin } from '../../services/cmsRows';
import { fetchCctvSnapshot, type CameraInsight } from '../../services/cctvEvents';
import {
  defaultForecastHour,
  FORECAST_HOUR_COUNT,
  forecastBarValue,
  forecastDate,
  forecastVenueSummary,
  forecastWeekDateKeys,
  formatForecastHour,
  loadForecastDay,
  median,
  type CameraForecast,
  type ForecastBar,
  type OrdinaryDayForecast,
} from '../../services/ordinaryDayForecast';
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

function forecastLevel(forecast: CameraForecast | undefined, metric: CameraMetric): number | null {
  if (!forecast) return null;
  if (metric === 'sound') {
    return forecast.leqMedian === null
      ? null
      : clamp01((forecast.leqMedian - SOUND_DISPLAY_MIN_DB) / (SOUND_DISPLAY_MAX_DB - SOUND_DISPLAY_MIN_DB));
  }
  return clamp01(forecast.peopleMedian / CROWD_DISPLAY_MAX);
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

function mixChannel(from: number, to: number, t: number): number {
  return Math.round(from + (to - from) * t);
}

function mixHex(from: string, to: string, t: number): string {
  const channel = (hex: string, offset: number) => parseInt(hex.slice(offset, offset + 2), 16);
  const red = mixChannel(channel(from, 1), channel(to, 1), t);
  const green = mixChannel(channel(from, 3), channel(to, 3), t);
  const blue = mixChannel(channel(from, 5), channel(to, 5), t);
  return `rgb(${red}, ${green}, ${blue})`;
}

/** Green at rest, red when full, yellow in between. Grey when there is no reading. */
function heatColor(level: number | null): string {
  if (level === null) return '#8a8a8a';
  if (level <= 0.5) return mixHex('#2ea043', '#e6c229', level / 0.5);
  return mixHex('#e6c229', '#e23b2b', (level - 0.5) / 0.5);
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

function forecastDayParts(dateKey: string, language: string): { weekday: string; day: string } {
  const parts = new Intl.DateTimeFormat(language, {
    weekday: 'short',
    day: 'numeric',
    timeZone: 'Europe/Stockholm',
  }).formatToParts(forecastDate(dateKey));
  return {
    weekday: parts.find((part) => part.type === 'weekday')?.value ?? dateKey,
    day: parts.find((part) => part.type === 'day')?.value ?? '',
  };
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
  const { t, i18n } = useTranslation();
  const viewport = useVenueMapViewport();
  const [mapLayer, setMapLayer] = useState<MapLayer>('poi');
  const [cameraData, setCameraData] = useState<Map<string, CameraInsight>>(new Map());
  const [selectedCamera, setSelectedCamera] = useState<VenueCamera | null>(null);
  const [cameraMetric, setCameraMetric] = useState<CameraMetric>('crowd');
  const [forecastOn, setForecastOn] = useState(false);
  const [forecastDays] = useState(() => forecastWeekDateKeys(new Date()));
  const [forecastDayKey, setForecastDayKey] = useState(() => forecastWeekDateKeys(new Date())[0]);
  const [forecastHour, setForecastHour] = useState(() => defaultForecastHour(new Date()));
  const [hourBars, setHourBars] = useState<Array<ForecastBar | null>>(() => Array.from({ length: FORECAST_HOUR_COUNT }, () => null));
  const [forecast, setForecast] = useState<OrdinaryDayForecast | null>(null);
  const forecastHourRef = useRef(forecastHour);
  const loadedHoursRef = useRef<Array<OrdinaryDayForecast | null>>(Array.from({ length: FORECAST_HOUR_COUNT }, () => null));
  forecastHourRef.current = forecastHour;
  const pinScale = 1 / viewport.scale;
  const destSeat = useMemo(() => destSeatMeters(route, pins), [pins, route]);
  const routePaint = useMemo(() => indoorRoutePaint(route, destSeat), [destSeat, route]);
  const playerOnMap = poseToVenuePoint(playerPose);
  const playerHeading = poseToVenueHeadingDeg(playerPose);
  const routeEnd = routePaint.end;

  useEffect(() => {
    if (mapLayer !== 'cameras' || forecastOn) return undefined;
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
  }, [forecastOn, mapLayer]);

  useEffect(() => {
    if (mapLayer !== 'cameras' || !forecastOn) return undefined;
    const controller = new AbortController();
    const emptyHours = Array.from({ length: FORECAST_HOUR_COUNT }, () => null);
    loadedHoursRef.current = emptyHours.slice();
    setHourBars(emptyHours);
    setForecast(null);
    void loadForecastDay(forecastDayKey, controller.signal, (hour, result) => {
      loadedHoursRef.current[hour] = result;
      setHourBars((current) => {
        const next = current.slice();
        next[hour] = forecastBarValue(result);
        return next;
      });
      if (hour === forecastHourRef.current) setForecast(result);
    }).then((hours) => {
      if (controller.signal.aborted) return;
      loadedHoursRef.current = hours.slice();
      setHourBars(hours.map((result) => forecastBarValue(result)));
      setForecast(hours[forecastHourRef.current] ?? null);
    }).catch((error: unknown) => {
      if (error instanceof DOMException && error.name === 'AbortError') return;
      setForecast(null);
    });
    return () => controller.abort();
  }, [forecastDayKey, forecastOn, mapLayer]);

  const forecastCameras = forecast?.kind === 'ordinary' ? forecast.cameras : null;
  const forecastSummary = useMemo(() => forecastVenueSummary(forecast), [forecast]);
  const liveSummary = useMemo(() => {
    const onMap = new Set(VENUE_CAMERAS.map((camera) => camera.serial));
    let visitors = 0;
    let any = false;
    const sound: number[] = [];
    for (const [serial, insight] of cameraData) {
      if (!onMap.has(serial)) continue;
      visitors += insight.people;
      any = true;
      if (insight.leq !== null) sound.push(insight.leq);
    }
    if (!any) return null;
    const soundMedian = median(sound);
    return {
      visitors: Math.round(visitors),
      sound: soundMedian === null ? null : Math.round(soundMedian),
    };
  }, [cameraData]);
  const forecastTime = formatForecastHour(forecastHour);
  const barPercents = useMemo(() => {
    const values = hourBars.map((bar) => (bar === null ? null : cameraMetric === 'sound' ? bar.sound : bar.people));
    const max = values.reduce<number>((peak, value) => (value !== null && value > peak ? value : peak), 0);
    return values.map((value) => (value === null || max <= 0 ? 0 : Math.max(12, Math.round((value / max) * 100))));
  }, [cameraMetric, hourBars]);
  const levelFor = (serial: string) => (
    forecastOn
      ? forecastLevel(forecastCameras?.get(serial), cameraMetric)
      : metricLevel(cameraData.get(serial), cameraMetric)
  );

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
                    const level = levelFor(camera.serial);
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
                          '--camera-color': heatColor(level),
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
              const cameraForecast = forecastCameras?.get(camera.serial);
              const level = levelFor(camera.serial);
              const cameraStyle = {
                left: `${xFrac * 100}%`,
                top: `${yFrac * 100}%`,
                transform: `translate(-50%, -50%) rotate(${cameraMapRotation(camera)}deg) scale(${pinScale})`,
                '--camera-level': level ?? 0,
                '--camera-color': heatColor(level),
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
                  <span className={`venue-camera__dot${(forecastOn ? cameraForecast : insight) ? ' venue-camera__dot--online' : ''}`} aria-hidden="true" />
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
        {mapLayer === 'cameras' && selectedCamera ? (() => {
          const insight = cameraData.get(selectedCamera.serial);
          const cameraForecast = forecastCameras?.get(selectedCamera.serial);
          const crowdLevel = forecastOn ? forecastLevel(cameraForecast, 'crowd') : metricLevel(insight, 'crowd');
          const soundLevel = forecastOn ? forecastLevel(cameraForecast, 'sound') : metricLevel(insight, 'sound');
          const hasReading = forecastOn ? Boolean(cameraForecast) : Boolean(insight);
          return (
            <aside className="venue-camera-card">
              <button type="button" className="venue-camera-card__close" aria-label={t('venue.closeCamera')} onClick={() => setSelectedCamera(null)}>×</button>
              <strong>{selectedCamera.id}</strong>
              <span>{hasReading ? (forecastOn ? t('venue.forecastReady') : t('venue.cameraOnline')) : (forecastOn ? t('venue.forecastEmpty') : t('venue.cameraNoRecentData'))}</span>
              {hasReading ? (
                <div className="venue-camera-card__metrics">
                  <div className="venue-camera-meter">
                    <div><span>{t('venue.crowdDensity')}</span><strong>{t(`venue.level.${levelBand(crowdLevel)}`)}</strong></div>
                    <span className="venue-camera-meter__track" role="meter" aria-label={t('venue.crowdDensity')} aria-valuemin={0} aria-valuemax={CROWD_DISPLAY_MAX} aria-valuenow={Math.min(forecastOn ? (cameraForecast?.peopleMedian ?? 0) : (insight?.people ?? 0), CROWD_DISPLAY_MAX)}>
                      <i style={{ width: `${(crowdLevel ?? 0) * 100}%` }} />
                    </span>
                    <small>
                      {forecastOn && cameraForecast
                        ? t('venue.forecastPeople', { low: cameraForecast.peopleLow, high: cameraForecast.peopleHigh })
                        : t('venue.peopleObserved', { count: insight?.people ?? 0 })}
                    </small>
                  </div>
                  <div className="venue-camera-meter">
                    <div><span>{t('venue.soundLevel')}</span><strong>{(forecastOn ? cameraForecast?.leqMedian : insight?.leq) == null ? '–' : `${Math.round((forecastOn ? cameraForecast?.leqMedian : insight?.leq) ?? 0)} dB`}</strong></div>
                    <span className="venue-camera-meter__track" role="meter" aria-label={t('venue.soundLevel')} aria-valuemin={SOUND_DISPLAY_MIN_DB} aria-valuemax={SOUND_DISPLAY_MAX_DB} aria-valuenow={(forecastOn ? cameraForecast?.leqMedian : insight?.leq) ?? undefined}>
                      <i style={{ width: `${(soundLevel ?? 0) * 100}%` }} />
                    </span>
                  </div>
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
      <div className="venue-map-layers" role="group" aria-label={t('venue.mapContent')}>
        <button type="button" aria-pressed={mapLayer === 'poi'} onClick={() => { setMapLayer('poi'); setSelectedCamera(null); }}>{t('venue.pois')}</button>
        <button type="button" aria-pressed={mapLayer === 'cameras'} onClick={() => setMapLayer('cameras')}>{t('venue.cameras')}</button>
      </div>
      {mapLayer === 'cameras' ? (
        <div className="venue-camera-metrics">
          <div role="group" aria-label={t('venue.sensorMetric')}>
            <button type="button" aria-pressed={cameraMetric === 'crowd'} onClick={() => setCameraMetric('crowd')}>{t('venue.crowdDensity')}</button>
            <button type="button" aria-pressed={cameraMetric === 'sound'} onClick={() => setCameraMetric('sound')}>{t('venue.soundLevel')}</button>
          </div>
          <button
            type="button"
            className="venue-camera-metrics__forecast"
            aria-pressed={forecastOn}
            onClick={() => setForecastOn((current) => !current)}
          >
            {t('venue.forecast')}
          </button>
          {forecastOn ? (
            <div className="venue-forecast-days" role="group" aria-label={t('venue.forecastWeek')}>
              {forecastDays.map((dateKey) => {
                const parts = forecastDayParts(dateKey, i18n.language);
                return (
                  <button
                    key={dateKey}
                    type="button"
                    aria-pressed={dateKey === forecastDayKey}
                    onClick={() => setForecastDayKey(dateKey)}
                  >
                    <span>{parts.weekday}</span>
                    <span>{parts.day}</span>
                  </button>
                );
              })}
            </div>
          ) : null}
          {forecastOn ? (
            <label className="venue-forecast-time">
              <span>{t('venue.forecastTime', { time: forecastTime })}</span>
              <span className="venue-forecast-bars" aria-hidden="true">
                {barPercents.map((percent, hour) => (
                  <span
                    key={hour}
                    data-state={hourBars[hour] === null ? 'pending' : percent === 0 ? 'empty' : 'ready'}
                    style={{
                      '--bar': `${percent}%`,
                      ...(percent > 0 ? { background: heatColor(percent / 100) } : {}),
                    } as CSSProperties}
                  />
                ))}
              </span>
              <input
                type="range"
                min={0}
                max={FORECAST_HOUR_COUNT - 1}
                step={1}
                value={forecastHour}
                aria-valuetext={forecastTime}
                onChange={(event) => {
                  const hour = Number(event.target.value);
                  setForecastHour(hour);
                  const ready = loadedHoursRef.current[hour];
                  if (ready) setForecast(ready);
                }}
              />
              <span className="venue-forecast-ticks" aria-hidden="true">
                {[0, 6, 12, 18].map((hour) => (
                  <span key={hour} style={{ left: `${(hour / (FORECAST_HOUR_COUNT - 1)) * 100}%` }}>
                    {formatForecastHour(hour)}
                  </span>
                ))}
              </span>
            </label>
          ) : null}
          {forecastOn && forecastSummary ? (
            <p className="venue-forecast-summary">
              <span>
                {forecastSummary.low === forecastSummary.high
                  ? t('venue.forecastVisitorsExact', { count: forecastSummary.visitors })
                  : t('venue.forecastVisitors', { count: forecastSummary.visitors, low: forecastSummary.low, high: forecastSummary.high })}
              </span>
              {forecastSummary.sound !== null ? <span>{t('venue.forecastSound', { level: forecastSummary.sound })}</span> : null}
            </p>
          ) : null}
          {!forecastOn ? (
            <p className="venue-forecast-summary">
              <span className="venue-live-summary">
                <span className="venue-live-label">{t('cctv.live')}</span>
                {liveSummary ? <span>{t('venue.peopleObserved', { count: liveSummary.visitors })}</span> : null}
              </span>
              {liveSummary?.sound != null ? <span>{t('venue.forecastSound', { level: liveSummary.sound })}</span> : null}
            </p>
          ) : null}
        </div>
      ) : null}
    </div>
  );
}
