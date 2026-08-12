import React, { useCallback, useEffect, useRef } from 'react';
import { useTranslation } from 'react-i18next';
import { PanelCloseIcon, SettingsDeleteChatIcon } from '../controls/settings-icons/SettingsIcons';
import { useModalAccessibility } from '../../streaming/hooks/useModalAccessibility';
import './SaveBookmarkModal.css';
import '../controls/CuPillButton.css';
import '../controls/CuPrimaryPillButton.css';
import './DeleteBookmarkConfirmModal.css';

interface DeleteBookmarkConfirmModalProps {
    open: boolean;
    onCancel: () => void;
    onConfirm: () => void;
}

const DeleteBookmarkConfirmModal: React.FC<DeleteBookmarkConfirmModalProps> = ({
    open,
    onCancel,
    onConfirm,
}) => {
    const { t } = useTranslation();
    const panelRef = useRef<HTMLDivElement>(null);
    const cancelRef = useRef<HTMLButtonElement>(null);

    useModalAccessibility(panelRef, { enabled: open, initialFocusRef: cancelRef });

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

    if (!open) return null;

    return (
        <div
            className="bkm-save-overlay bkm-delete-confirm-overlay"
            role="presentation"
            onClick={handleOverlayClick}
        >
            <div
                ref={panelRef}
                className="bkm-delete-confirm-panel"
                role="alertdialog"
                aria-modal="true"
                aria-labelledby="bkm-delete-confirm-title"
                aria-describedby="bkm-delete-confirm-title"
                onClick={handlePanelClick}
            >
                <h2 id="bkm-delete-confirm-title" className="bkm-delete-confirm-panel__title">
                    {t('bookmarks.deleteConfirmTitle')}
                </h2>
                <div className="bkm-delete-confirm-panel__actions">
                    <button
                        type="button"
                        className="cu-primary-pill-btn bkm-delete-confirm-panel__btn bkm-delete-confirm-panel__btn--yes"
                        onClick={onConfirm}
                    >
                        <SettingsDeleteChatIcon aria-hidden />
                        {t('bookmarks.deleteConfirmYes')}
                    </button>
                    <button
                        ref={cancelRef}
                        type="button"
                        className="cu-pill-btn bkm-delete-confirm-panel__btn bkm-delete-confirm-panel__btn--cancel"
                        onClick={onCancel}
                    >
                        <PanelCloseIcon aria-hidden />
                        {t('bookmarks.deleteConfirmCancel')}
                    </button>
                </div>
            </div>
        </div>
    );
};

export default DeleteBookmarkConfirmModal;
