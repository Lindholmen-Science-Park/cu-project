import React, { useCallback } from 'react';
import { useTranslation } from 'react-i18next';
import bookmarkFlagUrl from '@icons/bookmarks/bookmark_flag.svg';
import closeXUrl from '@icons/restrooms/close-x.svg';
import type { BookmarkSaveInput } from './bookmarkTypes';
import { useBookmarkSave } from './BookmarkSaveContext';
import './PoiSheetHeaderActions.css';

export interface PoiSheetHeaderActionsProps {
    bookmarkInput?: BookmarkSaveInput;
    showBookmark?: boolean;
    onClose: () => void;
    closeAriaLabel?: string;
}

const PoiSheetHeaderActions: React.FC<PoiSheetHeaderActionsProps> = ({
    bookmarkInput,
    showBookmark = true,
    onClose,
    closeAriaLabel,
}) => {
    const { t } = useTranslation();
    const { openSave } = useBookmarkSave();

    const handleBookmark = useCallback(() => {
        if (bookmarkInput) openSave(bookmarkInput);
    }, [openSave, bookmarkInput]);

    return (
        <div className="poi-sheet-header-actions">
            {showBookmark && bookmarkInput ? (
            <button
                type="button"
                className="poi-sheet-header-actions__bookmark"
                onClick={handleBookmark}
                aria-label={t('bookmarks.bookmarkAria')}
            >
                <img
                    src={bookmarkFlagUrl}
                    alt=""
                    className="poi-sheet-header-actions__bookmark-icon"
                    width={20}
                    height={20}
                />
            </button>
            ) : null}
            <button
                type="button"
                className="poi-sheet-header-actions__close"
                onClick={onClose}
                aria-label={closeAriaLabel ?? t('common.close')}
            >
                <img
                    src={closeXUrl}
                    alt=""
                    className="poi-sheet-header-actions__close-img"
                    width={23}
                    height={23}
                />
            </button>
        </div>
    );
};

export default PoiSheetHeaderActions;
