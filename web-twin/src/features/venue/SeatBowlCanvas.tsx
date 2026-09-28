import { useEffect, useMemo, useRef, type KeyboardEvent } from 'react';
import { useTranslation } from 'react-i18next';

import type { CmsPin } from '../../services/cmsRows';
import { readCuUserPrefs } from '../../services/prefs';
import { lonLatToUsdXz } from '../../services/worldToWgs84';
import type { PlayerPose, WalkingRoute } from '../navigation/routeTypes';
import type { GateGraphView } from '../../services/gateGraph';
import { walkingRouteWorldMeters } from './seats/bowlRoute';
import { loadFloorHeights } from './seats/floorHeights';
import { useSeatBowl, type VenueCameraMode } from './seats/useSeatBowl';
import { SEAT_BOUNDS, getSeatRecord, type SeatWorldM } from './seats/seatsLookup';

type SeatBowlCanvasProps = {
  pins: CmsPin[];
  onSelectPin: (pin: CmsPin) => void;
  selectedSeatId: string | null;
  flyNonce: number;
  onPickSeat: (id: string) => void;
  route?: WalkingRoute | null;
  routePinId?: string | null;
  playerPose: PlayerPose;
  following?: boolean;
  cameraMode?: VenueCameraMode;
  statusText: string;
  gateGraph?: GateGraphView | null;
  onLook?: (bearing: number) => void;
  onPickGround?: (hit: SeatWorldM) => void;
};

export function SeatBowlCanvas({
  pins,
  onSelectPin,
  selectedSeatId,
  flyNonce,
  onPickSeat,
  route = null,
  routePinId = null,
  playerPose,
  following = false,
  cameraMode = 'overview',
  statusText,
  gateGraph = null,
  onLook,
  onPickGround,
}: SeatBowlCanvasProps) {
  const { t } = useTranslation();
  const hostRef = useRef<HTMLDivElement>(null);
  useEffect(() => {
    void loadFloorHeights();
  }, []);
  const playerWorld = useMemo<SeatWorldM>(() => {
    const xz = lonLatToUsdXz(playerPose.lon, playerPose.lat);
    const y = Number.isFinite(playerPose.worldY) ? Number(playerPose.worldY) * 0.01 : SEAT_BOUNDS.minY;
    return { x: xz.x * 0.01, y, z: xz.z * 0.01 };
  }, [playerPose.lat, playerPose.lon, playerPose.worldY]);
  const destWorld = useMemo<SeatWorldM | null>(() => {
    const seat = getSeatRecord(selectedSeatId);
    if (seat) return seat;
    const pin = pins.find((row) => row.id === routePinId);
    if (!pin) return null;
    return { x: pin.worldX * 0.01, y: pin.worldY * 0.01, z: pin.worldZ * 0.01 };
  }, [pins, routePinId, selectedSeatId]);
  const routeWorld = useMemo(() => {
    if (!route?.indoorVenue) return [];
    return walkingRouteWorldMeters(route, destWorld);
  }, [destWorld, route]);
  const followPose = following ? { ...playerWorld, bearing: playerPose.bearing } : null;
  const eyeCm = readCuUserPrefs().cameraHeight;
  const eyeHeightM = (Number.isFinite(eyeCm) ? eyeCm : 125) * 0.01;
  const firstPerson = cameraMode === 'firstPerson';
  const orbitLocked = following || firstPerson;

  const { zoomIn, zoomOut } = useSeatBowl(hostRef, {
    selectedSeatId,
    flyNonce,
    pins,
    routePinId,
    routeFitKey: route?.indoorVenue ? `${route.pinId}:${route.coordinates.length}` : '',
    routeWorld,
    following,
    cameraMode,
    followPose,
    playerWorld,
    playerBearing: playerPose.bearing,
    eyeHeightM,
    onPickSeat,
    onPickPin: onSelectPin,
    onPickGround,
    onLook,
    gateGraph,
  });

  const onKeyDown = (event: KeyboardEvent<HTMLDivElement>) => {
    if (orbitLocked) return;
    if (event.key === '+' || event.key === '=') {
      event.preventDefault();
      zoomIn();
    } else if (event.key === '-' || event.key === '_') {
      event.preventDefault();
      zoomOut();
    }
  };

  return (
    <div className="venue-stage venue-stage--bowl">
      <div
        className={`venue-stage__viewport seat-bowl${firstPerson ? ' seat-bowl--first-person' : ''}`}
        role="region"
        aria-label={t('seat.findMySeat')}
        tabIndex={0}
        onKeyDown={onKeyDown}
      >
        <div ref={hostRef} className="seat-bowl__canvas" />
        <p className="sr-only" aria-live="polite">
          {statusText}
        </p>
      </div>
      {firstPerson ? null : (
        <div className="venue-zoom">
          <button
            type="button"
            className="icon-button venue-zoom__btn"
            onClick={zoomIn}
            disabled={orbitLocked}
            aria-label={t('venue.zoomIn')}
          >
            <span aria-hidden="true">+</span>
          </button>
          <button
            type="button"
            className="icon-button venue-zoom__btn"
            onClick={zoomOut}
            disabled={orbitLocked}
            aria-label={t('venue.zoomOut')}
          >
            <span aria-hidden="true">−</span>
          </button>
        </div>
      )}
    </div>
  );
}
