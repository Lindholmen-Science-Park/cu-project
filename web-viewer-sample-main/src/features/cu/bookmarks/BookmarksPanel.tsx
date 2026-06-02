import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import bookmarksMenuIconUrl from '@icons/main_menu/Bookmarks.svg';
import walkIconUrl from '@icons/seat-navigation/PersonSimpleWalk.svg';
import bookmarkReorderUrl from '@icons/bookmarks/bookmark_reorder.svg';
import bookmarkExportUrl from '@icons/bookmarks/bookmark_export.svg';
import closeXUrl from '@icons/restrooms/close-x.svg';
import { SettingsMenuListIcon } from '../controls/settings-icons/SettingsIcons';
import { useModalAccessibility } from '../../streaming/hooks/useModalAccessibility';
import { useSeatSheetForeground } from '../../streaming/hooks/useSeatSheetForeground';
import BookmarkCard from './BookmarkCard';
import BookmarkDetailSheet from './BookmarkDetailSheet';
import EditBookmarkModal from './EditBookmarkModal';
import { useBookmarks } from './useBookmarks';
import { reorderBookmarks } from './bookmarkStorage';
import { moveIdEarlier, moveIdLater, moveIdInOrder } from './reorderList';
import type { BookmarkEntry } from './bookmarkTypes';
import './BookmarksPanel.css';

interface BookmarksPanelProps {
    onClose: () => void;
    onBackToMenu: () => void;
}

const BookmarksPanel: React.FC<BookmarksPanelProps> = ({ onClose, onBackToMenu }) => {
    const { t } = useTranslation();
    const bookmarks = useBookmarks();
    const dialogRef = useRef<HTMLDivElement>(null);
    const seatSheetForeground = useSeatSheetForeground();

    const [isReorderMode, setIsReorderMode] = useState(false);
    const [selectedBookmark, setSelectedBookmark] = useState<BookmarkEntry | null>(null);
    const [editingBookmark, setEditingBookmark] = useState<BookmarkEntry | null>(null);
    const [draggingId, setDraggingId] = useState<string | null>(null);
    const [liveMessage, setLiveMessage] = useState('');

    useEffect(() => {
        if (!selectedBookmark) return;
        const updated = bookmarks.find((b) => b.id === selectedBookmark.id);
        if (updated) setSelectedBookmark(updated);
        else setSelectedBookmark(null);
    }, [bookmarks, selectedBookmark?.id]);

    useModalAccessibility(dialogRef, { enabled: !selectedBookmark && !editingBookmark });

    const orderedIds = useMemo(() => bookmarks.map((b) => b.id), [bookmarks]);

    const announcePosition = useCallback(
        (entry: BookmarkEntry) => {
            const index = bookmarks.findIndex((b) => b.id === entry.id);
            if (index < 0) return;
            setLiveMessage(
                t('bookmarks.reorderMoved', {
                    name: entry.name,
                    position: index + 1,
                    total: bookmarks.length,
                }),
            );
        },
        [bookmarks, t],
    );

    const applyOrder = useCallback(
        (nextIds: string[], focusEntry?: BookmarkEntry) => {
            if (nextIds.join(',') === orderedIds.join(',')) return;
            reorderBookmarks(nextIds);
            if (focusEntry) {
                requestAnimationFrame(() => announcePosition(focusEntry));
            }
        },
        [orderedIds, announcePosition],
    );

    const handleMoveEarlier = useCallback(
        (id: string) => {
            const entry = bookmarks.find((b) => b.id === id);
            if (!entry) return;
            applyOrder(moveIdEarlier(orderedIds, id), entry);
        },
        [bookmarks, orderedIds, applyOrder],
    );

    const handleMoveLater = useCallback(
        (id: string) => {
            const entry = bookmarks.find((b) => b.id === id);
            if (!entry) return;
            applyOrder(moveIdLater(orderedIds, id), entry);
        },
        [bookmarks, orderedIds, applyOrder],
    );

    const handleDrop = useCallback(
        (targetId: string) => {
            if (!draggingId || draggingId === targetId) {
                setDraggingId(null);
                return;
            }
            const from = orderedIds.indexOf(draggingId);
            const to = orderedIds.indexOf(targetId);
            if (from < 0 || to < 0) return;
            const entry = bookmarks.find((b) => b.id === draggingId);
            applyOrder(moveIdInOrder(orderedIds, from, to), entry);
            setDraggingId(null);
        },
        [draggingId, orderedIds, bookmarks, applyOrder],
    );

    const handleNavigateAway = useCallback(() => {
        setSelectedBookmark(null);
        setEditingBookmark(null);
        setIsReorderMode(false);
        onClose();
    }, [onClose]);

    useEffect(() => {
        const onKey = (e: KeyboardEvent) => {
            if (e.key !== 'Escape') return;
            if (editingBookmark) return;
            if (selectedBookmark) {
                setSelectedBookmark(null);
                e.stopPropagation();
                return;
            }
            if (isReorderMode) {
                setIsReorderMode(false);
                e.stopPropagation();
                return;
            }
        };
        window.addEventListener('keydown', onKey);
        return () => window.removeEventListener('keydown', onKey);
    }, [editingBookmark, selectedBookmark, isReorderMode]);

    const hasBookmarks = bookmarks.length > 0;
    const exportDescId = 'bkm-export-coming-soon-hint';
    const liveRegionId = 'bkm-reorder-live';

    return (
        <>
            <div
                ref={dialogRef}
                id="cu-bookmarks-dialog"
                className="bkm-panel-frost"
                role="dialog"
                aria-modal="true"
                aria-labelledby="cu-bookmarks-panel-title"
                aria-hidden={seatSheetForeground ? true : undefined}
                inert={seatSheetForeground ? true : undefined}
                onClick={onClose}
            >
                <header className="bkm-panel-header-bar" onClick={(e) => e.stopPropagation()}>
                    <div className="bkm-panel-header-inner">
                        <h1 className="bkm-panel-title" id="cu-bookmarks-panel-title">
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
                                onClick={() => setIsReorderMode(true)}
                            >
                                <span>{t('bookmarks.reorderAction')}</span>
                                <img src={bookmarkReorderUrl} alt="" width={20} height={20} />
                            </button>
                        ) : null}

                        {hasBookmarks && isReorderMode ? (
                            <div className="bkm-panel-reorder-banner" role="status">
                                <span>{t('bookmarks.reorderAction')}</span>
                                <button
                                    type="button"
                                    className="bkm-panel-reorder-exit"
                                    onClick={() => setIsReorderMode(false)}
                                    aria-label={t('bookmarks.reorderExitAria')}
                                >
                                    <img src={closeXUrl} alt="" width={20} height={20} />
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
                                            onOpen={() => setSelectedBookmark(bookmark)}
                                            onMoveEarlier={() => handleMoveEarlier(bookmark.id)}
                                            onMoveLater={() => handleMoveLater(bookmark.id)}
                                            onDragStart={setDraggingId}
                                            onDragEnd={() => setDraggingId(null)}
                                            onDragOver={() => {}}
                                            onDrop={handleDrop}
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
                            disabled
                            aria-disabled="true"
                            aria-describedby={exportDescId}
                        >
                            <img
                                src={bookmarkExportUrl}
                                alt=""
                                className="bkm-panel-export-icon"
                                width={22}
                                height={22}
                            />
                            <span>{t('bookmarks.exportLabel')}</span>
                        </button>
                        <span id={exportDescId} className="sr-only">
                            {t('bookmarks.exportComingSoon')}
                        </span>
                    </div>
                ) : null}
            </div>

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
