import { useCallback, useEffect, useId, useMemo, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';

import { useWebTwinState } from './WebTwinState';
import { ChromeNav } from '../features/chrome/ChromeNav';
import { ControlsMenu } from '../features/chrome/ControlsMenu';
import { ModeStage } from '../features/map/ModeStage';
import { RouteBar } from '../features/navigation/RouteBar';
import type { PlayerPose, RouteUiStatus, WalkingRoute } from '../features/navigation/routeTypes';
import { SettingsDialog } from '../features/settings/SettingsDialog';
import { useCms } from '../features/cms/CmsContext';
import { FilterDialog } from '../features/cms/FilterDialog';
import { PoiSheet } from '../features/cms/PoiSheet';
import { MediaOverlay } from '../features/immersive/MediaOverlay';
import { ImportSettingsDialog } from '../features/settings/ImportSettingsDialog';
import { usePrefs } from '../features/settings/PrefsContext';
import type { CmsPin } from '../services/cmsRows';
import { pinIsIndoorVenue, planWalkingRoute } from '../services/planWalkingRoute';
import { DEFAULT_PIN_FILTER, filterPins, type PinFilterState } from '../services/pinFilter';
import { stripShareParamFromWindowUrl, type SettingsBundleV1 } from '../services/settingsBundle';
import { cuFrontSpawnPose } from '../services/cmsEntrance';
import type { StageMode } from '../features/map/ModeStage';
import { useRouteFollow } from '../features/navigation/useRouteFollow';
import { seatRecordToDest } from '../features/venue/seats/bowlRoute';
import { getSeatRecord } from '../features/venue/seats/seatsLookup';

type AppProps = {
  pendingShareBundle: SettingsBundleV1 | null;
};

export function App({ pendingShareBundle }: AppProps) {
  const { t } = useTranslation();
  const { requestedMode, env, seat: deepLinkSeat } = useWebTwinState();
  const { applyImportedBundle } = usePrefs();
  const { catalog, selectedEventId, setSelectedEventId, eventLabel, pins, entrance, status, errorMessage } = useCms();
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [filterOpen, setFilterOpen] = useState(false);
  const [menuOpen, setMenuOpen] = useState(false);
  const menuId = useId();
  const [filter, setFilter] = useState<PinFilterState>(DEFAULT_PIN_FILTER);
  const [mode, setMode] = useState<StageMode>(requestedMode === 'venue' || deepLinkSeat ? 'venue' : 'map');
  const [arenaChrome, setArenaChrome] = useState(requestedMode === 'venue' || Boolean(deepLinkSeat));
  const [selectedPin, setSelectedPin] = useState<CmsPin | null>(null);
  const [mediaPin, setSelectedMedia] = useState<CmsPin | null>(null);
  const [shareBundle, setShareBundle] = useState<SettingsBundleV1 | null>(pendingShareBundle);
  const [playerPose, setPlayerPose] = useState<PlayerPose>(cuFrontSpawnPose);
  const [route, setRoute] = useState<WalkingRoute | null>(null);
  const [routeStatus, setRouteStatus] = useState<RouteUiStatus>('idle');
  const [navPhase, setNavPhase] = useState<'idle' | 'following' | 'arrived'>('idle');
  const [seatFinderOpen, setSeatFinderOpen] = useState(false);
  const routeAbortRef = useRef<AbortController | null>(null);

  const visiblePins = useMemo(() => filterPins(pins, filter), [pins, filter]);

  useEffect(() => {
    if (selectedPin && !visiblePins.some((pin) => pin.id === selectedPin.id)) {
      setSelectedPin(null);
    }
  }, [visiblePins, selectedPin]);

  useEffect(() => {
    return () => {
      routeAbortRef.current?.abort();
    };
  }, []);

  const openSettings = useCallback(() => {
    setMenuOpen(false);
    setFilterOpen(false);
    setSettingsOpen(true);
  }, []);
  const closeSettings = useCallback(() => setSettingsOpen(false), []);
  const openFilters = useCallback(() => {
    setMenuOpen(false);
    setSettingsOpen(false);
    setFilterOpen(true);
  }, []);
  const closeFilters = useCallback(() => setFilterOpen(false), []);
  const closeMenu = useCallback(() => setMenuOpen(false), []);
  const toggleMenu = useCallback(() => {
    setSettingsOpen(false);
    setFilterOpen(false);
    setMenuOpen((open) => !open);
  }, []);
  const selectMap = useCallback(() => {
    setMenuOpen(false);
    setMode('map');
  }, []);
  const selectVenue = useCallback(() => {
    setMenuOpen(false);
    setSelectedPin(null);
    setArenaChrome(true);
    setMode('venue');
  }, []);
  const openSeatFinder = useCallback(() => {
    setMenuOpen(false);
    setSelectedPin(null);
    setArenaChrome(true);
    setMode('venue');
    setSeatFinderOpen(true);
  }, []);
  const toggleView = useCallback(() => {
    setMenuOpen(false);
    if (mode === 'venue' || mode === 'walk') {
      setMode('map');
      return;
    }
    if (arenaChrome) {
      setSelectedPin(null);
      setMode('venue');
      return;
    }
    setMode('walk');
  }, [arenaChrome, mode]);
  const closePin = useCallback(() => setSelectedPin(null), []);
  const closeMedia = useCallback(() => setSelectedMedia(null), []);
  const clearRoute = useCallback(() => {
    routeAbortRef.current?.abort();
    routeAbortRef.current = null;
    setRoute(null);
    setRouteStatus('idle');
    setNavPhase('idle');
  }, []);
  const startNavigation = useCallback(() => {
    if (!route) return;
    setMenuOpen(false);
    setSelectedPin(null);
    setMode((current) => (current === 'walk' ? 'map' : current));
    setNavPhase('following');
  }, [route]);
  const { remainingSeconds } = useRouteFollow({
    route,
    running: navPhase === 'following',
    entrance,
    onPose: setPlayerPose,
    onEnterVenue: selectVenue,
    onArrive: () => setNavPhase('arrived'),
  });
  const planToDest = useCallback(
    async (dest: {
      id: string;
      lon: number;
      lat: number;
      worldY?: number;
      indoorVenue?: boolean;
      accessibleRoute?: boolean;
      startNow?: boolean;
    }) => {
      routeAbortRef.current?.abort();
      const ac = new AbortController();
      routeAbortRef.current = ac;
      setRouteStatus('loading');
      setRoute(null);
      setNavPhase('idle');
      setSelectedPin(null);
      const indoorVenue = dest.indoorVenue === true && pinIsIndoorVenue(dest, entrance);
      setArenaChrome(indoorVenue);
      const originWorldY = playerPose.worldY ?? entrance.worldY;
      const path = await planWalkingRoute({
        origin: { lon: playerPose.lon, lat: playerPose.lat },
        dest: { ...dest, indoorVenue },
        entrance,
        mapboxToken: env.mapboxToken,
        gateUrl: env.gateWayfindingApiUrl,
        gateApiKey: env.gateWayfindingApiKey,
        accessibleRoute: dest.accessibleRoute,
        originWorldY,
        signal: ac.signal,
      });
      if (ac.signal.aborted) return;
      if (!path) {
        setRoute(null);
        setRouteStatus('error');
        return;
      }
      setRoute({
        ...path,
        pinId: dest.id,
        indoorVenue,
        originWorldY,
        destWorldY: dest.worldY,
      });
      setRouteStatus('idle');
      if (dest.startNow) {
        setMode((current) => (indoorVenue ? 'venue' : current === 'walk' ? 'map' : current));
        setNavPhase('following');
      }
    },
    [env.gateWayfindingApiKey, env.gateWayfindingApiUrl, env.mapboxToken, entrance, playerPose],
  );
  const goToSeat = useCallback(
    (seatId: string, accessible: boolean) => {
      const record = getSeatRecord(seatId);
      if (!record) return;
      const dest = seatRecordToDest(record);
      void planToDest({
        id: `seat:${seatId}`,
        lon: dest.lon,
        lat: dest.lat,
        worldY: dest.worldY,
        indoorVenue: true,
        accessibleRoute: accessible,
        startNow: true,
      });
    },
    [planToDest],
  );
  const onGetDirections = useCallback(
    (pin: CmsPin) => {
      void planToDest({
        id: pin.id,
        lon: pin.lon,
        lat: pin.lat,
        worldY: pin.worldY,
        indoorVenue: true,
      });
    },
    [planToDest],
  );
  const onChooseMapPoint = useCallback(
    (point: { lon: number; lat: number }) => {
      if (navPhase === 'following') return;
      void planToDest({
        id: `map:${point.lon.toFixed(6)},${point.lat.toFixed(6)}`,
        lon: point.lon,
        lat: point.lat,
        indoorVenue: false,
      });
    },
    [navPhase, planToDest],
  );

  const statusText =
    status === 'loading'
      ? t('cms.loading')
      : status === 'error'
        ? t('cms.error')
        : !env.cmsApiBaseUrl
          ? t('cms.missingUrl')
          : catalog.length === 0 && status === 'ready'
            ? t('cms.empty')
            : '';

  return (
    <div className="app-shell">
      <h1 className="sr-only">{t('app.title')}</h1>
      <ChromeNav
        menuOpen={menuOpen}
        menuId={menuId}
        mode={mode}
        arenaChrome={arenaChrome}
        onToggleMenu={toggleMenu}
        onToggleView={toggleView}
      />
      {statusText ? (
        <p className="app-status" role="status">
          {statusText}
          {status === 'error' && errorMessage ? ` (${errorMessage})` : null}
        </p>
      ) : null}
      <main id="main-content" className="app-main" tabIndex={-1}>
        <ModeStage
          mode={mode}
          pins={visiblePins}
          onSelectPin={setSelectedPin}
          mapEnabled={Boolean(env.mapboxToken)}
          route={route}
          playerPose={playerPose}
          onPlayerPoseChange={setPlayerPose}
          onOpenVenue={selectVenue}
          onChooseMapPoint={onChooseMapPoint}
          routePicking={navPhase !== 'following'}
          navigating={navPhase === 'following'}
          initialSeatId={deepLinkSeat}
          seatFinderOpen={seatFinderOpen}
          onSeatFinderOpenChange={setSeatFinderOpen}
          onGoToSeat={goToSeat}
        />
      </main>
      {!selectedPin && !mediaPin && !menuOpen && !settingsOpen && !filterOpen && !shareBundle && !seatFinderOpen ? (
        <RouteBar
          route={route}
          status={routeStatus}
          navigating={navPhase === 'following'}
          arrived={navPhase === 'arrived'}
          remainingSeconds={navPhase === 'following' ? remainingSeconds : route?.durationSeconds ?? 0}
          onStart={startNavigation}
          onClear={clearRoute}
        />
      ) : null}
      <SettingsDialog open={settingsOpen} onClose={closeSettings} />
      <ControlsMenu
        id={menuId}
        open={menuOpen}
        catalog={catalog}
        selectedEventId={selectedEventId}
        eventLabel={eventLabel}
        mode={mode}
        onSelectEvent={setSelectedEventId}
        onSelectMap={selectMap}
        onSelectVenue={selectVenue}
        onOpenSeatFinder={openSeatFinder}
        onOpenFilters={openFilters}
        onOpenSettings={openSettings}
        onClose={closeMenu}
      />
      <FilterDialog
        open={filterOpen}
        filter={filter}
        visibleCount={visiblePins.length}
        onFilterChange={setFilter}
        onClose={closeFilters}
      />
      {selectedPin && !mediaPin ? (
        <PoiSheet
          pin={selectedPin}
          onClose={closePin}
          onGetDirections={onGetDirections}
          routing={routeStatus === 'loading'}
          onOpenMedia={(pin) => {
            setSelectedPin(null);
            setSelectedMedia(pin);
          }}
        />
      ) : null}
      {mediaPin ? <MediaOverlay pin={mediaPin} onClose={closeMedia} /> : null}
      {shareBundle ? (
        <ImportSettingsDialog
          onAccept={() => {
            applyImportedBundle(shareBundle);
            setShareBundle(null);
            stripShareParamFromWindowUrl();
          }}
          onDecline={() => {
            setShareBundle(null);
            stripShareParamFromWindowUrl();
          }}
        />
      ) : null}
    </div>
  );
}
