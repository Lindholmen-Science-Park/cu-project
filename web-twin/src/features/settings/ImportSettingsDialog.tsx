import { useEffect, useId, useRef } from 'react';
import { useTranslation } from 'react-i18next';

type ImportSettingsDialogProps = {
  onAccept: () => void;
  onDecline: () => void;
};

export function ImportSettingsDialog({ onAccept, onDecline }: ImportSettingsDialogProps) {
  const { t } = useTranslation();
  const dialogRef = useRef<HTMLDivElement>(null);
  const acceptRef = useRef<HTMLButtonElement>(null);
  const titleId = useId();
  const descId = useId();

  useEffect(() => {
    const previouslyFocused = document.activeElement as HTMLElement | null;
    acceptRef.current?.focus();

    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') {
        event.preventDefault();
        event.stopImmediatePropagation();
        onDecline();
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

    document.addEventListener('keydown', onKeyDown, true);
    return () => {
      document.removeEventListener('keydown', onKeyDown, true);
      previouslyFocused?.focus();
    };
  }, [onDecline]);

  return (
    <div className="settings-backdrop settings-backdrop--share">
      <div
        ref={dialogRef}
        className="settings-dialog"
        role="alertdialog"
        aria-modal="true"
        aria-labelledby={titleId}
        aria-describedby={descId}
      >
        <div className="settings-dialog__header">
          <h2 id={titleId}>{t('settings.import.title')}</h2>
        </div>
        <div className="settings-dialog__body">
          <p id={descId}>{t('settings.import.description')}</p>
          <button ref={acceptRef} type="button" className="text-button text-button--on-light" onClick={onAccept}>
            {t('settings.import.accept')}
          </button>
          <button type="button" className="text-button text-button--on-light" onClick={onDecline}>
            {t('settings.import.decline')}
          </button>
        </div>
      </div>
    </div>
  );
}
