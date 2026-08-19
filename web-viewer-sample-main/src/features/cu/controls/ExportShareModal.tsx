import React, { useCallback, useEffect, useId, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { collectSettingsBundle, createAnonymousShare } from '../../../services/settingsBundle';
import { isPersistableCmsEventSelection } from '../../streaming/utils/cmsEventCatalog';
import { useControl, useCuUiPrefs, useEnvironment, useNavigation } from '../../streaming/contexts';
import { useModalAccessibility } from '../../streaming/hooks/useModalAccessibility';
import PanelCloseButton from './PanelCloseButton';
import { ExportShareTitleIcon, ExportShareChannelIcon, ExportShareUncheckedBoxIcon, ExportShareCheckedBoxIcon } from './settings-icons/SettingsIcons';
import ExportExpiryDropdown, { type ExportExpiryOptionId } from './ExportExpiryDropdown';
import ExportShareChannelButton from './ExportShareChannelButton';
import { EXPORT_SHARE_CHANNELS, type ExportShareChannelId } from './exportShareChannels';
import { useBookmarks } from '../bookmarks/useBookmarks';
import './ExportShareModal.css';

export type ExportShareModalVariant = 'settings' | 'bookmarks';

export interface ExportShareModalProps {
    variant: ExportShareModalVariant;
    languageCode: string;
    onClose: () => void;
}

const ExportShareModal: React.FC<ExportShareModalProps> = ({ variant, languageCode, onClose }) => {
    const { t } = useTranslation();
    const env = useEnvironment();
    const nav = useNavigation();
    const ctrl = useControl();
    const uiPrefs = useCuUiPrefs();
    const dialogRef = useRef<HTMLDivElement>(null);
    useModalAccessibility(dialogRef, { enabled: true });

    const titleId = useId();
    const shareViaHeadingId = useId();
    const expiryLabelId = useId();
    const copyStatusId = useId();
    const optionalHintId = useId();
    const savedBookmarks = useBookmarks();
    const hasBookmarks = savedBookmarks.length > 0;

    const isSettingsPrimary = variant === 'settings';
    const [includeOptional, setIncludeOptional] = useState(false);
    const [expiryOption, setExpiryOption] = useState<ExportExpiryOptionId>('24h');
    const [copyStatus, setCopyStatus] = useState<'idle' | 'copied' | 'error'>('idle');
    const [shareBusy, setShareBusy] = useState(false);
    const [shareError, setShareError] = useState<string | null>(null);

    const i18nPrefix = isSettingsPrimary ? 'settings.export' : 'bookmarks.export';

    const optionalLabelKey = isSettingsPrimary
        ? 'settings.export.includeBookmarks'
        : 'bookmarks.export.includeSettings';
    const optionalCheckboxDisabled = isSettingsPrimary && !hasBookmarks;

    const buildExportBundle = useCallback(() => {
        const includeBookmarks = isSettingsPrimary
            ? includeOptional && hasBookmarks
            : true;
        const includeSettings = isSettingsPrimary ? true : includeOptional;

        const persistableCmsEventId = isPersistableCmsEventSelection(
            ctrl.selectedCmsEventId,
            ctrl.cmsEvents,
        )
            ? ctrl.selectedCmsEventId
            : undefined;

        return collectSettingsBundle({
            includeBookmarks,
            includeSettings,
            shareExpiry: expiryOption,
            language: languageCode,
            uiPrefs: uiPrefs.prefs,
            ...(persistableCmsEventId !== undefined
                ? { selectedCmsEventId: persistableCmsEventId }
                : {}),
            world: {
                timeOfDayMinutes: env.timeOfDayMinutes,
                cameraHeight: env.cameraHeight,
                navmeshMode: nav.navmeshMode,
                peopleVisible: ctrl.peopleVisible,
            },
        });
    }, [
        isSettingsPrimary,
        includeOptional,
        hasBookmarks,
        expiryOption,
        languageCode,
        uiPrefs.prefs,
        ctrl.selectedCmsEventId,
        ctrl.cmsEvents,
        env.timeOfDayMinutes,
        env.cameraHeight,
        nav.navmeshMode,
        ctrl.peopleVisible,
    ]);

    const resolveShareUrl = useCallback(async (): Promise<string> => {
        const bundle = buildExportBundle();
        const created = await createAnonymousShare(bundle, expiryOption);
        return created.url;
    }, [buildExportBundle, expiryOption]);

    useEffect(() => {
        const onKeyDown = (e: KeyboardEvent) => {
            if (e.key === 'Escape') onClose();
        };
        window.addEventListener('keydown', onKeyDown);
        return () => window.removeEventListener('keydown', onKeyDown);
    }, [onClose]);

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

    const handleCopyLink = useCallback(async () => {
        await runShareAction(async (url) => {
            try {
                await navigator.clipboard.writeText(url);
                setCopyStatus('copied');
                window.setTimeout(() => setCopyStatus('idle'), 2500);
            } catch {
                setCopyStatus('error');
            }
        });
    }, [runShareAction]);

    const openShareHref = useCallback(
        (hrefPrefix: string, url: string, bodyText: string) => {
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
        },
        [],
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
            if (id === 'copy') {
                void handleCopyLink();
                return;
            }
            void runShareAction((url) => {
                const shareText = t(`${i18nPrefix}.shareText`);
                switch (id) {
                    case 'sms':
                        openShareHref('sms:?body=', url, shareText);
                        return;
                    case 'whatsapp':
                        openShareHref('https://wa.me/?text=', url, shareText);
                        return;
                    case 'email':
                        openShareHref(
                            `mailto:?subject=${encodeURIComponent(t(`${i18nPrefix}.shareTitle`))}&body=`,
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
        },
        [handleCopyLink, i18nPrefix, openShareHref, runShareAction, t],
    );

    const optionalChecked = isSettingsPrimary
        ? includeOptional && hasBookmarks
        : includeOptional;

    const optionalHint = isSettingsPrimary
        ? hasBookmarks
            ? t('settings.export.includeBookmarksHint', { count: savedBookmarks.length })
            : t('settings.export.includeBookmarksEmpty')
        : t('bookmarks.export.includeSettingsHint');

    return (
        <div className="cu-export-share-backdrop" onClick={onClose} role="presentation">
            <div
                ref={dialogRef}
                className="cu-export-share-modal"
                role="dialog"
                aria-modal="true"
                aria-labelledby={titleId}
                onClick={(e) => e.stopPropagation()}
            >
                <header className="cu-export-share-header">
                    <div className="cu-export-share-title-row">
                        <ExportShareTitleIcon />
                        <h2 id={titleId} className="cu-export-share-title">
                            {t(`${i18nPrefix}.title`)}
                        </h2>
                    </div>
                    <PanelCloseButton
                        className="cu-export-share-close"
                        onClick={(e) => {
                            e.stopPropagation();
                            onClose();
                        }}
                        ariaLabel={t('common.close')}
                        title={t('common.close')}
                    />
                </header>

                <div className="cu-export-share-body">
                    <p
                        id={copyStatusId}
                        className="sr-only"
                        role="status"
                        aria-live="polite"
                        aria-atomic="true"
                    >
                        {shareBusy
                            ? t('settings.export.shareCreating')
                            : copyStatus === 'copied'
                              ? t('settings.export.copied')
                              : copyStatus === 'error'
                                ? t('settings.export.copyFailed')
                                : ''}
                    </p>

                    <p className="cu-export-share-desc">{t(`${i18nPrefix}.description`)}</p>

                    {shareError ? (
                        <p className="cu-export-share-desc" role="alert">
                            {shareError}
                        </p>
                    ) : null}

                    <label
                        className={`cu-export-share-check${optionalCheckboxDisabled ? ' cu-export-share-check--disabled' : ''}`}
                    >
                        <input
                            type="checkbox"
                            className="cu-export-share-check-input"
                            checked={optionalChecked}
                            disabled={optionalCheckboxDisabled}
                            aria-describedby={optionalHintId}
                            onChange={(e) => setIncludeOptional(e.target.checked)}
                        />
                        {optionalChecked ? (
                            <ExportShareCheckedBoxIcon />
                        ) : (
                            <ExportShareUncheckedBoxIcon />
                        )}
                        <span className="cu-export-share-check-label">
                            {t(optionalLabelKey)}
                        </span>
                    </label>
                    {isSettingsPrimary && !hasBookmarks ? (
                        <p id={optionalHintId} className="cu-export-share-check-empty-hint">
                            {optionalHint}
                        </p>
                    ) : (
                        <span id={optionalHintId} className="sr-only">
                            {optionalHint}
                        </span>
                    )}

                    <div className="cu-export-share-expiry">
                        <span id={expiryLabelId} className="cu-export-share-expiry-label">
                            {t('settings.export.linkExpireLabel')}
                        </span>
                        <ExportExpiryDropdown
                            labelId={expiryLabelId}
                            value={expiryOption}
                            onChange={setExpiryOption}
                        />
                    </div>

                    <section
                        className="cu-export-share-via-section"
                        aria-labelledby={shareViaHeadingId}
                    >
                        <h3 id={shareViaHeadingId} className="cu-export-share-via-heading">
                            {t('settings.export.shareVia')}
                        </h3>
                        <ul className="cu-export-share-via-list">
                            {EXPORT_SHARE_CHANNELS.map((channel) => (
                                <li key={channel.id} className="cu-export-share-via-list-item">
                                    <ExportShareChannelButton
                                        icon={<ExportShareChannelIcon channelId={channel.id} />}
                                        label={shareChannelLabel(channel.id, channel.labelKey)}
                                        ariaDescribedBy={
                                            channel.id === 'copy' ? copyStatusId : undefined
                                        }
                                        disabled={shareBusy}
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

export default ExportShareModal;
