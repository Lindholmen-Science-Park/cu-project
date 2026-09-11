import { useMemo, useRef, type KeyboardEvent } from 'react';
import { useTranslation } from 'react-i18next';

import type { CmsPin } from '../../services/cmsRows';
import { lonLatToUsdXz } from '../../services/worldToWgs84';
import type { PlayerPose, WalkingRoute } from '../navigation/routeTypes';
import { walkingRouteWorldMeters } from './seats/bowlRoute';
import { useSeatBowl } from './seats/useSeatBowl';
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
  statusText: string;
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
  statusText,
}: SeatBowlCanvasProps) {
  const { t } = useTranslation();
  const hostRef = useRef<HTMLDivElement>(null);
  const playerWorld = useMemo<SeatWorldM>(() => {
    const xz = lonLatToUsdXz(playerPose.lon, playerPose.lat);
    const y = Number.isFinite(playerPose.worldY) ? Number(playerPose.worldY) * 0.01 : SEAT_BOUNDS.minY;
    return { x: xz.x * 0.01, y, z: xz.z * 0.01 };
  }, [playerPose.lat, playerPose.lon, playerPose.worldY]);
  const routeWorld = useMemo(() => {
    if (!route?.indoorVenue) return [];
    return walkingRouteWorldMeters(route, getSeatRecord(selectedSeatId));
  }, [route, selectedSeatId]);
  const followPose = following ? { ...playerWorld, bearing: playerPose.bearing } : null;

  const { zoomIn, zoomOut } = useSeatBowl(hostRef, {
    selectedSeatId,
    flyNonce,
    pins,
    routePinId,
    routeWorld,
    following,
    followPose,
    playerWorld,
    playerBearing: playerPose.bearing,
    onPickSeat,
    onPickPin: onSelectPin,
  });

  const onKeyDown = (event: KeyboardEvent<HTMLDivElement>) => {
    if (following) return;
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
        className="venue-stage__viewport seat-bowl"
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
      <div className="venue-zoom">
        <button
          type="button"
          className="icon-button venue-zoom__btn"
          onClick={zoomIn}
          disabled={following}
          aria-label={t('venue.zoomIn')}
        >
          <span aria-hidden="true">+</span>
        </button>
        <button
          type="button"
          className="icon-button venue-zoom__btn"
          onClick={zoomOut}
          disabled={following}
          aria-label={t('venue.zoomOut')}
        >
          <span aria-hidden="true">−</span>
        </button>
      </div>
    </div>
  );
}
