import { useEffect, useId, useRef } from 'react';
import { useTranslation } from 'react-i18next';

import {
  DEFAULT_PIN_FILTER,
  TOILET_FILTER_KEYS,
  type PinFilterState,
  type ToiletFilterKey,
} from '../../services/pinFilter';

const TOILET_FILTER_I18N: Record<ToiletFilterKey, string> = {
  unisex: 'filters.toiletUnisex',
  men: 'filters.toiletMen',
  accessible: 'filters.toiletAccessible',
  women: 'filters.toiletWomen',
  baby: 'filters.toiletBaby',
};

type FilterDialogProps = {
  open: boolean;
  filter: PinFilterState;
  visibleCount: number;
  onFilterChange: (next: PinFilterState) => void;
  onClose: () => void;
};

export function FilterDialog({ open, filter, visibleCount, onFilterChange, onClose }: FilterDialogProps) {
  const { t } = useTranslation();
  const dialogRef = useRef<HTMLDivElement>(null);
  const closeRef = useRef<HTMLButtonElement>(null);
  const titleId = useId();
  const countId = useId();
  const toiletsOn = filter.toilets || filter.toiletTypes.length > 0;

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

  const patch = (next: Partial<PinFilterState>) => onFilterChange({ ...filter, ...next });

  const toggleToilets = () => {
    if (toiletsOn) patch({ toilets: false, toiletTypes: [] });
    else patch({ toilets: true, toiletTypes: [...TOILET_FILTER_KEYS] });
  };

  const toggleToiletType = (key: ToiletFilterKey) => {
    const has = filter.toiletTypes.includes(key);
    const toiletTypes = has ? filter.toiletTypes.filter((item) => item !== key) : [...filter.toiletTypes, key];
    patch({
      toiletTypes,
      toilets: toiletTypes.length > 0 ? true : filter.toilets,
    });
  };

  return (
    <div className="settings-backdrop">
      <button
        type="button"
        className="settings-backdrop__dismiss"
        aria-label={t('filters.close')}
        onClick={onClose}
      />
      <div
        ref={dialogRef}
        className="settings-dialog settings-dialog--scroll"
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
        aria-describedby={countId}
      >
        <div className="settings-dialog__header">
          <h2 id={titleId}>{t('filters.open')}</h2>
          <button ref={closeRef} type="button" className="icon-button" onClick={onClose} aria-label={t('filters.close')}>
            <span aria-hidden="true">×</span>
          </button>
        </div>

        <div className="settings-dialog__body">
          <p id={countId} role="status">
            {t('filters.count', { count: visibleCount })}
          </p>

          <fieldset className="settings-fieldset">
            <legend className="sr-only">{t('filters.open')}</legend>
            <label className="settings-radio">
              <input type="checkbox" checked={toiletsOn} onChange={toggleToilets} />
              {t('filters.toilets')}
            </label>
            {toiletsOn ? (
              <div className="filter-subtypes">
                {TOILET_FILTER_KEYS.map((key) => (
                  <label key={key} className="settings-radio">
                    <input
                      type="checkbox"
                      checked={filter.toiletTypes.includes(key)}
                      onChange={() => toggleToiletType(key)}
                    />
                    {t(TOILET_FILTER_I18N[key])}
                  </label>
                ))}
              </div>
            ) : null}
            <label className="settings-radio">
              <input
                type="checkbox"
                checked={filter.quietAreas}
                onChange={() => patch({ quietAreas: !filter.quietAreas })}
              />
              {t('filters.quietAreas')}
            </label>
            <label className="settings-radio">
              <input
                type="checkbox"
                checked={filter.emergencyExits}
                onChange={() => patch({ emergencyExits: !filter.emergencyExits })}
              />
              {t('filters.emergencyExits')}
            </label>
            <label className="settings-radio">
              <input type="checkbox" checked={filter.kiosks} onChange={() => patch({ kiosks: !filter.kiosks })} />
              {t('filters.kiosk')}
            </label>
            <label className="settings-radio">
              <input
                type="checkbox"
                checked={filter.ticketOffice}
                onChange={() => patch({ ticketOffice: !filter.ticketOffice })}
              />
              {t('filters.ticketOffice')}
            </label>
            <label className="settings-radio">
              <input
                type="checkbox"
                checked={filter.elevators}
                onChange={() => patch({ elevators: !filter.elevators })}
              />
              {t('filters.elevator')}
            </label>
            <label className="settings-radio">
              <input
                type="checkbox"
                checked={filter.videobook}
                onChange={() => patch({ videobook: !filter.videobook })}
              />
              {t('poi.kind.videobook')}
            </label>
            <label className="settings-radio">
              <input
                type="checkbox"
                checked={filter.video360}
                onChange={() => patch({ video360: !filter.video360 })}
              />
              {t('poi.kind.video360')}
            </label>
            <label className="settings-radio">
              <input
                type="checkbox"
                checked={filter.spatialSound}
                onChange={() => patch({ spatialSound: !filter.spatialSound })}
              />
              {t('poi.kind.spatialSound')}
            </label>
          </fieldset>

          <button
            type="button"
            className="text-button text-button--on-light"
            onClick={() => onFilterChange({ ...DEFAULT_PIN_FILTER })}
          >
            {t('filters.clear')}
          </button>
        </div>
      </div>
    </div>
  );
}
