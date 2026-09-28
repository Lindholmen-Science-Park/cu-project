import { useEffect, useId, useMemo, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';

import {
  type SeatMobility,
  type SeatQuery,
  hierarchyHasSeat,
  rowsForSection,
  seatIdFromQuery,
  seatsForRow,
  sectionsFor,
} from './seats/seatHierarchy';
import { getSeatRecordForQuery } from './seats/seatsLookup';
import { NO_ROUTE_AVOIDANCE, type RouteAvoidancePreferences } from '../../services/gateRouteAvoidance';

type SeatFindSheetProps = {
  open: boolean;
  initialQuery: SeatQuery | null;
  initialMobility: SeatMobility;
  onClose: () => void;
  onShowSeat: (query: SeatQuery, mobility: SeatMobility, avoidance: RouteAvoidancePreferences) => void;
};

export function SeatFindSheet({
  open,
  initialQuery,
  initialMobility,
  onClose,
  onShowSeat,
}: SeatFindSheetProps) {
  const { t } = useTranslation();
  const dialogRef = useRef<HTMLDivElement>(null);
  const closeRef = useRef<HTMLButtonElement>(null);
  const titleId = useId();
  const hintId = useId();
  const errorId = useId();
  const [mobility, setMobility] = useState<SeatMobility>(initialMobility);
  const [section, setSection] = useState(initialQuery?.section ?? '');
  const [row, setRow] = useState(initialQuery?.row ?? '');
  const [seat, setSeat] = useState(initialQuery?.seat ?? '');
  const [missing, setMissing] = useState(false);
  const [avoidance, setAvoidance] = useState<RouteAvoidancePreferences>(NO_ROUTE_AVOIDANCE);

  useEffect(() => {
    if (!open) return;
    setMobility(initialMobility);
    setSection(initialQuery?.section ?? '');
    setRow(initialQuery?.row ?? '');
    setSeat(initialQuery?.seat ?? '');
    setMissing(false);
    setAvoidance(NO_ROUTE_AVOIDANCE);
  }, [open, initialMobility, initialQuery]);

  const sectionList = sectionsFor(mobility);
  const rowList = useMemo(() => rowsForSection(mobility, section), [mobility, section]);
  const seatList = useMemo(() => seatsForRow(mobility, section, row), [mobility, section, row]);

  useEffect(() => {
    if (section && !sectionList.includes(section)) {
      setSection('');
      setRow('');
      setSeat('');
    }
  }, [section, sectionList]);

  useEffect(() => {
    if (row && !rowList.includes(row)) {
      setRow('');
      setSeat('');
    }
  }, [row, rowList]);

  useEffect(() => {
    if (seat && !seatList.includes(seat)) setSeat('');
  }, [seat, seatList]);

  useEffect(() => {
    if (!open) return undefined;
    const previouslyFocused = document.activeElement as HTMLElement | null;
    closeRef.current?.focus();
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') {
        event.preventDefault();
        onClose();
        return;
      }
      if (event.key !== 'Tab' || !dialogRef.current) return;
      const focusable = dialogRef.current.querySelectorAll<HTMLElement>(
        'button, [href], input, select, textarea, [tabindex]:not([tabindex="-1"])',
      );
      if (focusable.length === 0) return;
      const first = focusable[0];
      const last = focusable[focusable.length - 1];
      if (event.shiftKey && document.activeElement === first) {
        event.preventDefault();
        last.focus();
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault();
        first.focus();
      }
    };
    document.addEventListener('keydown', onKeyDown);
    return () => {
      document.removeEventListener('keydown', onKeyDown);
      previouslyFocused?.focus();
    };
  }, [open, onClose]);

  if (!open) return null;

  const query: SeatQuery = { section, row, seat };
  const complete = Boolean(section && row && seat);
  const describedBy = missing ? `${hintId} ${errorId}` : hintId;

  const submit = () => {
    if (!complete) return;
    if (!hierarchyHasSeat(mobility, query) || !getSeatRecordForQuery(query)) {
      setMissing(true);
      return;
    }
    setMissing(false);
    onShowSeat(query, mobility, avoidance);
  };

  return (
    <div className="settings-backdrop">
      <button type="button" className="settings-backdrop__dismiss" aria-label={t('seat.closeSeatRoute')} onClick={onClose} />
      <div
        ref={dialogRef}
        className="settings-dialog"
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
      >
        <div className="settings-dialog__header">
          <h2 id={titleId}>{t('seat.findMySeat')}</h2>
          <button
            ref={closeRef}
            type="button"
            className="icon-button"
            aria-label={t('seat.closeSeatRoute')}
            onClick={onClose}
          >
            <span aria-hidden="true">×</span>
          </button>
        </div>
        <div className="settings-dialog__body seat-find">
          <p id={hintId} className="sr-only">
            {t('seat.section')}. {t('seat.row')}. {t('seat.seatLabel')}.
          </p>
          <div className="seat-find__modes" role="group" aria-label={t('seat.navViewMode')}>
            <button
              type="button"
              className="text-button text-button--on-light"
              aria-pressed={mobility === 'walking'}
              onClick={() => setMobility('walking')}
            >
              {t('seat.byFoot')}
            </button>
            <button
              type="button"
              className="text-button text-button--on-light"
              aria-pressed={mobility === 'wheelchair'}
              onClick={() => setMobility('wheelchair')}
            >
              {t('seat.wheelchair')}
            </button>
          </div>
          <fieldset className="seat-find__avoidance">
            <legend>{t('seat.routePreferences')}</legend>
            <label>
              <input
                type="checkbox"
                checked={avoidance.sound}
                onChange={(event) => setAvoidance((current) => ({ ...current, sound: event.target.checked }))}
              />
              <span>{t('seat.avoidLoudAreas')}</span>
            </label>
            <label>
              <input
                type="checkbox"
                checked={avoidance.crowd}
                onChange={(event) => setAvoidance((current) => ({ ...current, crowd: event.target.checked }))}
              />
              <span>{t('seat.avoidCrowdedAreas')}</span>
            </label>
          </fieldset>
          <label className="controls-menu__field">
            <span>{t('seat.section')}</span>
            <select
              className="settings-select"
              value={section}
              aria-describedby={describedBy}
              onChange={(event) => {
                setSection(event.target.value);
                setRow('');
                setSeat('');
                setMissing(false);
              }}
            >
              <option value="">{t('seat.sectionSelectPlaceholder')}</option>
              {sectionList.map((item) => (
                <option key={item} value={item}>
                  {item}
                </option>
              ))}
            </select>
          </label>
          <label className="controls-menu__field">
            <span>{t('seat.row')}</span>
            <select
              className="settings-select"
              value={row}
              disabled={rowList.length === 0}
              aria-describedby={describedBy}
              onChange={(event) => {
                setRow(event.target.value);
                setSeat('');
                setMissing(false);
              }}
            >
              <option value="">{t('seat.rowSelectPlaceholder')}</option>
              {rowList.map((item) => (
                <option key={item} value={item}>
                  {item}
                </option>
              ))}
            </select>
          </label>
          <label className="controls-menu__field">
            <span>{t('seat.seatLabel')}</span>
            <select
              className="settings-select"
              value={seat}
              disabled={seatList.length === 0}
              aria-describedby={describedBy}
              onChange={(event) => {
                setSeat(event.target.value);
                setMissing(false);
              }}
            >
              <option value="">{t('seat.seatSelectPlaceholder')}</option>
              {seatList.map((item) => (
                <option key={item} value={item}>
                  {item}
                </option>
              ))}
            </select>
          </label>
          {missing ? (
            <p id={errorId} className="seat-find__error" role="alert">
              {t('seat.doesNotExist', { id: seatIdFromQuery(query) })}
            </p>
          ) : (
            <span id={errorId} className="sr-only" />
          )}
          <button
            type="button"
            className="text-button text-button--on-light"
            disabled={!complete}
            onClick={submit}
          >
            {t('seat.findMySeat')}
          </button>
        </div>
      </div>
    </div>
  );
}
