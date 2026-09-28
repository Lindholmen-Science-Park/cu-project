import { useEffect, useId, useRef } from 'react';
import { useTranslation } from 'react-i18next';

import type { RouteUiStatus, WalkingRoute } from './routeTypes';

type RouteBarProps = {
  route: WalkingRoute | null;
  status: RouteUiStatus;
  navigating?: boolean;
  arrived?: boolean;
  remainingSeconds?: number;
  remainingMeters?: number;
  onStart?: () => void;
  onClear: () => void;
};

function etaLabel(
  t: (key: string, opts?: Record<string, unknown>) => string,
  seconds: number,
): string {
  if (seconds < 60) return t('search.toiletSecAway', { count: Math.max(1, Math.round(seconds)) });
  return t('search.toiletMinAway', { count: Math.max(1, Math.round(seconds / 60)) });
}

function routeSummary(
  t: (key: string, opts?: Record<string, unknown>) => string,
  meters: number,
  seconds: number,
): string {
  const distance = Math.max(1, Math.round(meters));
  return t('search.routeDistanceEta', { meters: distance, eta: etaLabel(t, seconds) });
}

export function RouteBar({
  route,
  status,
  navigating = false,
  arrived = false,
  remainingSeconds = 0,
  remainingMeters = 0,
  onStart,
  onClear,
}: RouteBarProps) {
  const { t } = useTranslation();
  const backRef = useRef<HTMLButtonElement>(null);
  const titleId = useId();
  const visible = status === 'loading' || status === 'error' || route != null;

  useEffect(() => {
    if (!visible) return undefined;
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key !== 'Escape') return;
      event.preventDefault();
      onClear();
    };
    document.addEventListener('keydown', onKeyDown);
    return () => {
      document.removeEventListener('keydown', onKeyDown);
    };
  }, [visible, onClear]);

  if (!visible) return null;

  const liveText =
    status === 'loading'
      ? t('search.findingDirections')
      : status === 'error'
        ? t('search.poiRouteUnreachable')
        : arrived
          ? t('search.arrived')
          : navigating
            ? routeSummary(
                t,
                remainingMeters > 0.5 ? remainingMeters : route?.distanceMeters ?? remainingMeters,
                remainingSeconds > 0.5 ? remainingSeconds : route?.durationSeconds ?? remainingSeconds,
              )
            : route
              ? routeSummary(t, route.distanceMeters, route.durationSeconds)
              : '';

  return (
    <div className="route-bar" role="region" aria-labelledby={titleId}>
      <p id={titleId} className="route-bar__status" aria-live="polite">
        {status === 'error' ? <span className="sr-only">{liveText}</span> : liveText}
      </p>
      <div className="route-bar__actions">
        {route && status === 'idle' && !navigating && !arrived && onStart ? (
          <button type="button" className="text-button text-button--on-light" onClick={onStart}>
            {t('search.directionsStartNavigation')}
          </button>
        ) : null}
        <button ref={backRef} type="button" className="text-button text-button--on-light" onClick={onClear}>
          {t('search.directionsBack')}
        </button>
      </div>
    </div>
  );
}
