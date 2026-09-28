import { useEffect, useId, useMemo, useState } from 'react';
import { useTranslation } from 'react-i18next';

import { fetchCctvSnapshot, fetchFrolundaGameContext, fetchVenueForecast, type CctvSnapshot, type FrolundaGameContext, type VenueForecast } from '../../services/cctvEvents';

type Props = { open: boolean; onClose: () => void };
type LoadState = 'loading' | 'ready' | 'error';
type ViewMode = 'live' | 'forecast';

export function LiveVenueStatusDialog({ open, onClose }: Props) {
  const { t, i18n } = useTranslation();
  const titleId = useId();
  const [state, setState] = useState<LoadState>('loading');
  const [mode, setMode] = useState<ViewMode>('live');
  const [snapshot, setSnapshot] = useState<CctvSnapshot | null>(null);
  const [gameContext, setGameContext] = useState<FrolundaGameContext>({ games: [], isToday: false });
  const [forecast, setForecast] = useState<VenueForecast | null>(null);
  const [now, setNow] = useState(Date.now());

  useEffect(() => {
    if (!open) return undefined;
    let controller: AbortController | null = null;
    const load = async () => {
      controller?.abort();
      controller = new AbortController();
      try {
        const next = await fetchCctvSnapshot(controller.signal);
        setSnapshot(next);
        setState('ready');
        setNow(Date.now());
      } catch (error) {
        if (!(error instanceof DOMException && error.name === 'AbortError')) setState('error');
      }
    };
    setState(snapshot ? 'ready' : 'loading');
    void load();
    void fetchFrolundaGameContext().then(setGameContext).catch(() => setGameContext({ games: [], isToday: false }));
    void fetchVenueForecast().then(setForecast).catch(() => setForecast(null));
    const poll = window.setInterval(load, 30_000);
    const tick = window.setInterval(() => setNow(Date.now()), 1_000);
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') onClose();
    };
    document.addEventListener('keydown', onKeyDown);
    return () => {
      controller?.abort();
      window.clearInterval(poll);
      window.clearInterval(tick);
      document.removeEventListener('keydown', onKeyDown);
    };
  }, [open, onClose]);

  const totals = useMemo(
    () =>
      snapshot?.cameras.reduce(
        (sum, camera) => ({
          people: sum.people + camera.people,
          vehicles: sum.vehicles + camera.vehicles,
          bags: sum.bags + camera.bags,
        }),
        { people: 0, vehicles: 0, bags: 0 },
      ) ?? { people: 0, vehicles: 0, bags: 0 },
    [snapshot],
  );

  if (!open) return null;
  const ageSeconds = snapshot?.receivedAtMs ? Math.max(0, Math.round((now - snapshot.receivedAtMs) / 1000)) : null;
  const formatter = new Intl.DateTimeFormat(i18n.language, { hour: '2-digit', minute: '2-digit', second: '2-digit' });

  return (
    <div className="live-status-backdrop" role="presentation" onMouseDown={(event) => event.target === event.currentTarget && onClose()}>
      <section className="live-status-card" role="dialog" aria-modal="true" aria-labelledby={titleId}>
        <header className="live-status-card__header">
          <div>
            <p className="live-status-card__eyebrow">{t(mode === 'live' ? 'cctv.live' : 'cctv.forecast')}</p>
            <h2 id={titleId}>{t(mode === 'live' ? 'cctv.title' : 'cctv.forecastTitle')}</h2>
          </div>
          <button type="button" className="icon-button" aria-label={t('cctv.close')} onClick={onClose}>×</button>
        </header>

        <div className="live-status-toggle" role="tablist" aria-label={t('cctv.viewMode')}>
          <button type="button" role="tab" aria-selected={mode === 'live'} onClick={() => setMode('live')}>{t('cctv.live')}</button>
          <button type="button" role="tab" aria-selected={mode === 'forecast'} onClick={() => setMode('forecast')}>{t('cctv.forecast')}</button>
        </div>

        {mode === 'live' && state === 'loading' ? <p role="status">{t('cctv.loading')}</p> : null}
        {mode === 'live' && state === 'error' ? <p role="alert">{t('cctv.error')}</p> : null}
        {mode === 'live' && snapshot ? (
          <>
            <p className="live-status-card__updated">
              {ageSeconds !== null && ageSeconds <= 60
                ? t('cctv.updatedAgo', { count: ageSeconds })
                : t('cctv.updatedAt', { time: formatter.format(snapshot.receivedAtMs) })}
            </p>
            <div className="live-status-summary">
              <div><strong>{totals.people}</strong><span>{t('cctv.peopleObserved')}</span></div>
              <div><strong>{totals.vehicles}</strong><span>{t('cctv.vehiclesObserved')}</span></div>
              <div><strong>{snapshot.cameras.length}</strong><span>{t('cctv.camerasReporting')}</span></div>
            </div>
            <p className="live-status-card__note">{t('cctv.observationNote')}</p>
            {gameContext.games.map((game) => (
              <article className="live-status-game" key={game.id}>
                <strong>{t(gameContext.isToday ? 'cctv.gameToday' : 'cctv.nextGame', { competition: game.competition })}</strong>
                <span>{game.homeTeam} – {game.awayTeam}</span>
                <span>{new Intl.DateTimeFormat(i18n.language, { dateStyle: 'medium', timeStyle: 'short', timeZone: 'Europe/Stockholm' }).format(new Date(game.startsAt))} · {game.venue}</span>
              </article>
            ))}
            <div className="live-status-cameras">
              {snapshot.cameras.map((camera) => (
                <article className="live-status-camera" key={camera.serial}>
                  <div className="live-status-camera__title">
                    <h3>{t('cctv.camera', { serial: camera.serial.slice(-4) })}</h3>
                    <span>{camera.countSource === 'occupancy' ? t('cctv.occupancy') : t('cctv.tracker')}</span>
                  </div>
                  <dl>
                    <div><dt>{t('cctv.people')}</dt><dd>{camera.people}</dd></div>
                    <div><dt>{t('cctv.vehicles')}</dt><dd>{camera.vehicles}</dd></div>
                    {camera.bags > 0 ? <div><dt>{t('cctv.bags')}</dt><dd>{camera.bags}</dd></div> : null}
                    <div><dt>{t('cctv.sound')}</dt><dd>{camera.leq === null ? '–' : `${Math.round(camera.leq)} dB`}</dd></div>
                  </dl>
                </article>
              ))}
            </div>
          </>
        ) : null}
        {mode === 'forecast' ? (
          <div className="live-status-forecast" role="tabpanel">
            {forecast?.game ? (
              <article className="live-status-game">
                <strong>{t('cctv.nextGame', { competition: forecast.game.competition })}</strong>
                <span>{forecast.game.homeTeam} – {forecast.game.awayTeam}</span>
                <span>{new Intl.DateTimeFormat(i18n.language, { dateStyle: 'medium', timeStyle: 'short', timeZone: 'Europe/Stockholm' }).format(new Date(forecast.game.startsAt))} · {forecast.game.venue}</span>
              </article>
            ) : null}
            {forecast?.status === 'ready' ? (
              <p>{t('cctv.forecastReady')}</p>
            ) : (
              <div className="live-status-forecast__empty">
                <strong>{t('cctv.forecastUnavailable')}</strong>
                <p>{t('cctv.forecastNeedsHistory')}</p>
              </div>
            )}
            <p className="live-status-card__note">{t('cctv.forecastSeparation')}</p>
          </div>
        ) : null}
      </section>
    </div>
  );
}
