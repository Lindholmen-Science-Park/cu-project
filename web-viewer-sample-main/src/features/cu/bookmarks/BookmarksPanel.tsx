import React, { useCallback, useEffect, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import bookmarksMenuIconUrl from '@icons/main_menu/Bookmarks.svg';
import { PersonWalkingIcon } from '@icons/FigmaIcons';
import { ExportCtaIcon, PanelCloseIcon, SettingsMenuListIcon } from '../controls/settings-icons/SettingsIcons';
import { BookmarkReorderIcon, BookmarkRibbonIcon } from './BookmarkIcons';
import ExportShareModal from '../controls/ExportShareModal';
import { useModalAccessibility } from '../../streaming/hooks/useModalAccessibility';
import { useSeatSheetForeground } from '../../streaming/hooks/useSeatSheetForeground';
import BookmarkCard from './BookmarkCard';
import BookmarkDragGhost from './BookmarkDragGhost';
import BookmarkDetailSheet from './BookmarkDetailSheet';
import EditBookmarkModal from './EditBookmarkModal';
import CreateBookmarkConfirmModal from './CreateBookmarkConfirmModal';
import { useBookmarks } from './useBookmarks';
import { useBookmarkReorder } from './useBookmarkReorder';
import { useBookmarkSave } from './BookmarkSaveContext';
import type { BookmarkEntry } from './bookmarkTypes';
import './BookmarksPanel.css';

interface BookmarksPanelProps {
    onClose: () => void;
    onBackToMenu: () => void;
    showCreateBookmarkButton?: boolean;
}

const BookmarksPanel: React.FC<BookmarksPanelProps> = ({
    onClose,
    onBackToMenu,
    showCreateBookmarkButton = false,
}) => {
    const { t, i18n } = useTranslation();
    const bookmarks = useBookmarks();
    const { saveCurrentViewBookmark } = useBookmarkSave();
    const dialogRef = useRef<HTMLDivElement>(null);
    const seatSheetForeground = useSeatSheetForeground();
    const [exportOpen, setExportOpen] = useState(false);
    const [createConfirmOpen, setCreateConfirmOpen] = useState(false);
    const [createSaveError, setCreateSaveError] = useState<string | null>(null);

    const [selectedBookmark, setSelectedBookmark] = useState<BookmarkEntry | null>(null);
    const [editingBookmark, setEditingBookmark] = useState<BookmarkEntry | null>(null);

    const {
        isReorderMode,
        enterReorderMode,
        exitReorderMode,
        draggingId,
        dropIndicator,
        dragGhost,
        liveMessage,
        handleMoveEarlier,
        handleMoveLater,
        handleReorderPointerDown,
    } = useBookmarkReorder(bookmarks);

    useEffect(() => {
        if (!selectedBookmark) return;
        const updated = bookmarks.find((b) => b.id === selectedBookmark.id);
        if (updated) setSelectedBookmark(updated);
        else setSelectedBookmark(null);
    }, [bookmarks, selectedBookmark?.id]);

    useModalAccessibility(dialogRef, {
        enabled: !editingBookmark && !exportOpen && !createConfirmOpen,
    });

    const handleNavigateAway = useCallback(() => {
        setSelectedBookmark(null);
        setEditingBookmark(null);
        exitReorderMode();
        onClose();
    }, [onClose, exitReorderMode]);

    const handleEnterReorder = useCallback(() => {
        setSelectedBookmark(null);
        enterReorderMode();
    }, [enterReorderMode]);

    const handleBackToMenu = useCallback(() => {
        setSelectedBookmark(null);
        setEditingBookmark(null);
        setCreateConfirmOpen(false);
        setCreateSaveError(null);
        onBackToMenu();
    }, [onBackToMenu]);

    const handleOpenCreateConfirm = useCallback(() => {
        setCreateSaveError(null);
        setCreateConfirmOpen(true);
    }, []);

    const handleCancelCreateConfirm = useCallback(() => {
        setCreateConfirmOpen(false);
        setCreateSaveError(null);
    }, []);

    const handleConfirmCreateBookmark = useCallback(
        (name: string) => {
            const ok = saveCurrentViewBookmark(name);
            if (ok) {
                setCreateConfirmOpen(false);
                setCreateSaveError(null);
                return;
            }
            setCreateSaveError(t('bookmarks.saveErrorNoLocation'));
        },
        [saveCurrentViewBookmark, t],
    );

    useEffect(() => {
        const onKey = (e: KeyboardEvent) => {
            if (e.key !== 'Escape') return;
            if (exportOpen) {
                setExportOpen(false);
                e.stopPropagation();
                return;
            }
            if (createConfirmOpen) {
                handleCancelCreateConfirm();
                e.stopPropagation();
                return;
            }
            if (editingBookmark) return;
            if (selectedBookmark) {
                setSelectedBookmark(null);
                e.stopPropagation();
                return;
            }
            if (isReorderMode) {
                exitReorderMode();
                e.stopPropagation();
                return;
            }
            onClose();
            e.stopPropagation();
        };
        window.addEventListener('keydown', onKey);
        return () => window.removeEventListener('keydown', onKey);
    }, [editingBookmark, selectedBookmark, isReorderMode, exitReorderMode, exportOpen, createConfirmOpen, handleCancelCreateConfirm, onClose]);

    const hasBookmarks = bookmarks.length > 0;
    const hasSelection = selectedBookmark !== null;
    const sheetOpen = hasSelection && editingBookmark === null && !exportOpen && !createConfirmOpen;
    const bookmarksBackgroundInert = seatSheetForeground || exportOpen || createConfirmOpen;
    const showFooterActions = hasBookmarks;
    const showEmptyCreateButton = showCreateBookmarkButton && !hasBookmarks && !isReorderMode;
    const languageCode = i18n.language.split('-')[0];
    const liveRegionId = 'bkm-reorder-live';

    return (
        <>
            {dragGhost ? <BookmarkDragGhost ghost={dragGhost} /> : null}
            {!createConfirmOpen ? (
            <div
                ref={dialogRef}
                id="cu-bookmarks-dialog"
                role="dialog"
                aria-modal={exportOpen || Boolean(editingBookmark) ? undefined : true}
                aria-labelledby="cu-bookmarks-panel-title"
                aria-hidden={bookmarksBackgroundInert ? true : undefined}
                inert={bookmarksBackgroundInert ? true : undefined}
            >
                <div
                    className={`bkm-panel-frost${hasSelection ? ' bkm-panel-frost--detail-open' : ''}`}
                    onClick={onClose}
                >
                <header className="bkm-panel-header-bar" onClick={(e) => e.stopPropagation()}>
                    <div className="bkm-panel-header-inner">
                        <h1 className="cu-panel-h1-title bkm-panel-title" id="cu-bookmarks-panel-title">
                            {t('bookmarks.panelTitle')}
                        </h1>
                        <button
                            type="button"
                            className="cu-hamburger cu-settings-header-hamburger"
                            title={t('settings.backToQuickActions')}
                            aria-label={t('settings.backToControlsMenu')}
                            onClick={(e) => {
                                e.stopPropagation();
                                handleBackToMenu();
                            }}
                        >
                            <SettingsMenuListIcon />
                        </button>
                    </div>
                </header>

                <div className="bkm-panel-scroll" onClick={(e) => e.stopPropagation()}>
                    <div className="bkm-panel-inner">
                        {hasBookmarks && !isReorderMode ? (
                            <button
                                type="button"
                                className="bkm-panel-reorder-pill"
                                onClick={handleEnterReorder}
                            >
                                <span className="bkm-panel-reorder-label">{t('bookmarks.reorderAction')}</span>
                                <BookmarkReorderIcon width={20} height={20} aria-hidden />
                            </button>
                        ) : null}

                        {hasBookmarks && isReorderMode ? (
                            <div className="bkm-panel-reorder-banner" role="status">
                                <span className="bkm-panel-reorder-label">{t('bookmarks.reorderAction')}</span>
                                <button
                                    type="button"
                                    className="bkm-panel-reorder-exit"
                                    onClick={exitReorderMode}
                                    aria-label={t('bookmarks.reorderExitAria')}
                                >
                                    <PanelCloseIcon style={{ width: 20, height: 20 }} aria-hidden />
                                </button>
                            </div>
                        ) : null}

                        <p id={liveRegionId} className="bkm-panel-live" aria-live="polite">
                            {liveMessage}
                        </p>

                        {!hasBookmarks ? (
                            <div className="bkm-panel-empty">
                                <img
                                    src={bookmarksMenuIconUrl}
                                    alt=""
                                    className="bkm-panel-empty__icon"
                                    width={80}
                                    height={80}
                                />
                                <div className="bkm-panel-empty__copy">
                                    <h2 className="bkm-panel-empty__title">{t('bookmarks.emptyTitle')}</h2>
                                    <p className="bkm-panel-empty__body">{t('bookmarks.emptyBody')}</p>
                                </div>
                                <div className="bkm-panel-empty__actions">
                                    {showEmptyCreateButton ? (
                                        <button
                                            type="button"
                                            className="cu-primary-pill-btn bkm-panel-empty__cta bkm-panel-create"
                                            onClick={handleOpenCreateConfirm}
                                        >
                                            <BookmarkRibbonIcon width={24} height={24} aria-hidden />
                                            <span>{t('bookmarks.createBookmark')}</span>
                                        </button>
                                    ) : null}
                                    <button
                                        type="button"
                                        className="cu-primary-pill-btn bkm-panel-empty__cta"
                                        onClick={onClose}
                                    >
                                        <PersonWalkingIcon className="bkm-panel-empty__cta-icon" width={22} height={22} />
                                        {t('bookmarks.startExploring')}
                                    </button>
                                </div>
                            </div>
                        ) : (
                            <ul className="bkm-panel-grid" aria-label={t('bookmarks.panelTitle')}>
                                {bookmarks.map((bookmark, index) => (
                                    <li key={bookmark.id} className="bkm-panel-grid__item">
                                        <BookmarkCard
                                            bookmark={bookmark}
                                            index={index}
                                            total={bookmarks.length}
                                            isReorderMode={isReorderMode}
                                            isDragging={draggingId === bookmark.id}
                                            isSelected={selectedBookmark?.id === bookmark.id}
                                            dropSide={
                                                dropIndicator?.targetId === bookmark.id
                                                    ? dropIndicator.side
                                                    : null
                                            }
                                            onOpen={() => setSelectedBookmark(bookmark)}
                                            onMoveEarlier={() => handleMoveEarlier(bookmark.id)}
                                            onMoveLater={() => handleMoveLater(bookmark.id)}
                                            onReorderPointerDown={handleReorderPointerDown}
                                        />
                                    </li>
                                ))}
                            </ul>
                        )}
                    </div>
                </div>

                {showFooterActions ? (
                    <div className="bkm-panel-export-wrap" onClick={(e) => e.stopPropagation()}>
                        {showCreateBookmarkButton && !isReorderMode ? (
                            <button
                                type="button"
                                className="cu-primary-pill-btn bkm-panel-export bkm-panel-create"
                                onClick={handleOpenCreateConfirm}
                            >
                                <BookmarkRibbonIcon width={24} height={24} aria-hidden />
                                <span>{t('bookmarks.createBookmark')}</span>
                            </button>
                        ) : null}
                        {hasBookmarks ? (
                            <button
                                type="button"
                                className="cu-primary-pill-btn bkm-panel-export"
                                onClick={() => setExportOpen(true)}
                            >
                                <ExportCtaIcon />
                                <span>{t('bookmarks.exportLabel')}</span>
                            </button>
                        ) : null}
                    </div>
                ) : null}
            </div>

                {sheetOpen && selectedBookmark ? (
                    <BookmarkDetailSheet
                        bookmark={selectedBookmark}
                        onClose={() => setSelectedBookmark(null)}
                        onEdit={() => setEditingBookmark(selectedBookmark)}
                        onNavigate={handleNavigateAway}
                    />
                ) : null}
            </div>
            ) : null}

            <CreateBookmarkConfirmModal
                open={createConfirmOpen}
                saveError={createSaveError}
                onCancel={handleCancelCreateConfirm}
                onConfirm={handleConfirmCreateBookmark}
            />

            {exportOpen ? (
                <ExportShareModal
                    variant="bookmarks"
                    languageCode={languageCode}
                    onClose={() => setExportOpen(false)}
                />
            ) : null}

            <EditBookmarkModal
                bookmark={editingBookmark}
                onClose={() => setEditingBookmark(null)}
                onDeleted={() => {
                    setSelectedBookmark(null);
                    setEditingBookmark(null);
                }}
            />
        </>
    );
};

export default BookmarksPanel;
