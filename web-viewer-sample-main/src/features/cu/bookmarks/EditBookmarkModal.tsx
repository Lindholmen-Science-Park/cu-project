import React, { useCallback, useEffect, useRef } from 'react';
import { useTranslation } from 'react-i18next';
import bookmarkEditUrl from '@icons/bookmarks/bookmark_edit.svg';
import bookmarkCheckmarkUrl from '@icons/bookmarks/bookmark_checkmark.svg';
import bookmarkBinUrl from '@icons/bookmarks/bookmark_bin.svg';
import PanelCloseButton from '../controls/PanelCloseButton';
import { useModalAccessibility } from '../../streaming/hooks/useModalAccessibility';
import { useCuModalBackgroundInert } from '../hooks/useCuModalBackgroundInert';
import type { BookmarkEntry } from './bookmarkTypes';
import { deleteBookmark, updateBookmark } from './bookmarkStorage';
import './SaveBookmarkModal.css';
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

    useModalAccessibility(panelRef, { enabled: open });
    useCuModalBackgroundInert(open);

    useEffect(() => {
        if (!bookmark) return;
        setDraftName(bookmark.name);
        setSaveError(null);
    }, [bookmark]);

    useEffect(() => {
        if (!open) return;
        const id = window.requestAnimationFrame(() => {
            inputRef.current?.focus();
            inputRef.current?.select();
        });
        return () => window.cancelAnimationFrame(id);
    }, [open, bookmark?.id]);

    useEffect(() => {
        if (!open) return;
        const onKey = (e: KeyboardEvent) => {
            if (e.key === 'Escape') onClose();
        };
        window.addEventListener('keydown', onKey);
        return () => window.removeEventListener('keydown', onKey);
    }, [open, onClose]);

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

    const handleDelete = useCallback(() => {
        if (!bookmark) return;
        if (!window.confirm(t('bookmarks.deleteConfirm', { name: bookmark.name }))) return;
        if (deleteBookmark(bookmark.id)) {
            onDeleted();
            onClose();
        }
    }, [bookmark, onClose, onDeleted, t]);

    if (!open || !bookmark) return null;

    return (
        <div className="bkm-save-overlay bkm-edit-overlay" role="presentation" onClick={onClose}>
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
                        <img src={bookmarkEditUrl} alt="" className="bkm-save-panel__title-icon" width={24} height={24} />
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
                    <button type="submit" className="bkm-save-panel__save">
                        <img src={bookmarkCheckmarkUrl} alt="" className="bkm-save-panel__save-icon" width={22} height={22} />
                        {t('bookmarks.saveChanges')}
                    </button>
                    <button type="button" className="bkm-edit-delete" onClick={handleDelete}>
                        <img src={bookmarkBinUrl} alt="" width={22} height={22} />
                        {t('bookmarks.deleteBookmark')}
                    </button>
                </form>
            </div>
        </div>
    );
};

export default EditBookmarkModal;
