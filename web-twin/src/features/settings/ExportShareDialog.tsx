import { useCallback, useEffect, useId, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';

import { useCms } from '../cms/CmsContext';
import { usePrefs } from './PrefsContext';
import { collectSettingsBundle, createAnonymousShare, type SettingsShareExpiryId } from '../../services/settingsBundle';

type ExportChannelId = 'sms' | 'whatsapp' | 'email' | 'messenger' | 'copy';

const CHANNELS: { id: ExportChannelId; labelKey: string }[] = [
  { id: 'sms', labelKey: 'settings.export.shareSms' },
  { id: 'whatsapp', labelKey: 'settings.export.shareWhatsapp' },
  { id: 'email', labelKey: 'settings.export.shareEmail' },
  { id: 'messenger', labelKey: 'settings.export.shareMessenger' },
  { id: 'copy', labelKey: 'settings.export.copyLink' },
];

const EXPIRY_IDS: SettingsShareExpiryId[] = ['24h', '7d', '30d'];

function expiryLabelKey(id: SettingsShareExpiryId): string {
  if (id === '24h') return 'settings.export.expiry24h';
  if (id === '7d') return 'settings.export.expiry7d';
  return 'settings.export.expiry30d';
}

type ExportShareDialogProps = {
  open: boolean;
  onClose: () => void;
};

export function ExportShareDialog({ open, onClose }: ExportShareDialogProps) {
  const { t } = useTranslation();
  const { prefs } = usePrefs();
  const { selectedEventId } = useCms();
  const dialogRef = useRef<HTMLDivElement>(null);
  const closeRef = useRef<HTMLButtonElement>(null);
  const titleId = useId();
  const expiryLabelId = useId();
  const copyStatusId = useId();
  const optionalHintId = useId();
  const [expiry, setExpiry] = useState<SettingsShareExpiryId>('24h');
  const [copyStatus, setCopyStatus] = useState<'idle' | 'copied' | 'error'>('idle');
  const [shareBusy, setShareBusy] = useState(false);
  const [shareError, setShareError] = useState<string | null>(null);

  useEffect(() => {
    if (!open) return undefined;
    const previouslyFocused = document.activeElement as HTMLElement | null;
    closeRef.current?.focus();

    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') {
        event.preventDefault();
        event.stopImmediatePropagation();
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

    document.addEventListener('keydown', onKeyDown, true);
    return () => {
      document.removeEventListener('keydown', onKeyDown, true);
      previouslyFocused?.focus();
    };
  }, [open, onClose]);

  const resolveShareUrl = useCallback(async () => {
    const bundle = collectSettingsBundle({
      language: prefs.language,
      selectedCmsEventId: selectedEventId,
    });
    const created = await createAnonymousShare(bundle, expiry);
    return created.url;
  }, [expiry, prefs.language, selectedEventId]);

  const runShareAction = useCallback(
    async (action: (url: string) => void | Promise<void>) => {
      if (shareBusy) return;
      setShareError(null);
      setShareBusy(true);
      try {
        const url = await resolveShareUrl();
        await action(url);
      } catch (err) {
        const fallback = t('settings.export.shareFailed');
        const detail = err instanceof Error && err.message.trim() ? err.message.trim() : fallback;
        setShareError(detail);
      } finally {
        setShareBusy(false);
      }
    },
    [resolveShareUrl, shareBusy, t],
  );

  const openShareHref = (hrefPrefix: string, url: string, bodyText: string) => {
    const body = encodeURIComponent(`${bodyText}\n${url}`);
    const fullHref = `${hrefPrefix}${body}`;
    if (/^https?:/i.test(hrefPrefix)) {
      window.open(fullHref, '_blank', 'noopener,noreferrer');
      return;
    }
    const link = document.createElement('a');
    link.href = fullHref;
    link.style.display = 'none';
    document.body.appendChild(link);
    link.click();
    link.remove();
  };

  const onShareChannel = (id: ExportChannelId) => {
    if (id === 'copy') {
      void runShareAction(async (url) => {
        try {
          await navigator.clipboard.writeText(url);
          setCopyStatus('copied');
          window.setTimeout(() => setCopyStatus('idle'), 2500);
        } catch {
          setCopyStatus('error');
        }
      });
      return;
    }
    void runShareAction((url) => {
      const shareText = t('settings.export.shareText');
      switch (id) {
        case 'sms':
          openShareHref('sms:?body=', url, shareText);
          return;
        case 'whatsapp':
          openShareHref('https://wa.me/?text=', url, shareText);
          return;
        case 'email':
          openShareHref(
            `mailto:?subject=${encodeURIComponent(t('settings.export.shareTitle'))}&body=`,
            url,
            shareText,
          );
          return;
        case 'messenger':
          window.open(
            `https://www.facebook.com/dialog/send?link=${encodeURIComponent(url)}`,
            '_blank',
            'noopener,noreferrer',
          );
          return;
        default:
          return;
      }
    });
  };

  const copyLabel =
    copyStatus === 'copied'
      ? t('settings.export.copied')
      : copyStatus === 'error'
        ? t('settings.export.copyFailed')
        : t('settings.export.copyLink');

  if (!open) return null;

  return (
    <div className="settings-backdrop settings-backdrop--share">
      <button
        type="button"
        className="settings-backdrop__dismiss"
        aria-label={t('app.closeSettings')}
        onClick={onClose}
      />
      <div
        ref={dialogRef}
        className="settings-dialog settings-dialog--scroll"
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
      >
        <div className="settings-dialog__header">
          <h2 id={titleId}>{t('settings.export.title')}</h2>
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
          <p id={copyStatusId} className="sr-only" role="status" aria-live="polite" aria-atomic="true">
            {shareBusy
              ? t('settings.export.shareCreating')
              : copyStatus === 'copied'
                ? t('settings.export.copied')
                : copyStatus === 'error'
                  ? t('settings.export.copyFailed')
                  : ''}
          </p>
          <p>{t('settings.export.description')}</p>
          {shareError ? (
            <p role="alert">{shareError}</p>
          ) : null}

          <label className="settings-radio settings-radio--disabled">
            <input type="checkbox" disabled aria-describedby={optionalHintId} />
            {t('settings.export.includeBookmarks')}
          </label>
          <p id={optionalHintId} className="settings-hint">
            {t('settings.export.includeBookmarksEmpty')}
          </p>

          <label htmlFor={expiryLabelId}>{t('settings.export.linkExpireLabel')}</label>
          <select
            id={expiryLabelId}
            className="settings-select"
            value={expiry}
            onChange={(event) => setExpiry(event.target.value as SettingsShareExpiryId)}
          >
            {EXPIRY_IDS.map((id) => (
              <option key={id} value={id}>
                {t(expiryLabelKey(id))}
              </option>
            ))}
          </select>

          <fieldset className="settings-fieldset">
            <legend>{t('settings.export.shareVia')}</legend>
            {CHANNELS.map((channel) => (
              <button
                key={channel.id}
                type="button"
                className="text-button text-button--on-light"
                disabled={shareBusy}
                aria-describedby={channel.id === 'copy' ? copyStatusId : undefined}
                onClick={() => onShareChannel(channel.id)}
              >
                {channel.id === 'copy' ? copyLabel : t(channel.labelKey)}
              </button>
            ))}
          </fieldset>
        </div>
      </div>
    </div>
  );
}
