import React, { useEffect, useId, useRef } from 'react';
import { useTranslation } from 'react-i18next';
import type { SettingsBundleV1 } from '../../../services/settingsBundle';
import { useModalAccessibility } from '../../streaming/hooks/useModalAccessibility';
import './ImportSettingsDialog.css';

function SettingsGearIcon(props: React.SVGProps<SVGSVGElement>) {
    return (
        <svg width={22} height={22} viewBox="0 0 24 24" fill="none" aria-hidden {...props}>
            <path
                d="M12 15.5a3.5 3.5 0 1 0 0-7 3.5 3.5 0 0 0 0 7Z"
                stroke="currentColor"
                strokeWidth="1.75"
            />
            <path
                d="M19.4 13.5a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 1 1-4 0v-.09a1.65 1.65 0 0 0-1-1.51 1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 1 1 0-4h.09a1.65 1.65 0 0 0 1.51-1 1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 1 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9c.26.6.77 1 1.36 1H21a2 2 0 1 1 0 4h-.09c-.59 0-1.1.4-1.36 1Z"
                stroke="currentColor"
                strokeWidth="1.75"
                strokeLinecap="round"
                strokeLinejoin="round"
            />
        </svg>
    );
}

function CheckIcon(props: React.SVGProps<SVGSVGElement>) {
    return (
        <svg width={20} height={20} viewBox="0 0 24 24" fill="none" aria-hidden {...props}>
            <path
                d="M20 6 9 17l-5-5"
                stroke="currentColor"
                strokeWidth="2.25"
                strokeLinecap="round"
                strokeLinejoin="round"
            />
        </svg>
    );
}

function CloseXIcon(props: React.SVGProps<SVGSVGElement>) {
    return (
        <svg width={20} height={20} viewBox="0 0 24 24" fill="none" aria-hidden {...props}>
            <path
                d="M18 6 6 18M6 6l12 12"
                stroke="currentColor"
                strokeWidth="2.25"
                strokeLinecap="round"
            />
        </svg>
    );
}

export interface ImportSettingsDialogProps {
    onAccept: () => void;
    onDecline: () => void;
    /** Shared link includes bookmark data (thumbnails omitted from URL). */
    shareIncludesBookmarks?: boolean;
}

const ImportSettingsDialog: React.FC<ImportSettingsDialogProps> = ({
    onAccept,
    onDecline,
    shareIncludesBookmarks = false,
}) => {
    const { t } = useTranslation();
    const bookmarksNoteId = useId();
    const dialogRef = useRef<HTMLDivElement>(null);
    useModalAccessibility(dialogRef, { enabled: true });

    useEffect(() => {
        const onKeyDown = (e: KeyboardEvent) => {
            if (e.key === 'Escape') onDecline();
        };
        window.addEventListener('keydown', onKeyDown);
        return () => window.removeEventListener('keydown', onKeyDown);
    }, [onDecline]);

    return (
        <div className="cu-import-settings-backdrop" role="presentation">
            <div
                ref={dialogRef}
                className="cu-import-settings-dialog"
                role="alertdialog"
                aria-modal="true"
                aria-labelledby="cu-import-settings-title"
                aria-describedby={
                    shareIncludesBookmarks
                        ? `cu-import-settings-desc ${bookmarksNoteId}`
                        : 'cu-import-settings-desc'
                }
            >
                <header className="cu-import-settings-header">
                    <div className="cu-import-settings-title-row">
                        <SettingsGearIcon className="cu-import-settings-gear" />
                        <h2 id="cu-import-settings-title" className="cu-import-settings-title">
                            {t('settings.import.title')}
                        </h2>
                    </div>
                    <button
                        type="button"
                        className="cu-import-settings-close"
                        onClick={onDecline}
                        aria-label={t('common.close')}
                    >
                        <CloseXIcon />
                    </button>
                </header>
                <p id="cu-import-settings-desc" className="cu-import-settings-desc">
                    {t('settings.import.description')}
                </p>
                {shareIncludesBookmarks ? (
                    <p id={bookmarksNoteId} className="sr-only">
                        {t('settings.import.bookmarksImportNote')}
                    </p>
                ) : null}
                <div className="cu-import-settings-actions">
                    <button
                        type="button"
                        className="cu-import-settings-btn cu-import-settings-btn--primary"
                        onClick={onAccept}
                    >
                        <CheckIcon className="cu-import-settings-btn-icon" />
                        <span>{t('settings.import.accept')}</span>
                    </button>
                    <button
                        type="button"
                        className="cu-import-settings-btn cu-import-settings-btn--secondary"
                        onClick={onDecline}
                    >
                        <CloseXIcon className="cu-import-settings-btn-icon" />
                        <span>{t('settings.import.decline')}</span>
                    </button>
                </div>
            </div>
        </div>
    );
};

export default ImportSettingsDialog;

export type { SettingsBundleV1 };
