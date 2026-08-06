import React, { useCallback, useMemo } from 'react';
import { useTranslation } from 'react-i18next';
import { PanelCloseIcon } from '../controls/settings-icons/SettingsIcons';
import { BookmarkRibbonIcon } from './BookmarkIcons';
import type { BookmarkSaveInput } from './bookmarkTypes';
import {
    bookmarkSaveInputsMatch,
    hasBookmarkForSaveInput,
} from './bookmarkStorage';
import { useBookmarkSave } from './BookmarkSaveContext';
import { useBookmarks } from './useBookmarks';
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
    const bookmarks = useBookmarks();
    const { openSave, saveModalOpen, pendingSaveInput } = useBookmarkSave();

    const isBookmarkSelected = useMemo(() => {
        if (!bookmarkInput) return false;
        if (hasBookmarkForSaveInput(bookmarks, bookmarkInput)) return true;
        return (
            saveModalOpen &&
            pendingSaveInput != null &&
            bookmarkSaveInputsMatch(pendingSaveInput, bookmarkInput)
        );
    }, [bookmarkInput, bookmarks, pendingSaveInput, saveModalOpen]);

    const handleBookmark = useCallback(() => {
        if (bookmarkInput) openSave(bookmarkInput);
    }, [openSave, bookmarkInput]);

    return (
        <div className="poi-sheet-header-actions">
            {showBookmark && bookmarkInput ? (
            <button
                type="button"
                className={
                    isBookmarkSelected
                        ? 'poi-sheet-header-actions__bookmark poi-sheet-header-actions__bookmark--selected'
                        : 'poi-sheet-header-actions__bookmark'
                }
                onClick={handleBookmark}
                aria-label={t('bookmarks.bookmarkAria')}
                aria-pressed={isBookmarkSelected}
            >
                <BookmarkRibbonIcon
                    className="poi-sheet-header-actions__bookmark-icon"
                    fit="contain"
                    width={20}
                    height={20}
                    aria-hidden
                />
            </button>
            ) : null}
            <button
                type="button"
                className="poi-sheet-header-actions__close"
                onClick={onClose}
                aria-label={closeAriaLabel ?? t('common.close')}
            >
                <PanelCloseIcon className="poi-sheet-header-actions__close-icon" aria-hidden />
            </button>
        </div>
    );
};

export default PoiSheetHeaderActions;
