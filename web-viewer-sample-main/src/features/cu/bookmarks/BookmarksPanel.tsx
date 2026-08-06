import React, { useCallback, useEffect, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import bookmarksMenuIconUrl from '@icons/main_menu/Bookmarks.svg';
import walkIconUrl from '@icons/seat-navigation/PersonSimpleWalk.svg';
import exportSettingsIcon from '@icons/settings/export_icon.svg';
import { PanelCloseIcon, SettingsMenuListIcon } from '../controls/settings-icons/SettingsIcons';
import { BookmarkReorderIcon } from './BookmarkIcons';
import ExportShareModal from '../controls/ExportShareModal';
import { useModalAccessibility } from '../../streaming/hooks/useModalAccessibility';
import { useSeatSheetForeground } from '../../streaming/hooks/useSeatSheetForeground';
import BookmarkCard from './BookmarkCard';
import BookmarkDragGhost from './BookmarkDragGhost';
import BookmarkDetailSheet from './BookmarkDetailSheet';
import EditBookmarkModal from './EditBookmarkModal';
import { useBookmarks } from './useBookmarks';
import { useBookmarkReorder } from './useBookmarkReorder';
import type { BookmarkEntry } from './bookmarkTypes';
import './BookmarksPanel.css';

interface BookmarksPanelProps {
    onClose: () => void;
    onBackToMenu: () => void;
}

const BookmarksPanel: React.FC<BookmarksPanelProps> = ({ onClose, onBackToMenu }) => {
    const { t, i18n } = useTranslation();
    const bookmarks = useBookmarks();
    const dialogRef = useRef<HTMLDivElement>(null);
    const seatSheetForeground = useSeatSheetForeground();
    const [exportOpen, setExportOpen] = useState(false);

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
        enabled: !selectedBookmark && !editingBookmark && !exportOpen,
    });

    const handleNavigateAway = useCallback(() => {
        setSelectedBookmark(null);
        setEditingBookmark(null);
        exitReorderMode();
        onClose();
    }, [onClose, exitReorderMode]);

    useEffect(() => {
        const onKey = (e: KeyboardEvent) => {
            if (e.key !== 'Escape') return;
            if (exportOpen) {
                setExportOpen(false);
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
    }, [editingBookmark, selectedBookmark, isReorderMode, exitReorderMode, exportOpen, onClose]);

    const hasBookmarks = bookmarks.length > 0;
    const bookmarksBackgroundInert = seatSheetForeground || exportOpen;
    const languageCode = i18n.language.split('-')[0];
    const liveRegionId = 'bkm-reorder-live';

    return (
        <>
            {dragGhost ? <BookmarkDragGhost ghost={dragGhost} /> : null}
            <div
                ref={dialogRef}
                id="cu-bookmarks-dialog"
                className="bkm-panel-frost"
                role="dialog"
                aria-modal={exportOpen ? undefined : true}
                aria-labelledby="cu-bookmarks-panel-title"
                aria-hidden={bookmarksBackgroundInert ? true : undefined}
                inert={bookmarksBackgroundInert ? true : undefined}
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
                                onBackToMenu();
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
                                onClick={enterReorderMode}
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
                                <button
                                    type="button"
                                    className="bkm-panel-empty__cta"
                                    onClick={onClose}
                                >
                                    <span
                                        className="bkm-panel-empty__cta-icon"
                                        style={{
                                            WebkitMaskImage: `url(${walkIconUrl})`,
                                            maskImage: `url(${walkIconUrl})`,
                                        }}
                                        aria-hidden
                                    />
                                    {t('bookmarks.startExploring')}
                                </button>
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

                {hasBookmarks ? (
                    <div className="bkm-panel-export-wrap" onClick={(e) => e.stopPropagation()}>
                        <button
                            type="button"
                            className="bkm-panel-export"
                            onClick={() => setExportOpen(true)}
                        >
                            <img
                                src={exportSettingsIcon}
                                alt=""
                                className="bkm-panel-export-icon"
                                width={24}
                                height={24}
                                aria-hidden
                            />
                            <span>{t('bookmarks.exportLabel')}</span>
                        </button>
                    </div>
                ) : null}
            </div>

            {exportOpen ? (
                <ExportShareModal
                    variant="bookmarks"
                    languageCode={languageCode}
                    onClose={() => setExportOpen(false)}
                />
            ) : null}

            {selectedBookmark && !editingBookmark ? (
                <>
                    <div className="bkm-panel-backdrop-dim" aria-hidden />
                    <BookmarkDetailSheet
                        bookmark={selectedBookmark}
                        onClose={() => setSelectedBookmark(null)}
                        onEdit={() => {
                            setEditingBookmark(selectedBookmark);
                        }}
                        onNavigate={handleNavigateAway}
                    />
                </>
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
