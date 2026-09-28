import { useEffect, useId, useRef } from 'react';
import { useTranslation } from 'react-i18next';

import type { StageMode } from '../map/ModeStage';
import type { CmsEventListItem } from '../../services/cmsCatalog';

type ControlsMenuProps = {
  id: string;
  open: boolean;
  catalog: CmsEventListItem[];
  selectedEventId: string | null;
  eventLabel: (item: CmsEventListItem) => string;
  mode: StageMode;
  onSelectEvent: (id: string | null) => void;
  onSelectMap: () => void;
  onSelectVenue: () => void;
  onOpenSeatFinder: () => void;
  onOpenChat: () => void;
  onOpenLiveStatus: () => void;
  onOpenFilters: () => void;
  onOpenSettings: () => void;
  onClose: () => void;
};

export function ControlsMenu({
  id,
  open,
  catalog,
  selectedEventId,
  eventLabel,
  mode,
  onSelectEvent,
  onSelectMap,
  onSelectVenue,
  onOpenSeatFinder,
  onOpenChat,
  onOpenLiveStatus,
  onOpenFilters,
  onOpenSettings,
  onClose,
}: ControlsMenuProps) {
  const { t } = useTranslation();
  const dialogRef = useRef<HTMLDivElement>(null);
  const closeRef = useRef<HTMLButtonElement>(null);
  const titleId = useId();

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

  return (
    <div className="controls-menu-backdrop">
      <button
        type="button"
        className="controls-menu-backdrop__dismiss"
        aria-label={t('controls.closeControls')}
        onClick={onClose}
      />
      <div
        ref={dialogRef}
        id={id}
        className="controls-menu"
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
      >
        <div className="controls-menu__header">
          <h2 id={titleId}>{t('controls.quickActions')}</h2>
          <button
            ref={closeRef}
            type="button"
            className="icon-button"
            aria-label={t('controls.closeControls')}
            onClick={onClose}
          >
            ×
          </button>
        </div>
        {catalog.length > 0 ? (
          <label className="controls-menu__field">
            <span>{t('cms.event')}</span>
            <select
              className="settings-select"
              value={selectedEventId ?? ''}
              onChange={(event) => onSelectEvent(event.target.value || null)}
            >
              {catalog.map((item) => (
                <option key={item.id} value={item.id}>
                  {eventLabel(item)}
                </option>
              ))}
            </select>
          </label>
        ) : null}
        <div className="controls-menu__actions" role="group" aria-label={t('app.modes')}>
          <button
            type="button"
            className="text-button text-button--on-light"
            aria-pressed={mode === 'map'}
            onClick={onSelectMap}
          >
            {t('app.modeMap')}
          </button>
          <button
            type="button"
            className="text-button text-button--on-light"
            aria-pressed={mode === 'venue'}
            onClick={onSelectVenue}
          >
            {t('app.modeVenue')}
          </button>
          <button type="button" className="text-button text-button--on-light" onClick={onOpenSeatFinder}>
            {t('seat.findMySeat')}
          </button>
          <button type="button" className="text-button text-button--on-light" onClick={onOpenChat}>
            {t('avatar.openChatWithGuide')}
          </button>
          <button type="button" className="text-button text-button--on-light" onClick={onOpenLiveStatus}>
            {t('cctv.open')}
          </button>
          <button type="button" className="text-button text-button--on-light" onClick={onOpenFilters}>
            {t('filters.open')}
          </button>
          <button type="button" className="text-button text-button--on-light" onClick={onOpenSettings}>
            {t('app.settings')}
          </button>
        </div>
      </div>
    </div>
  );
}
