import React, { useCallback, useEffect, useId, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import {
    buildSettingsShareUrl,
    collectSettingsBundle,
} from '../../../services/settingsBundle';
import { useControl, useEnvironment, useNavigation } from '../../streaming/contexts';
import { useModalAccessibility } from '../../streaming/hooks/useModalAccessibility';
import PanelCloseButton from './PanelCloseButton';
import { ExportSettingsTitleIcon } from './settings-icons/SettingsIcons';
import ExportExpiryDropdown, { type ExportExpiryOptionId } from './ExportExpiryDropdown';
import ExportShareChannelButton from './ExportShareChannelButton';
import { EXPORT_SHARE_CHANNELS, type ExportShareChannelId } from './exportShareChannels';
import { useBookmarks } from '../bookmarks/useBookmarks';
import './ExportSettingsModal.css';

export interface ExportSettingsModalProps {
    languageCode: string;
    onClose: () => void;
}

const ExportSettingsModal: React.FC<ExportSettingsModalProps> = ({ languageCode, onClose }) => {
    const { t } = useTranslation();
    const env = useEnvironment();
    const nav = useNavigation();
    const ctrl = useControl();
    const dialogRef = useRef<HTMLDivElement>(null);
    useModalAccessibility(dialogRef, { enabled: true });

    const expiryLabelId = useId();
    const expiryHintId = useId();
    const copyStatusId = useId();
    const bookmarksHintId = useId();
    const savedBookmarks = useBookmarks();
    const hasBookmarks = savedBookmarks.length > 0;

    const [includeBookmarks, setIncludeBookmarks] = useState(false);
    const [expiryOption, setExpiryOption] = useState<ExportExpiryOptionId>('24h');
    const [copyStatus, setCopyStatus] = useState<'idle' | 'copied' | 'error'>('idle');
    const shareUrlRef = useRef('');

    const shareUrl = useCallback(() => {
        const bundle = collectSettingsBundle({
            includeBookmarks: includeBookmarks && hasBookmarks,
            language: languageCode,
            world: {
                timeOfDayMinutes: env.timeOfDayMinutes,
                cameraHeight: env.cameraHeight,
                navmeshMode: nav.navmeshMode,
                peopleVisible: ctrl.peopleVisible,
                poiMarkersVisible: ctrl.poiMarkersVisible,
            },
        });
        return buildSettingsShareUrl(bundle);
    }, [
        includeBookmarks,
        hasBookmarks,
        languageCode,
        env.timeOfDayMinutes,
        env.cameraHeight,
        nav.navmeshMode,
        ctrl.peopleVisible,
        ctrl.poiMarkersVisible,
    ]);

    useEffect(() => {
        shareUrlRef.current = shareUrl();
    }, [shareUrl]);

    useEffect(() => {
        const onKeyDown = (e: KeyboardEvent) => {
            if (e.key === 'Escape') onClose();
        };
        window.addEventListener('keydown', onKeyDown);
        return () => window.removeEventListener('keydown', onKeyDown);
    }, [onClose]);

    const handleCopyLink = useCallback(async () => {
        const url = shareUrl();
        try {
            await navigator.clipboard.writeText(url);
            setCopyStatus('copied');
            window.setTimeout(() => setCopyStatus('idle'), 2500);
        } catch {
            setCopyStatus('error');
        }
    }, [shareUrl]);

    const shareBodyEncoded = useCallback(() => {
        const url = shareUrl();
        return encodeURIComponent(`${t('settings.export.shareText')}\n${url}`);
    }, [shareUrl, t]);

    /** https — new tab; mailto/sms — OS handler (never window.open, or Chrome opens a blank tab). */
    const openShareHref = useCallback(
        (hrefPrefix: string) => {
            const fullHref = `${hrefPrefix}${shareBodyEncoded()}`;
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
        },
        [shareBodyEncoded],
    );

    const shareChannelLabel = useCallback(
        (id: ExportShareChannelId, labelKey: string) => {
            if (id !== 'copy') return t(labelKey);
            if (copyStatus === 'copied') return t('settings.export.copied');
            if (copyStatus === 'error') return t('settings.export.copyFailed');
            return t(labelKey);
        },
        [copyStatus, t],
    );

    const onShareChannel = useCallback(
        (id: ExportShareChannelId) => {
            const url = shareUrl();
            switch (id) {
                case 'sms':
                    openShareHref('sms:?body=');
                    return;
                case 'whatsapp':
                    openShareHref('https://wa.me/?text=');
                    return;
                case 'email':
                    openShareHref(
                        `mailto:?subject=${encodeURIComponent(t('settings.export.shareTitle'))}&body=`,
                    );
                    return;
                case 'messenger':
                    window.open(
                        `https://www.facebook.com/dialog/send?link=${encodeURIComponent(url)}`,
                        '_blank',
                        'noopener,noreferrer',
                    );
                    return;
                case 'copy':
                    void handleCopyLink();
                    return;
                default:
                    return;
            }
        },
        [handleCopyLink, openShareHref, shareUrl, t],
    );

    return (
        <div className="cu-export-settings-backdrop" onClick={onClose} role="presentation">
            <div
                ref={dialogRef}
                className="cu-export-settings-modal"
                role="dialog"
                aria-modal="true"
                aria-labelledby="cu-export-settings-title"
                onClick={(e) => e.stopPropagation()}
            >
                <header className="cu-export-settings-header">
                    <div className="cu-export-settings-title-row">
                        <ExportSettingsTitleIcon />
                        <h2 id="cu-export-settings-title" className="cu-export-settings-title">
                            {t('settings.export.title')}
                        </h2>
                    </div>
                    <PanelCloseButton
                        className="cu-export-settings-close"
                        onClick={(e) => {
                            e.stopPropagation();
                            onClose();
                        }}
                        ariaLabel={t('common.close')}
                        title={t('common.close')}
                    />
                </header>

                <div className="cu-export-settings-body">
                    <p
                        id={copyStatusId}
                        className="sr-only"
                        role="status"
                        aria-live="polite"
                        aria-atomic="true"
                    >
                        {copyStatus === 'copied'
                            ? t('settings.export.copied')
                            : copyStatus === 'error'
                              ? t('settings.export.copyFailed')
                              : ''}
                    </p>

                    <p className="cu-export-settings-desc">{t('settings.export.description')}</p>

                    <label className="cu-export-settings-check">
                        <input
                            type="checkbox"
                            className="cu-export-settings-check-input"
                            checked={includeBookmarks && hasBookmarks}
                            disabled={!hasBookmarks}
                            aria-describedby={bookmarksHintId}
                            onChange={(e) => setIncludeBookmarks(e.target.checked)}
                        />
                        <span className="cu-export-settings-check-label">
                            {t('settings.export.includeBookmarks')}
                        </span>
                    </label>
                    <span id={bookmarksHintId} className="sr-only">
                        {hasBookmarks
                            ? t('settings.export.includeBookmarksHint', {
                                  count: savedBookmarks.length,
                              })
                            : t('settings.export.includeBookmarksEmpty')}
                    </span>

                    <div className="cu-export-settings-expiry">
                        <span id={expiryLabelId} className="cu-export-settings-expiry-label">
                            {t('settings.export.linkExpireLabel')}
                        </span>
                        <span id={expiryHintId} className="sr-only">
                            {t('settings.export.expiryComingSoon')}
                        </span>
                        <ExportExpiryDropdown
                            labelId={expiryLabelId}
                            describedById={expiryHintId}
                            value={expiryOption}
                            onChange={setExpiryOption}
                        />
                    </div>

                    <section
                        className="cu-export-settings-share-section"
                        aria-labelledby="cu-export-settings-share-heading"
                    >
                        <h3 id="cu-export-settings-share-heading" className="cu-export-settings-share-heading">
                            {t('settings.export.shareVia')}
                        </h3>
                        <ul className="cu-export-settings-share-list">
                            {EXPORT_SHARE_CHANNELS.map((channel) => (
                                <li key={channel.id} className="cu-export-settings-share-list-item">
                                    <ExportShareChannelButton
                                        iconSrc={channel.iconSrc}
                                        iconWidth={channel.iconWidth}
                                        iconHeight={channel.iconHeight}
                                        label={shareChannelLabel(channel.id, channel.labelKey)}
                                        ariaDescribedBy={
                                            channel.id === 'copy' ? copyStatusId : undefined
                                        }
                                        onClick={() => onShareChannel(channel.id)}
                                    />
                                </li>
                            ))}
                        </ul>
                    </section>
                </div>
            </div>
        </div>
    );
};

export default ExportSettingsModal;
