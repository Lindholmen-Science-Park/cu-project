import { useCallback, useEffect, useId, useMemo, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';

import { useWebTwinState } from './WebTwinState';
import { ChromeNav } from '../features/chrome/ChromeNav';
import { ControlsMenu } from '../features/chrome/ControlsMenu';
import { GuideChatOverlay } from '../features/chat/GuideChatOverlay';
import { LiveVenueStatusDialog } from '../features/cctv/LiveVenueStatusDialog';
import { readCityEngine, writeCityEngine, type CityEngine } from '../features/map/cityEngine';
import { ModeStage } from '../features/map/ModeStage';
import { GateDebugPanel } from '../features/navigation/GateDebugPanel';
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
import { playerStartPose } from '../services/cmsEntrance';
import {
  DEFAULT_GATE_MODEL,
  gateFoyerStartPose,
  type GateGraphModel,
} from '../services/gateWayfinding';
import type { StageMode } from '../features/map/ModeStage';
import { useRouteFollow } from '../features/navigation/useRouteFollow';
import { seatRecordToDest } from '../features/venue/seats/bowlRoute';
import { planIndoorClickWalk } from '../features/venue/seats/clickWalk';
import { drapeWalkingRoute } from '../features/venue/seats/floorHeights';
import { applyGateCalib, IDENTITY_GATE_CALIB, type GateCalib } from '../services/gateCalib';
import { getSeatRecord } from '../features/venue/seats/seatsLookup';
import type { VenueCameraMode } from '../features/venue/VenueView';
import type { GateGraphView } from '../services/gateGraph';
import { NO_ROUTE_AVOIDANCE, type RouteAvoidancePreferences } from '../services/gateRouteAvoidance';

type AppProps = {
  pendingShareBundle: SettingsBundleV1 | null;
};

type PlanDest = {
  id: string;
  lon: number;
  lat: number;
  worldY?: number;
  indoorVenue?: boolean;
  accessibleRoute?: boolean;
  avoidance?: RouteAvoidancePreferences;
};

export function App({ pendingShareBundle }: AppProps) {
  const { t } = useTranslation();
  const { requestedMode, env, seat: deepLinkSeat, gateZ, gateDebug, gateNode } = useWebTwinState();
  const { applyImportedBundle } = usePrefs();
  const { catalog, selectedEventId, setSelectedEventId, eventLabel, pins, entrance, status, errorMessage } = useCms();
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [filterOpen, setFilterOpen] = useState(false);
  const [menuOpen, setMenuOpen] = useState(false);
  const menuId = useId();
  const [filter, setFilter] = useState<PinFilterState>(DEFAULT_PIN_FILTER);
  const [mode, setMode] = useState<StageMode>(requestedMode === 'venue' || deepLinkSeat ? 'venue' : 'map');
  const [cityEngine, setCityEngine] = useState<CityEngine>(readCityEngine);
  const [arenaChrome, setArenaChrome] = useState(requestedMode === 'venue' || Boolean(deepLinkSeat));
  const [venueCamera, setVenueCamera] = useState<VenueCameraMode>('overview');
  const [selectedPin, setSelectedPin] = useState<CmsPin | null>(null);
  const [mediaPin, setSelectedMedia] = useState<CmsPin | null>(null);
  const [shareBundle, setShareBundle] = useState<SettingsBundleV1 | null>(pendingShareBundle);
  const startAtGateFoyer = Boolean(gateNode) && gateNode !== '0';
  const [playerPose, setPlayerPose] = useState<PlayerPose>(() =>
    startAtGateFoyer ? gateFoyerStartPose() : playerStartPose(entrance),
  );
  const playerPoseRef = useRef(playerPose);
  playerPoseRef.current = playerPose;
  const [route, setRoute] = useState<WalkingRoute | null>(null);
  const [gateCalib, setGateCalib] = useState<GateCalib>(IDENTITY_GATE_CALIB);
  const [gateModel, setGateModel] = useState<GateGraphModel>(DEFAULT_GATE_MODEL);
  const [showGateGraph, setShowGateGraph] = useState(gateDebug);
  const lastPlanDestRef = useRef<PlanDest | null>(null);
  const liveRoute = useMemo(() => applyGateCalib(route, gateCalib), [route, gateCalib]);
  const [routeStatus, setRouteStatus] = useState<RouteUiStatus>('idle');
  const [navPhase, setNavPhase] = useState<'idle' | 'following' | 'arrived'>('idle');
  const [clickRoute, setClickRoute] = useState<WalkingRoute | null>(null);
  const liveClickRoute = useMemo(() => applyGateCalib(clickRoute, gateCalib), [clickRoute, gateCalib]);
  const overlayRoute = navPhase === 'following' ? liveRoute : liveClickRoute ?? liveRoute;
  const gateGraph = useMemo<GateGraphView>(
    () => ({
      model: gateModel,
      visible: showGateGraph,
      calib: gateCalib,
      route: overlayRoute,
    }),
    [gateCalib, gateModel, overlayRoute, showGateGraph],
  );
  const [seatFinderOpen, setSeatFinderOpen] = useState(false);
  const [chatOpen, setChatOpen] = useState(false);
  const [liveStatusOpen, setLiveStatusOpen] = useState(false);
  const routeAbortRef = useRef<AbortController | null>(null);
  const clickAbortRef = useRef<AbortController | null>(null);
  const clickNonceRef = useRef(0);

  const visiblePins = useMemo(() => filterPins(pins, filter), [pins, filter]);

  useEffect(() => {
    if (selectedPin && !visiblePins.some((pin) => pin.id === selectedPin.id)) {
      setSelectedPin(null);
    }
  }, [visiblePins, selectedPin]);

  const spawnLockedRef = useRef(startAtGateFoyer);

  useEffect(() => {
    return () => {
      routeAbortRef.current?.abort();
      clickAbortRef.current?.abort();
    };
  }, []);

  useEffect(() => {
    if (startAtGateFoyer) {
      setPlayerPose(gateFoyerStartPose());
      spawnLockedRef.current = true;
      return;
    }
    if (spawnLockedRef.current) return;
    setPlayerPose(playerStartPose(entrance));
    if (entrance.source === 'cms') spawnLockedRef.current = true;
  }, [entrance, startAtGateFoyer]);

  const onPlayerPoseChange = useCallback((pose: PlayerPose) => {
    spawnLockedRef.current = true;
    setPlayerPose(pose);
  }, []);

  const openSettings = useCallback(() => {
    setMenuOpen(false);
    setFilterOpen(false);
    setChatOpen(false);
    setSettingsOpen(true);
  }, []);
  const closeSettings = useCallback(() => setSettingsOpen(false), []);
  const openFilters = useCallback(() => {
    setMenuOpen(false);
    setSettingsOpen(false);
    setChatOpen(false);
    setFilterOpen(true);
  }, []);
  const closeFilters = useCallback(() => setFilterOpen(false), []);
  const closeMenu = useCallback(() => setMenuOpen(false), []);
  const toggleMenu = useCallback(() => {
    setSettingsOpen(false);
    setFilterOpen(false);
    setChatOpen(false);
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
    setVenueCamera('overview');
    setMode('venue');
  }, []);
  const enterVenueWalking = useCallback(() => {
    setMenuOpen(false);
    setSelectedPin(null);
    setArenaChrome(true);
    setVenueCamera('firstPerson');
    setMode('venue');
  }, []);
  const openSeatFinder = useCallback(() => {
    setMenuOpen(false);
    setSelectedPin(null);
    setArenaChrome(true);
    setVenueCamera('overview');
    setMode('venue');
    setSeatFinderOpen(true);
    setChatOpen(false);
  }, []);
  const openChat = useCallback(() => {
    setMenuOpen(false);
    setSettingsOpen(false);
    setFilterOpen(false);
    setChatOpen(true);
  }, []);
  const openLiveStatus = useCallback(() => {
    setMenuOpen(false);
    setSettingsOpen(false);
    setFilterOpen(false);
    setChatOpen(false);
    setLiveStatusOpen(true);
  }, []);
  const closeChat = useCallback(() => setChatOpen(false), []);
  const toggleView = useCallback(() => {
    setMenuOpen(false);
    if (mode === 'venue') {
      setVenueCamera((current) => (current === 'firstPerson' ? 'overview' : 'firstPerson'));
      return;
    }
    if (mode === 'walk') {
      setMode('map');
      return;
    }
    if (arenaChrome) {
      setSelectedPin(null);
      setVenueCamera('overview');
      setMode('venue');
      return;
    }
    if (cityEngine === 'cesium') return;
    setMode('walk');
  }, [arenaChrome, cityEngine, mode]);
  const selectCityEngine = useCallback((engine: CityEngine) => {
    writeCityEngine(engine);
    setCityEngine(engine);
    if (engine === 'cesium') setMode((current) => (current === 'walk' ? 'map' : current));
  }, []);
  const closePin = useCallback(() => setSelectedPin(null), []);
  const closeMedia = useCallback(() => setSelectedMedia(null), []);
  const clearRoute = useCallback(() => {
    routeAbortRef.current?.abort();
    routeAbortRef.current = null;
    clickAbortRef.current?.abort();
    clickAbortRef.current = null;
    setRoute(null);
    setRouteStatus('idle');
    setNavPhase('idle');
    setClickRoute(null);
  }, []);
  const startNavigation = useCallback(() => {
    if (!liveRoute) return;
    spawnLockedRef.current = true;
    setMenuOpen(false);
    setSelectedPin(null);
    clickAbortRef.current?.abort();
    setClickRoute(null);
    setVenueCamera('firstPerson');
    setMode((current) => (current === 'walk' ? 'map' : current));
    setNavPhase('following');
  }, [liveRoute]);
  const arriveAtRouteEnd = useCallback(() => {
    const current = liveRoute;
    if (current && current.coordinates.length > 0) {
      const last = current.coordinates[current.coordinates.length - 1];
      const y =
        current.worldYCm && current.worldYCm.length === current.coordinates.length
          ? current.worldYCm[current.worldYCm.length - 1]
          : current.destWorldY;
      setPlayerPose((prev) => {
        spawnLockedRef.current = true;
        return {
          lon: last[0],
          lat: last[1],
          bearing: prev.bearing,
          worldY: Number.isFinite(y) ? Number(y) : prev.worldY,
        };
      });
    }
    setNavPhase('arrived');
  }, [liveRoute]);
  const { remainingSeconds, remainingMeters } = useRouteFollow({
    route: liveRoute,
    running: navPhase === 'following',
    entrance,
    onPose: onPlayerPoseChange,
    onEnterVenue: enterVenueWalking,
    onArrive: arriveAtRouteEnd,
  });
  useRouteFollow({
    route: clickRoute,
    running: Boolean(clickRoute) && navPhase !== 'following',
    entrance,
    onPose: onPlayerPoseChange,
    onEnterVenue: () => undefined,
    onArrive: () => setClickRoute(null),
  });
  const onLook = useCallback((bearing: number) => {
    setPlayerPose((prev) => ({ ...prev, bearing }));
  }, []);
  const onPickGround = useCallback(
    async (hit: { x: number; y: number; z: number }) => {
      if (navPhase === 'following') return;
      const nonce = ++clickNonceRef.current;
      clickAbortRef.current?.abort();
      const ac = new AbortController();
      clickAbortRef.current = ac;
      const path = await planIndoorClickWalk(playerPoseRef.current, hit, {
        gateModel,
      });
      if (nonce !== clickNonceRef.current || ac.signal.aborted) return;
      if (!path) return;
      setClickRoute(path);
    },
    [gateModel, navPhase],
  );
  const planToDest = useCallback(
    async (dest: PlanDest, model: GateGraphModel = gateModel) => {
      lastPlanDestRef.current = dest;
      routeAbortRef.current?.abort();
      const ac = new AbortController();
      routeAbortRef.current = ac;
      setRouteStatus('loading');
      setRoute(null);
      setClickRoute(null);
      setNavPhase('idle');
      setSelectedPin(null);
      const indoorVenue = dest.indoorVenue === true && pinIsIndoorVenue(dest, entrance);
      setArenaChrome(indoorVenue);
      const origin = playerPoseRef.current;
      const originWorldY = origin.worldY ?? entrance.worldY;
      const path = await planWalkingRoute({
        origin: { lon: origin.lon, lat: origin.lat },
        dest: { ...dest, indoorVenue },
        entrance,
        mapboxToken: env.mapboxToken,
        gateUrl: env.gateWayfindingApiUrl,
        gateApiKey: env.gateWayfindingApiKey,
        accessibleRoute: dest.accessibleRoute,
        avoidance: dest.avoidance,
        originWorldY,
        gateModel: model,
        signal: ac.signal,
      });
      if (ac.signal.aborted) return;
      if (!path) {
        setRoute(null);
        setRouteStatus('error');
        return;
      }
      const planned: WalkingRoute = {
        ...path,
        pinId: dest.id,
        indoorVenue,
        originWorldY,
        destWorldY: dest.worldY,
      };
      const gateHeights =
        gateZ &&
        Boolean(planned.worldYCm) &&
        planned.worldYCm!.length === planned.coordinates.length;
      const draped = indoorVenue && !gateHeights ? await drapeWalkingRoute(planned) : { ...planned, usesGateZ: gateHeights };
      if (ac.signal.aborted) return;
      setRoute(draped);
      setRouteStatus('idle');
    },
    [env.gateWayfindingApiKey, env.gateWayfindingApiUrl, env.mapboxToken, entrance, gateZ, gateModel],
  );
  const onGateModelChange = useCallback(
    (model: GateGraphModel) => {
      setGateModel(model);
      const dest = lastPlanDestRef.current;
      if (dest) void planToDest(dest, model);
    },
    [planToDest],
  );
  const goToSeat = useCallback(
    (seatId: string, accessible: boolean, avoidance: RouteAvoidancePreferences = NO_ROUTE_AVOIDANCE) => {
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
        avoidance,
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
        venueCamera={venueCamera}
        outdoorWalk={cityEngine === 'mapbox'}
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
          cityEngine={cityEngine}
          pins={visiblePins}
          onSelectPin={setSelectedPin}
          mapEnabled={Boolean(env.mapboxToken)}
          route={liveRoute}
          playerPose={playerPose}
          onPlayerPoseChange={onPlayerPoseChange}
          onOpenVenue={selectVenue}
          onChooseMapPoint={onChooseMapPoint}
          routePicking={navPhase !== 'following'}
          navigating={navPhase === 'following'}
          cameraMode={venueCamera}
          initialSeatId={deepLinkSeat}
          seatFinderOpen={seatFinderOpen}
          onSeatFinderOpenChange={setSeatFinderOpen}
          onGoToSeat={goToSeat}
          onLook={onLook}
          onPickGround={onPickGround}
          gateGraph={gateGraph}
        />
      </main>
      {gateDebug ? (
        <GateDebugPanel
          playerPose={playerPose}
          route={overlayRoute}
          calib={gateCalib}
          onCalibChange={setGateCalib}
          model={gateModel}
          onModelChange={onGateModelChange}
          showGraph={showGateGraph}
          onShowGraphChange={setShowGateGraph}
        />
      ) : null}
      {!selectedPin && !mediaPin && !menuOpen && !settingsOpen && !filterOpen && !shareBundle && !seatFinderOpen && !chatOpen && !liveStatusOpen ? (
        <RouteBar
          route={liveRoute}
          status={routeStatus}
          navigating={navPhase === 'following'}
          arrived={navPhase === 'arrived'}
          remainingSeconds={navPhase === 'following' ? remainingSeconds : liveRoute?.durationSeconds ?? 0}
          remainingMeters={navPhase === 'following' ? remainingMeters : liveRoute?.distanceMeters ?? 0}
          onStart={startNavigation}
          onClear={clearRoute}
        />
      ) : null}
      <SettingsDialog
        open={settingsOpen}
        cityEngine={cityEngine}
        onCityEngineChange={selectCityEngine}
        onClose={closeSettings}
      />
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
        onOpenChat={openChat}
        onOpenLiveStatus={openLiveStatus}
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
      <GuideChatOverlay
        open={chatOpen}
        apiUrl={env.aiAgentApiUrl}
        latitude={playerPose.lat}
        longitude={playerPose.lon}
        onClose={closeChat}
      />
      <LiveVenueStatusDialog open={liveStatusOpen} onClose={() => setLiveStatusOpen(false)} />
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
