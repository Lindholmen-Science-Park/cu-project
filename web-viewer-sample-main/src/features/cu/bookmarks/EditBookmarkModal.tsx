import React, { useCallback, useEffect, useRef } from 'react';
import { useTranslation } from 'react-i18next';
import { SettingsDeleteChatIcon } from '../controls/settings-icons/SettingsIcons';
import PanelCloseButton from '../controls/PanelCloseButton';
import { BookmarkCheckmarkIcon, BookmarkEditIcon } from './BookmarkIcons';
import DeleteBookmarkConfirmModal from './DeleteBookmarkConfirmModal';
import { useModalAccessibility } from '../../streaming/hooks/useModalAccessibility';
import { useCuModalBackgroundInert } from '../hooks/useCuModalBackgroundInert';
import type { BookmarkEntry } from './bookmarkTypes';
import { deleteBookmark, updateBookmark } from './bookmarkStorage';
import './SaveBookmarkModal.css';
import '../controls/CuPillButton.css';
import '../controls/CuPrimaryPillButton.css';
import './EditBookmarkModal.css';

interface EditBookmarkModalProps {
    bookmark: BookmarkEntry | null;
    onClose: () => void;
    onDeleted: () => void;
}

const EditBookmarkModal: React.FC<EditBookmarkModalProps> = ({ bookmark, onClose, onDeleted }) => {
    const { t } = useTranslation();
    const open = !!bookmark;
    const panelRef = useRef<HTMLDivElement>(null);
    const inputRef = useRef<HTMLInputElement>(null);
    const [draftName, setDraftName] = React.useState('');
    const [saveError, setSaveError] = React.useState<string | null>(null);
    const [deleteConfirmOpen, setDeleteConfirmOpen] = React.useState(false);

    useModalAccessibility(panelRef, { enabled: open && !deleteConfirmOpen });
    useCuModalBackgroundInert(open);

    useEffect(() => {
        if (!bookmark) return;
        setDraftName(bookmark.name);
        setSaveError(null);
        setDeleteConfirmOpen(false);
    }, [bookmark]);

    useEffect(() => {
        if (!open || deleteConfirmOpen) return;
        const id = window.requestAnimationFrame(() => {
            inputRef.current?.focus();
            inputRef.current?.select();
        });
        return () => window.cancelAnimationFrame(id);
    }, [open, deleteConfirmOpen, bookmark?.id]);

    useEffect(() => {
        if (!open || deleteConfirmOpen) return;
        const onKey = (e: KeyboardEvent) => {
            if (e.key === 'Escape') {
                if (deleteConfirmOpen) setDeleteConfirmOpen(false);
                else onClose();
            }
        };
        window.addEventListener('keydown', onKey);
        return () => window.removeEventListener('keydown', onKey);
    }, [open, onClose, deleteConfirmOpen]);

    const handleSubmit = useCallback(
        (e: React.FormEvent) => {
            e.preventDefault();
            if (!bookmark) return;
            const trimmed = draftName.trim();
            if (!trimmed) {
                setSaveError(t('bookmarks.renameRequired'));
                return;
            }
            const ok = updateBookmark(bookmark.id, { name: trimmed });
            if (ok) onClose();
            else setSaveError(t('bookmarks.saveError'));
        },
        [bookmark, draftName, onClose, t],
    );

    const handleDeleteRequest = useCallback(() => {
        setDeleteConfirmOpen(true);
    }, []);

    const handleDeleteConfirm = useCallback(() => {
        if (!bookmark) return;
        if (deleteBookmark(bookmark.id)) {
            setDeleteConfirmOpen(false);
            onDeleted();
            onClose();
        }
    }, [bookmark, onClose, onDeleted]);

    const handleDeleteCancel = useCallback(() => {
        setDeleteConfirmOpen(false);
    }, []);

    if (!open || !bookmark) return null;

    if (deleteConfirmOpen) {
        return (
            <DeleteBookmarkConfirmModal
                open
                onCancel={handleDeleteCancel}
                onConfirm={handleDeleteConfirm}
            />
        );
    }

    return (
        <div
            className="bkm-save-overlay bkm-edit-overlay"
            role="presentation"
            onClick={onClose}
        >
            <div
                ref={panelRef}
                className="bkm-save-panel bkm-edit-panel"
                role="dialog"
                aria-modal="true"
                aria-labelledby="bkm-edit-title"
                onClick={(e) => e.stopPropagation()}
            >
                <header className="bkm-save-panel__header">
                    <div className="bkm-save-panel__title-row">
                        <BookmarkEditIcon className="bkm-save-panel__title-icon" aria-hidden />
                        <h2 id="bkm-edit-title" className="bkm-save-panel__title">
                            {t('bookmarks.editTitle')}
                        </h2>
                    </div>
                    <PanelCloseButton
                        className="bkm-save-panel__close"
                        onClick={(e) => {
                            e.stopPropagation();
                            onClose();
                        }}
                        ariaLabel={t('common.close')}
                        title={t('common.close')}
                    />
                </header>

                <div className="bkm-edit-preview">
                    {bookmark.thumbnailJpeg ? (
                        <img src={bookmark.thumbnailJpeg} alt="" className="bkm-edit-preview__img" />
                    ) : (
                        <div className="bkm-edit-preview__placeholder" aria-hidden />
                    )}
                </div>

                <form className="bkm-save-panel__body" onSubmit={handleSubmit}>
                    <div className="bkm-save-panel__field">
                        <label className="bkm-save-panel__label" htmlFor="bkm-edit-name">
                            {t('bookmarks.renameLabel')}
                        </label>
                        <input
                            ref={inputRef}
                            id="bkm-edit-name"
                            type="text"
                            className="bkm-save-panel__input"
                            value={draftName}
                            onChange={(e) => {
                                setDraftName(e.target.value);
                                setSaveError(null);
                            }}
                            autoComplete="off"
                            maxLength={120}
                            aria-invalid={saveError ? true : undefined}
                            aria-describedby={saveError ? 'bkm-edit-error' : undefined}
                        />
                        {saveError ? (
                            <p id="bkm-edit-error" className="bkm-save-panel__error" role="alert">
                                {saveError}
                            </p>
                        ) : null}
                    </div>
                    <button type="submit" className="cu-primary-pill-btn bkm-save-panel__save">
                        <BookmarkCheckmarkIcon className="bkm-save-panel__save-icon" aria-hidden />
                        {t('bookmarks.saveChanges')}
                    </button>
                    <button type="button" className="cu-pill-btn bkm-edit-delete" onClick={handleDeleteRequest}>
                        <SettingsDeleteChatIcon aria-hidden />
                        {t('bookmarks.deleteBookmark')}
                    </button>
                </form>
            </div>
        </div>
    );
};

export default EditBookmarkModal;
