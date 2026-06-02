import React, { useCallback, useEffect, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import {
    buildSettingsShareUrl,
    collectSettingsBundle,
} from '../../../services/settingsBundle';
import { useControl, useEnvironment, useNavigation } from '../../streaming/contexts';
import { useModalAccessibility } from '../../streaming/hooks/useModalAccessibility';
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

    const [includeBookmarks, setIncludeBookmarks] = useState(true);
    const [copyStatus, setCopyStatus] = useState<'idle' | 'copied' | 'error'>('idle');
    const shareUrlRef = useRef('');

    const shareUrl = useCallback(() => {
        const bundle = collectSettingsBundle({
            includeBookmarks,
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

    const handleNativeShare = useCallback(async () => {
        const url = shareUrl();
        if (!navigator.share) {
            void handleCopyLink();
            return;
        }
        try {
            await navigator.share({
                title: t('settings.export.shareTitle'),
                text: t('settings.export.shareText'),
                url,
            });
        } catch {
            /* user cancelled */
        }
    }, [shareUrl, t, handleCopyLink]);

    const openShareHref = useCallback(
        (href: string) => {
            const url = shareUrl();
            const body = encodeURIComponent(`${t('settings.export.shareText')}\n${url}`);
            window.open(`${href}${body}`, '_blank', 'noopener,noreferrer');
        },
        [shareUrl, t],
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
                    <h2 id="cu-export-settings-title" className="cu-export-settings-title">
                        {t('settings.export.title')}
                    </h2>
                    <button
                        type="button"
                        className="cu-export-settings-close"
                        onClick={onClose}
                        aria-label={t('common.close')}
                    >
                        ×
                    </button>
                </header>
                <p className="cu-export-settings-desc">{t('settings.export.description')}</p>

                <label className="cu-export-settings-check">
                    <input
                        type="checkbox"
                        checked={includeBookmarks}
                        onChange={(e) => setIncludeBookmarks(e.target.checked)}
                    />
                    <span>{t('settings.export.includeBookmarks')}</span>
                </label>

                <p className="cu-export-settings-expiry-note">{t('settings.export.expiryComingSoon')}</p>

                <h3 className="cu-export-settings-share-heading">{t('settings.export.shareVia')}</h3>
                <div className="cu-export-settings-share-list">
                    {typeof navigator.share === 'function' && (
                        <button type="button" className="cu-export-settings-share-btn" onClick={() => void handleNativeShare()}>
                            {t('settings.export.shareNative')}
                        </button>
                    )}
                    <button
                        type="button"
                        className="cu-export-settings-share-btn"
                        onClick={() => openShareHref('sms:?body=')}
                    >
                        {t('settings.export.shareSms')}
                    </button>
                    <button
                        type="button"
                        className="cu-export-settings-share-btn"
                        onClick={() => openShareHref('mailto:?subject=' + encodeURIComponent(t('settings.export.shareTitle')) + '&body=')}
                    >
                        {t('settings.export.shareEmail')}
                    </button>
                    <button
                        type="button"
                        className="cu-export-settings-share-btn"
                        onClick={() => openShareHref('https://wa.me/?text=')}
                    >
                        {t('settings.export.shareWhatsapp')}
                    </button>
                    <button type="button" className="cu-export-settings-share-btn" onClick={() => void handleCopyLink()}>
                        {copyStatus === 'copied'
                            ? t('settings.export.copied')
                            : copyStatus === 'error'
                              ? t('settings.export.copyFailed')
                              : t('settings.export.copyLink')}
                    </button>
                </div>
            </div>
        </div>
    );
};

export default ExportSettingsModal;
