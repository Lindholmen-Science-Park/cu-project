import { useCallback, useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';

import type { CmsPin } from '../../services/cmsRows';
import type { PlayerPose, WalkingRoute } from '../navigation/routeTypes';
import type { GateGraphView } from '../../services/gateGraph';
import { SeatBowlCanvas } from './SeatBowlCanvas';
import { SeatFindSheet } from './SeatFindSheet';
import { VenueMapView } from './VenueMapView';
import type { VenueCameraMode } from './seats/useSeatBowl';
import {
  mobilityForSeat,
  parseSeatId,
  seatIdFromQuery,
  type SeatMobility,
  type SeatQuery,
} from './seats/seatHierarchy';
import { getSeatRecord } from './seats/seatsLookup';
import type { RouteAvoidancePreferences } from '../../services/gateRouteAvoidance';

type VenueSurface = 'bowl' | 'map';

export type { VenueCameraMode };

type VenueViewProps = {
  pins: CmsPin[];
  onSelectPin: (pin: CmsPin) => void;
  route?: WalkingRoute | null;
  playerPose: PlayerPose;
  navigating?: boolean;
  cameraMode?: VenueCameraMode;
  initialSeatId?: string | null;
  finderOpen?: boolean;
  onFinderOpenChange?: (open: boolean) => void;
  onGoToSeat?: (seatId: string, accessible: boolean, avoidance?: RouteAvoidancePreferences) => void;
  onLook?: (bearing: number) => void;
  onPickGround?: (hit: { x: number; y: number; z: number }) => void;
  gateGraph?: GateGraphView | null;
};

export function VenueView({
  pins,
  onSelectPin,
  route = null,
  playerPose,
  navigating = false,
  cameraMode = 'overview',
  initialSeatId = null,
  finderOpen = false,
  onFinderOpenChange,
  onGoToSeat,
  onLook,
  onPickGround,
  gateGraph = null,
}: VenueViewProps) {
  const { t } = useTranslation();
  const [surface, setSurface] = useState<VenueSurface>('bowl');
  const [sheetOpen, setSheetOpen] = useState(false);
  const [mobility, setMobility] = useState<SeatMobility>('walking');
  const [query, setQuery] = useState<SeatQuery | null>(null);
  const [selectedSeatId, setSelectedSeatId] = useState<string | null>(null);
  const [flyNonce, setFlyNonce] = useState(0);
  const [statusText, setStatusText] = useState('');

  const applySeat = useCallback(
    (next: SeatQuery, nextMobility: SeatMobility, fly: boolean) => {
      const id = seatIdFromQuery(next);
      const record = getSeatRecord(id);
      setQuery(next);
      setMobility(nextMobility);
      setSelectedSeatId(record ? id : null);
      setSurface('bowl');
      if (record) {
        setStatusText(t('seat.sectionRowSeatLabel', { section: next.section, row: next.row, seat: next.seat }));
        if (fly) setFlyNonce((n) => n + 1);
      } else {
        setStatusText(t('seat.doesNotExist', { id }));
      }
    },
    [t],
  );

  useEffect(() => {
    const parsed = parseSeatId(initialSeatId);
    if (!parsed) return;
    applySeat(parsed, mobilityForSeat(parsed), true);
  }, [applySeat, initialSeatId]);

  useEffect(() => {
    if (finderOpen) {
      setSheetOpen(true);
      setSurface('bowl');
    }
  }, [finderOpen]);

  const closeSheet = useCallback(() => {
    setSheetOpen(false);
    onFinderOpenChange?.(false);
  }, [onFinderOpenChange]);

  const destPin = route?.indoorVenue ? pins.find((pin) => pin.id === route.pinId) : undefined;

  return (
    <div className="venue-root">
      {surface === 'map' ? (
        <VenueMapView pins={pins} onSelectPin={onSelectPin} route={route} playerPose={playerPose} />
      ) : (
        <SeatBowlCanvas
          pins={pins}
          onSelectPin={onSelectPin}
          selectedSeatId={selectedSeatId}
          flyNonce={flyNonce}
          route={route}
          routePinId={destPin?.id ?? null}
          playerPose={playerPose}
          following={navigating}
          cameraMode={cameraMode}
          statusText={statusText}
          gateGraph={gateGraph}
          onLook={onLook}
          onPickGround={onPickGround}
          onPickSeat={(id) => {
            const parsed = parseSeatId(id);
            const record = getSeatRecord(id);
            if (parsed) applySeat(parsed, mobilityForSeat(parsed), false);
            else if (record) {
              setSelectedSeatId(id);
              setSurface('bowl');
              setStatusText(id);
            }
            if (record) onGoToSeat?.(id, parsed ? mobilityForSeat(parsed) === 'wheelchair' : false);
          }}
        />
      )}
      <div className={`venue-seat-actions${route ? ' venue-seat-actions--above-route' : ''}`}>
        <button
          type="button"
          className="text-button text-button--on-light venue-seat-actions__btn"
          onClick={() => {
            setSurface('bowl');
            setSheetOpen(true);
          }}
        >
          {t('seat.findMySeat')}
        </button>
        <button
          type="button"
          className="text-button text-button--on-light venue-seat-actions__btn"
          aria-pressed={surface === 'map'}
          onClick={() => setSurface((current) => (current === 'map' ? 'bowl' : 'map'))}
        >
          {t('venue.label')}
        </button>
      </div>
      <SeatFindSheet
        open={sheetOpen}
        initialQuery={query}
        initialMobility={mobility}
        onClose={closeSheet}
        onShowSeat={(next, nextMobility, avoidance) => {
          applySeat(next, nextMobility, false);
          closeSheet();
          const id = seatIdFromQuery(next);
          if (getSeatRecord(id)) onGoToSeat?.(id, nextMobility === 'wheelchair', avoidance);
        }}
      />
    </div>
  );
}
