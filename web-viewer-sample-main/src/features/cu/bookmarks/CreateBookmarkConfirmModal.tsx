import React, { useCallback, useEffect, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { PanelCloseIcon } from '../controls/settings-icons/SettingsIcons';
import { BookmarkCheckmarkIcon } from './BookmarkIcons';
import { useModalAccessibility } from '../../streaming/hooks/useModalAccessibility';
import './CreateBookmarkConfirmModal.css';
import './SaveBookmarkModal.css';
import '../controls/CuPillButton.css';
import '../controls/CuPrimaryPillButton.css';
import './DeleteBookmarkConfirmModal.css';

interface CreateBookmarkConfirmModalProps {
    open: boolean;
    saveError?: string | null;
    onCancel: () => void;
    onConfirm: (name: string) => void;
}

const CreateBookmarkConfirmModal: React.FC<CreateBookmarkConfirmModalProps> = ({
    open,
    saveError = null,
    onCancel,
    onConfirm,
}) => {
    const { t } = useTranslation();
    const panelRef = useRef<HTMLDivElement>(null);
    const nameInputRef = useRef<HTMLInputElement>(null);
    const [draftName, setDraftName] = useState('');

    useModalAccessibility(panelRef, { enabled: open, initialFocusRef: nameInputRef });

    useEffect(() => {
        if (!open) return;
        setDraftName('');
    }, [open]);

    useEffect(() => {
        if (!open) return;
        const onKey = (e: KeyboardEvent) => {
            if (e.key === 'Escape') onCancel();
        };
        window.addEventListener('keydown', onKey);
        return () => window.removeEventListener('keydown', onKey);
    }, [open, onCancel]);

    const handleOverlayClick = useCallback(() => {
        onCancel();
    }, [onCancel]);

    const handlePanelClick = useCallback((e: React.MouseEvent) => {
        e.stopPropagation();
    }, []);

    const handleConfirm = useCallback(() => {
        onConfirm(draftName);
    }, [draftName, onConfirm]);

    const handleNameKeyDown = useCallback(
        (e: React.KeyboardEvent<HTMLInputElement>) => {
            if (e.key === 'Enter') {
                e.preventDefault();
                handleConfirm();
            }
        },
        [handleConfirm],
    );

    if (!open) return null;

    return (
        <div
            className="bkm-create-confirm-overlay bkm-delete-confirm-overlay"
            role="presentation"
            onClick={handleOverlayClick}
        >
            <div
                ref={panelRef}
                className="bkm-delete-confirm-panel bkm-create-confirm-panel"
                role="alertdialog"
                aria-modal="true"
                aria-labelledby="bkm-create-confirm-title"
                aria-describedby={saveError ? 'bkm-create-confirm-error' : 'bkm-create-confirm-name-label'}
                onClick={handlePanelClick}
            >
                <h2 id="bkm-create-confirm-title" className="bkm-delete-confirm-panel__title">
                    {t('bookmarks.createConfirmTitle')}
                </h2>
                <div className="bkm-create-confirm-panel__field bkm-save-panel__field">
                    <label id="bkm-create-confirm-name-label" className="bkm-save-panel__label" htmlFor="bkm-create-confirm-name">
                        {t('bookmarks.nameLabel')}
                    </label>
                    <input
                        ref={nameInputRef}
                        id="bkm-create-confirm-name"
                        className="bkm-save-panel__input"
                        type="text"
                        value={draftName}
                        onChange={(e) => setDraftName(e.target.value)}
                        onKeyDown={handleNameKeyDown}
                        placeholder={t('bookmarks.unnamed')}
                        autoComplete="off"
                        maxLength={120}
                    />
                </div>
                {saveError ? (
                    <p id="bkm-create-confirm-error" className="bkm-delete-confirm-panel__error" role="alert">
                        {saveError}
                    </p>
                ) : null}
                <div className="bkm-delete-confirm-panel__actions">
                    <button
                        type="button"
                        className="cu-primary-pill-btn bkm-delete-confirm-panel__btn bkm-delete-confirm-panel__btn--yes"
                        onClick={handleConfirm}
                    >
                        <BookmarkCheckmarkIcon width={24} height={24} aria-hidden />
                        {t('bookmarks.createConfirmYes')}
                    </button>
                    <button
                        type="button"
                        className="cu-pill-btn bkm-delete-confirm-panel__btn bkm-delete-confirm-panel__btn--cancel"
                        onClick={onCancel}
                    >
                        <PanelCloseIcon aria-hidden />
                        {t('bookmarks.createConfirmCancel')}
                    </button>
                </div>
            </div>
        </div>
    );
};

export default CreateBookmarkConfirmModal;
