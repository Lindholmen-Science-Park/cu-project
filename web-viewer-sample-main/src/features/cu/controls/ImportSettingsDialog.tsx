import React, { useEffect, useId, useRef } from 'react';
import { createPortal } from 'react-dom';
import { useTranslation } from 'react-i18next';
import type { SettingsBundleV1 } from '../../../services/settingsBundle';
import decorativeArcsUrl from '@icons/loading/decorativeArcs.svg';
import LoadingFooter from '../../streaming/components/loading/LoadingFooter';
import { useCuModalBackgroundInert } from '../hooks/useCuModalBackgroundInert';
import { useModalAccessibility } from '../../streaming/hooks/useModalAccessibility';
import './CuPillButton.css';
import './CuPrimaryPillButton.css';
import './ImportSettingsDialog.css';

function CheckIcon(props: React.SVGProps<SVGSVGElement>) {
    return (
        <svg width={20} height={20} viewBox="0 0 20 20" fill="none" aria-hidden {...props}>
            <path
                d="M16.67 5.83 8.13 14.38l-3.8-3.8"
                stroke="currentColor"
                strokeWidth="2"
                strokeLinecap="round"
                strokeLinejoin="round"
            />
        </svg>
    );
}

function CloseXIcon(props: React.SVGProps<SVGSVGElement>) {
    return (
        <svg width={20} height={20} viewBox="0 0 20 20" fill="none" aria-hidden {...props}>
            <path
                d="M14 6 6 14M6 6l8 8"
                stroke="currentColor"
                strokeWidth="1.75"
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
    useCuModalBackgroundInert(true);
    useModalAccessibility(dialogRef, { enabled: true });

    useEffect(() => {
        const onKeyDown = (e: KeyboardEvent) => {
            if (e.key === 'Escape') onDecline();
        };
        window.addEventListener('keydown', onKeyDown);
        return () => window.removeEventListener('keydown', onKeyDown);
    }, [onDecline]);

    return createPortal(
        <div className="cu-import-settings-backdrop" role="presentation">
            <img
                className="cu-import-settings-backdrop__arcs"
                src={decorativeArcsUrl}
                alt=""
                aria-hidden="true"
                draggable={false}
            />
            <div className="cu-import-settings-backdrop__spacer" aria-hidden="true" />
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
                <div className="cu-import-settings-labels">
                    <h2 id="cu-import-settings-title" className="cu-import-settings-title">
                        {t('settings.import.title')}
                    </h2>
                    <p id="cu-import-settings-desc" className="cu-import-settings-desc">
                        {t('settings.import.description')}
                    </p>
                </div>
                {shareIncludesBookmarks ? (
                    <p id={bookmarksNoteId} className="sr-only">
                        {t('settings.import.bookmarksImportNote')}
                    </p>
                ) : null}
                <button
                    type="button"
                    className="cu-pill-btn cu-import-settings-btn cu-import-settings-btn--primary"
                    onClick={onAccept}
                >
                    <CheckIcon className="cu-import-settings-btn-icon" />
                    <span className="cu-import-settings-btn__label">{t('settings.import.accept')}</span>
                </button>
                <button
                    type="button"
                    className="cu-primary-pill-btn cu-import-settings-btn cu-import-settings-btn--secondary"
                    onClick={onDecline}
                >
                    <CloseXIcon className="cu-import-settings-btn-icon" />
                    <span className="cu-import-settings-btn__label">{t('settings.import.decline')}</span>
                </button>
            </div>
            <LoadingFooter />
        </div>,
        document.body,
    );
};

export default ImportSettingsDialog;

export type { SettingsBundleV1 };
