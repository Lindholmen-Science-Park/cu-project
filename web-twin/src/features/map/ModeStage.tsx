import { useEffect, useRef, useState } from 'react';

import type { CmsPin } from '../../services/cmsRows';
import { MapView } from '../map/MapView';
import type { MapCameraId } from '../map/mapCameras';
import type { PlayerPose, WalkingRoute } from '../navigation/routeTypes';
import { VenueView } from '../venue/VenueView';

const VENUE_BLEND_DELAY_MS = 880;
const VENUE_FADE_MS = 720;
const TAKEOFF_DELAY_MS = 420;

function prefersReducedMotion(): boolean {
  return typeof window !== 'undefined' && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
}

export type StageMode = 'map' | 'venue' | 'walk';

type ModeStageProps = {
  mode: StageMode;
  pins: CmsPin[];
  onSelectPin: (pin: CmsPin) => void;
  mapEnabled: boolean;
  route?: WalkingRoute | null;
  playerPose: PlayerPose;
  onPlayerPoseChange?: (pose: PlayerPose) => void;
  onOpenVenue?: () => void;
  onChooseMapPoint?: (point: { lon: number; lat: number }) => void;
  routePicking?: boolean;
  navigating?: boolean;
  initialSeatId?: string | null;
  seatFinderOpen?: boolean;
  onSeatFinderOpenChange?: (open: boolean) => void;
  onGoToSeat?: (seatId: string, accessible: boolean) => void;
};

function cameraForMode(mode: StageMode): MapCameraId {
  if (mode === 'venue') return 'approach';
  if (mode === 'walk') return 'walk';
  return 'city';
}

export function ModeStage({
  mode,
  pins,
  onSelectPin,
  mapEnabled,
  route = null,
  playerPose,
  onPlayerPoseChange,
  onOpenVenue,
  onChooseMapPoint,
  routePicking = true,
  navigating = false,
  initialSeatId = null,
  seatFinderOpen = false,
  onSeatFinderOpenChange,
  onGoToSeat,
}: ModeStageProps) {
  const [mapCamera, setMapCamera] = useState<MapCameraId>(cameraForMode(mode));
  const [venueMounted, setVenueMounted] = useState(mode === 'venue');
  const [venueVisible, setVenueVisible] = useState(mode === 'venue');
  const timersRef = useRef<number[]>([]);
  const venueMountedRef = useRef(venueMounted);
  venueMountedRef.current = venueMounted;

  useEffect(() => {
    timersRef.current.forEach((id) => window.clearTimeout(id));
    timersRef.current = [];
    const reduced = prefersReducedMotion();

    const later = (fn: () => void, ms: number) => {
      const id = window.setTimeout(fn, ms);
      timersRef.current.push(id);
    };

    if (mode === 'venue') {
      setVenueMounted(true);
      setMapCamera('approach');
      if (reduced || !mapEnabled) {
        setVenueVisible(true);
        return undefined;
      }
      later(() => setVenueVisible(true), VENUE_BLEND_DELAY_MS);
      return () => {
        timersRef.current.forEach((id) => window.clearTimeout(id));
        timersRef.current = [];
      };
    }

    const nextCamera: MapCameraId = mode === 'walk' ? 'walk' : 'city';
    setVenueVisible(false);
    if (reduced || !mapEnabled) {
      setVenueMounted(false);
      setMapCamera(nextCamera);
      return undefined;
    }
    const cameraDelay = venueMountedRef.current ? TAKEOFF_DELAY_MS : 0;
    if (cameraDelay === 0) setMapCamera(nextCamera);
    else later(() => setMapCamera(nextCamera), cameraDelay);
    later(() => setVenueMounted(false), VENUE_FADE_MS);
    return () => {
      timersRef.current.forEach((id) => window.clearTimeout(id));
      timersRef.current = [];
    };
  }, [mode, mapEnabled]);

  if (!mapEnabled) {
    return mode === 'venue' ? (
      <VenueView
        pins={pins}
        onSelectPin={onSelectPin}
        route={route}
        playerPose={playerPose}
        navigating={navigating}
        initialSeatId={initialSeatId}
        finderOpen={seatFinderOpen}
        onFinderOpenChange={onSeatFinderOpenChange}
        onGoToSeat={onGoToSeat}
      />
    ) : (
      <MapView
        pins={pins}
        onSelectPin={onSelectPin}
        camera={mode === 'walk' ? 'walk' : 'city'}
        route={route}
        playerPose={playerPose}
        onPlayerPoseChange={onPlayerPoseChange}
        onOpenVenue={onOpenVenue}
        onChooseMapPoint={onChooseMapPoint}
        routePicking={routePicking}
        showRoute
      />
    );
  }

  const mapInteractive = mode !== 'venue' && !venueVisible;
  const showMapPins = mode !== 'venue' && !venueVisible;

  return (
    <div
      className={`mode-stage${venueVisible ? ' mode-stage--venue' : ''}`}
      aria-busy={mode === 'venue' ? !venueVisible : venueMounted}
    >
      <div
        className={`mode-stage__map${venueVisible ? ' mode-stage__map--under' : ''}`}
        aria-hidden={venueVisible || undefined}
        {...(venueVisible ? { inert: '' } : {})}
      >
        <MapView
          pins={pins}
          onSelectPin={onSelectPin}
          camera={mapCamera}
          interactive={mapInteractive}
          showPins={showMapPins}
          route={route}
          playerPose={playerPose}
          onPlayerPoseChange={onPlayerPoseChange}
          onOpenVenue={onOpenVenue}
          onChooseMapPoint={onChooseMapPoint}
          routePicking={routePicking}
          showRoute={mapInteractive}
        />
      </div>
      {venueMounted ? (
        <div className={`mode-stage__venue${venueVisible ? ' is-visible' : ''}`} aria-hidden={!venueVisible || undefined}>
          <VenueView
            pins={pins}
            onSelectPin={onSelectPin}
            route={route}
            playerPose={playerPose}
            navigating={navigating}
            initialSeatId={initialSeatId}
            finderOpen={seatFinderOpen}
            onFinderOpenChange={onSeatFinderOpenChange}
            onGoToSeat={onGoToSeat}
          />
        </div>
      ) : null}
    </div>
  );
}
