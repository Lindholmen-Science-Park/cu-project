import { useMemo } from 'react';
import { useTranslation } from 'react-i18next';

import type { CmsPin } from '../../services/cmsRows';
import { pinDisplayTitle } from '../../services/poiLocalizedTitle';
import { indoorRouteCrumbs, poseToVenueHeadingDeg, poseToVenuePoint } from '../navigation/venueRoutePath';
import type { PlayerPose, WalkingRoute } from '../navigation/routeTypes';
import { VENUE_MAP_CONFIG } from './venueMapConfig';
import { useVenueMapViewport } from './useVenueMapViewport';
import { worldXzToMapFraction } from './worldToVenueMap';
import venueMapUrl from './assets/venue_map.svg';

type VenueMapViewProps = {
  pins: CmsPin[];
  onSelectPin: (pin: CmsPin) => void;
  route?: WalkingRoute | null;
  playerPose: PlayerPose;
};

export function VenueMapView({ pins, onSelectPin, route = null, playerPose }: VenueMapViewProps) {
  const { t } = useTranslation();
  const viewport = useVenueMapViewport();
  const pinScale = 1 / viewport.scale;
  const destPin = route?.indoorVenue ? pins.find((pin) => pin.id === route.pinId) : undefined;
  const venueRouteCrumbs = useMemo(
    () => (destPin ? indoorRouteCrumbs(route, destPin) : []),
    [destPin, route],
  );
  const playerOnMap = poseToVenuePoint(playerPose);
  const playerHeading = poseToVenueHeadingDeg(playerPose);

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
          <img className="venue-stage__map" src={venueMapUrl} alt="" draggable={false} />
          {venueRouteCrumbs.map((point, index) => (
            <div
              key={`${point.xFrac.toFixed(4)}:${point.yFrac.toFixed(4)}:${index}`}
              className={`route-crumb venue-route-crumb${
                index === venueRouteCrumbs.length - 1 ? ' route-crumb--end' : ''
              }`}
              aria-hidden="true"
              style={{
                left: `${point.xFrac * 100}%`,
                top: `${point.yFrac * 100}%`,
                transform: `translate(-50%, -50%) scale(${pinScale})`,
              }}
            />
          ))}
          {pins.map((pin) => {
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
          })}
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
