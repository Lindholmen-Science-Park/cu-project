import React, { useCallback, useEffect, useRef } from 'react';
import { useTranslation } from 'react-i18next';
import bookmarkFlagUrl from '@icons/bookmarks/bookmark_flag.svg';
import bookmarkCheckmarkUrl from '@icons/bookmarks/bookmark_checkmark.svg';
import PanelCloseButton from '../controls/PanelCloseButton';
import { useModalAccessibility } from '../../streaming/hooks/useModalAccessibility';
import { useCuModalBackgroundInert } from '../hooks/useCuModalBackgroundInert';
import { useBookmarkSave } from './BookmarkSaveContext';
import './SaveBookmarkModal.css';

const SaveBookmarkModal: React.FC = () => {
    const { t } = useTranslation();
    const {
        saveModalOpen,
        saveInProgress,
        draftName,
        setDraftName,
        closeSaveModal,
        confirmSave,
        saveError,
    } = useBookmarkSave();
    const panelRef = useRef<HTMLDivElement>(null);
    const inputRef = useRef<HTMLInputElement>(null);

    useModalAccessibility(panelRef, { enabled: saveModalOpen });
    useCuModalBackgroundInert(saveModalOpen);

    useEffect(() => {
        if (!saveModalOpen) return;
        const id = window.requestAnimationFrame(() => {
            inputRef.current?.focus();
            inputRef.current?.select();
        });
        return () => window.cancelAnimationFrame(id);
    }, [saveModalOpen]);

    useEffect(() => {
        if (!saveModalOpen) return;
        const onKey = (e: KeyboardEvent) => {
            if (e.key === 'Escape') closeSaveModal();
        };
        window.addEventListener('keydown', onKey);
        return () => window.removeEventListener('keydown', onKey);
    }, [saveModalOpen, closeSaveModal]);

    const handleBackdrop = useCallback(() => {
        closeSaveModal();
    }, [closeSaveModal]);

    const handleSubmit = useCallback(
        (e: React.FormEvent) => {
            e.preventDefault();
            confirmSave();
        },
        [confirmSave],
    );

    if (!saveModalOpen) return null;

    return (
        <div
            className="bkm-save-overlay"
            role="presentation"
            onClick={handleBackdrop}
        >
            <div
                ref={panelRef}
                className="bkm-save-panel"
                role="dialog"
                aria-modal="true"
                aria-labelledby="bkm-save-title"
                onClick={(e) => e.stopPropagation()}
            >
                <header className="bkm-save-panel__header">
                    <div className="bkm-save-panel__title-row">
                        <img
                            src={bookmarkFlagUrl}
                            alt=""
                            className="bkm-save-panel__title-icon"
                            width={24}
                            height={24}
                        />
                        <h2 id="bkm-save-title" className="bkm-save-panel__title">
                            {t('bookmarks.saveTitle')}
                        </h2>
                    </div>
                    <PanelCloseButton
                        className="bkm-save-panel__close"
                        onClick={(e) => {
                            e.stopPropagation();
                            closeSaveModal();
                        }}
                        ariaLabel={t('common.close')}
                        title={t('common.close')}
                    />
                </header>

                <form className="bkm-save-panel__body" onSubmit={handleSubmit}>
                    <div className="bkm-save-panel__field">
                        <label className="bkm-save-panel__label" htmlFor="bkm-save-name">
                            {t('bookmarks.nameLabel')}
                        </label>
                        <input
                            ref={inputRef}
                            id="bkm-save-name"
                            type="text"
                            className="bkm-save-panel__input"
                            value={draftName}
                            onChange={(e) => setDraftName(e.target.value)}
                            autoComplete="off"
                            maxLength={120}
                            aria-invalid={saveError ? true : undefined}
                            aria-describedby={saveError ? 'bkm-save-error' : undefined}
                        />
                        {saveError ? (
                            <p id="bkm-save-error" className="bkm-save-panel__error" role="alert">
                                {saveError}
                            </p>
                        ) : null}
                    </div>
                    <button type="submit" className="bkm-save-panel__save" disabled={saveInProgress}>
                        <img
                            src={bookmarkCheckmarkUrl}
                            alt=""
                            className="bkm-save-panel__save-icon"
                            width={22}
                            height={22}
                        />
                        {t('bookmarks.saveAction')}
                    </button>
                </form>
            </div>
        </div>
    );
};

export default SaveBookmarkModal;
