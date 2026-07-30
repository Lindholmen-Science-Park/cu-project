import React, { useCallback } from 'react';
import { useTranslation } from 'react-i18next';
import bookmarkFlagUrl from '@icons/bookmarks/bookmark_flag.svg';
import bookmarkReorderUrl from '@icons/bookmarks/bookmark_reorder.svg';
import pinScandinaviumUrl from '@icons/map-markers/Pin_scandinavium.svg';
import type { BookmarkEntry } from './bookmarkTypes';
import type { ReorderInsertSide } from './reorderList';
import { getBookmarkLocationName } from './bookmarkStorage';
import BookmarkReorderArrows from './BookmarkReorderArrows';

export interface BookmarkCardContentProps {
    bookmark: BookmarkEntry;
    showReorderHandle?: boolean;
    showReorderArrows?: boolean;
    canMoveEarlier?: boolean;
    canMoveLater?: boolean;
    onMoveEarlier?: () => void;
    onMoveLater?: () => void;
}

/** Shared card chrome for browse, reorder, and drag ghost. */
export const BookmarkCardContent: React.FC<BookmarkCardContentProps> = ({
    bookmark,
    showReorderHandle = false,
    showReorderArrows = false,
    canMoveEarlier = false,
    canMoveLater = false,
    onMoveEarlier,
    onMoveLater,
}) => {
    const { t } = useTranslation();
    const locationName = getBookmarkLocationName(bookmark);

    return (
        <>
            <div className="bkm-card__media">
                {bookmark.thumbnailJpeg ? (
                    <img
                        src={bookmark.thumbnailJpeg}
                        alt=""
                        className="bkm-card__thumb"
                        draggable={false}
                    />
                ) : (
                    <div className="bkm-card__thumb-placeholder" aria-hidden />
                )}
                <img
                    src={bookmarkFlagUrl}
                    alt=""
                    className="bkm-card__ribbon"
                    width={20}
                    height={20}
                    draggable={false}
                />
                {showReorderArrows && onMoveEarlier && onMoveLater ? (
                    <BookmarkReorderArrows
                        canMoveEarlier={canMoveEarlier}
                        canMoveLater={canMoveLater}
                        earlierLabel={t('bookmarks.reorderMoveEarlier')}
                        laterLabel={t('bookmarks.reorderMoveLater')}
                        onEarlier={onMoveEarlier}
                        onLater={onMoveLater}
                    />
                ) : null}
            </div>
            <div className="bkm-card__body">
                <div className="bkm-card__title-row">
                    <span className="bkm-card__title">{bookmark.name}</span>
                    {showReorderHandle ? (
                        <div className="bkm-card__drag-handle" aria-hidden>
                            <img src={bookmarkReorderUrl} alt="" width={20} height={20} draggable={false} />
                        </div>
                    ) : null}
                </div>
                <div className="bkm-card__location">
                    <img src={pinScandinaviumUrl} alt="" width={14} height={14} />
                    <span>{locationName}</span>
                </div>
            </div>
        </>
    );
};

export interface BookmarkCardProps {
    bookmark: BookmarkEntry;
    index: number;
    total: number;
    isReorderMode: boolean;
    isDragging: boolean;
    dropSide: ReorderInsertSide | null;
    onOpen: () => void;
    onMoveEarlier: () => void;
    onMoveLater: () => void;
    onReorderPointerDown: (id: string, e: React.PointerEvent) => void;
}

const BookmarkCard: React.FC<BookmarkCardProps> = ({
    bookmark,
    index,
    total,
    isReorderMode,
    isDragging,
    dropSide,
    onOpen,
    onMoveEarlier,
    onMoveLater,
    onReorderPointerDown,
}) => {
    const { t } = useTranslation();
    const locationName = getBookmarkLocationName(bookmark);
    const canMoveEarlier = index > 0;
    const canMoveLater = index < total - 1;

    const handleReorderPointerDown = useCallback(
        (e: React.PointerEvent) => {
            if (e.button !== 0) return;
            onReorderPointerDown(bookmark.id, e);
        },
        [bookmark.id, onReorderPointerDown],
    );

    if (isReorderMode) {
        return (
            <article
                className={`bkm-card bkm-card--reorder${isDragging ? ' bkm-card--dragging' : ''}${dropSide === 'before' ? ' bkm-card--drop-before' : ''}${dropSide === 'after' ? ' bkm-card--drop-after' : ''}`}
                data-bkm-id={bookmark.id}
                tabIndex={0}
                aria-label={t('bookmarks.reorderDragHandleAria', { name: bookmark.name })}
                aria-grabbed={isDragging}
                onPointerDown={handleReorderPointerDown}
                onKeyDown={(e) => {
                    if (e.key === 'ArrowLeft' && canMoveEarlier) {
                        e.preventDefault();
                        onMoveEarlier();
                    } else if (e.key === 'ArrowRight' && canMoveLater) {
                        e.preventDefault();
                        onMoveLater();
                    }
                }}
            >
                <BookmarkCardContent
                    bookmark={bookmark}
                    showReorderHandle
                    showReorderArrows
                    canMoveEarlier={canMoveEarlier}
                    canMoveLater={canMoveLater}
                    onMoveEarlier={onMoveEarlier}
                    onMoveLater={onMoveLater}
                />
            </article>
        );
    }

    return (
        <button
            type="button"
            className="bkm-card bkm-card--browse"
            aria-label={t('bookmarks.cardAria', { name: bookmark.name, location: locationName })}
            onClick={onOpen}
        >
            <BookmarkCardContent bookmark={bookmark} />
        </button>
    );
};

export default BookmarkCard;
