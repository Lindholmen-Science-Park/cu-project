import { useEffect, useId, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';

import { SUPPORTED_LANGUAGES } from '../../i18n';
import type { CityEngine } from '../map/cityEngine';
import { usePrefs } from './PrefsContext';
import { ExportShareDialog } from './ExportShareDialog';

type SettingsDialogProps = {
  open: boolean;
  cityEngine: CityEngine;
  onCityEngineChange: (engine: CityEngine) => void;
  onClose: () => void;
};

export function SettingsDialog({ open, cityEngine, onCityEngineChange, onClose }: SettingsDialogProps) {
  const { t } = useTranslation();
  const { prefs, setTheme, setLanguage } = usePrefs();
  const [exportOpen, setExportOpen] = useState(false);
  const dialogRef = useRef<HTMLDivElement>(null);
  const closeRef = useRef<HTMLButtonElement>(null);
  const titleId = useId();
  const languageId = useId();
  const themeId = useId();

  useEffect(() => {
    if (!open) return undefined;
    const previouslyFocused = document.activeElement as HTMLElement | null;
    closeRef.current?.focus();

    const onKeyDown = (event: KeyboardEvent) => {
      if (exportOpen) return;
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
  }, [open, onClose, exportOpen]);

  if (!open) return null;

  return (
    <div className="settings-backdrop">
      <button
        type="button"
        className="settings-backdrop__dismiss"
        aria-label={t('app.closeSettings')}
        onClick={onClose}
      />
      <div
        ref={dialogRef}
        className="settings-dialog"
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
      >
        <div className="settings-dialog__header">
          <h2 id={titleId}>{t('settings.title')}</h2>
          <button
            ref={closeRef}
            type="button"
            className="icon-button"
            onClick={onClose}
            aria-label={t('app.closeSettings')}
          >
            <span aria-hidden="true">×</span>
          </button>
        </div>

        <div className="settings-dialog__body">
          <label htmlFor={languageId}>{t('settings.language')}</label>
          <select
            id={languageId}
            className="settings-select"
            value={prefs.language}
            onChange={(event) => setLanguage(event.target.value)}
          >
            {SUPPORTED_LANGUAGES.map((code) => (
              <option key={code} value={code}>
                {code.toUpperCase()}
              </option>
            ))}
          </select>

          <fieldset className="settings-fieldset">
            <legend id={themeId}>{t('settings.theme')}</legend>
            <label className="settings-radio">
              <input
                type="radio"
                name="web-twin-theme"
                checked={prefs.theme === 'light'}
                onChange={() => setTheme('light')}
              />
              {t('settings.themeLight')}
            </label>
            <label className="settings-radio">
              <input
                type="radio"
                name="web-twin-theme"
                checked={prefs.theme === 'dark'}
                onChange={() => setTheme('dark')}
              />
              {t('settings.themeDark')}
            </label>
          </fieldset>

          <fieldset className="settings-fieldset">
            <legend>{t('settings.cityMap')}</legend>
            <label className="settings-radio">
              <input
                type="radio"
                name="web-twin-city-map"
                checked={cityEngine === 'mapbox'}
                onChange={() => onCityEngineChange('mapbox')}
              />
              {t('settings.cityMapMapbox')}
            </label>
            <label className="settings-radio">
              <input
                type="radio"
                name="web-twin-city-map"
                checked={cityEngine === 'cesium'}
                onChange={() => onCityEngineChange('cesium')}
              />
              {t('settings.cityMapCesium')}
            </label>
          </fieldset>

          <button
            type="button"
            className="text-button text-button--on-light"
            onClick={() => setExportOpen(true)}
          >
            {t('settings.export.open')}
          </button>
        </div>
      </div>
      <ExportShareDialog open={exportOpen} onClose={() => setExportOpen(false)} />
    </div>
  );
}
