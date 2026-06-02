import React, { useCallback } from 'react';
import { useTranslation } from 'react-i18next';
import bookmarkFlagUrl from '@icons/bookmarks/bookmark_flag.svg';
import bookmarkReorderUrl from '@icons/bookmarks/bookmark_reorder.svg';
import pinScandinaviumUrl from '@icons/map-markers/Pin_scandinavium.svg';
import type { BookmarkEntry } from './bookmarkTypes';
import { getBookmarkLocationName } from './bookmarkStorage';
import BookmarkReorderArrows from './BookmarkReorderArrows';

export interface BookmarkCardProps {
    bookmark: BookmarkEntry;
    index: number;
    total: number;
    isReorderMode: boolean;
    isDragging: boolean;
    onOpen: () => void;
    onMoveEarlier: () => void;
    onMoveLater: () => void;
    onDragStart: (id: string) => void;
    onDragEnd: () => void;
    onDragOver: (id: string) => void;
    onDrop: (id: string) => void;
}

const BookmarkCard: React.FC<BookmarkCardProps> = ({
    bookmark,
    index,
    total,
    isReorderMode,
    isDragging,
    onOpen,
    onMoveEarlier,
    onMoveLater,
    onDragStart,
    onDragEnd,
    onDragOver,
    onDrop,
}) => {
    const { t } = useTranslation();
    const locationName = getBookmarkLocationName(bookmark);
    const canMoveEarlier = index > 0;
    const canMoveLater = index < total - 1;

    const handleDragStart = useCallback(
        (e: React.DragEvent) => {
            e.dataTransfer.effectAllowed = 'move';
            e.dataTransfer.setData('text/plain', bookmark.id);
            onDragStart(bookmark.id);
        },
        [bookmark.id, onDragStart],
    );

    const handleDragOver = useCallback(
        (e: React.DragEvent) => {
            e.preventDefault();
            e.dataTransfer.dropEffect = 'move';
            onDragOver(bookmark.id);
        },
        [bookmark.id, onDragOver],
    );

    const handleDrop = useCallback(
        (e: React.DragEvent) => {
            e.preventDefault();
            onDrop(bookmark.id);
        },
        [bookmark.id, onDrop],
    );

    const media = (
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
            {isReorderMode ? (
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
    );

    const body = (
        <div className="bkm-card__body">
            <div className="bkm-card__title-row">
                {isReorderMode ? (
                    <div
                        role="button"
                        tabIndex={0}
                        className="bkm-card__drag-handle"
                        aria-label={t('bookmarks.reorderDragHandleAria', { name: bookmark.name })}
                        onKeyDown={(e) => {
                            if (e.key === 'ArrowLeft' && canMoveEarlier) {
                                e.preventDefault();
                                onMoveEarlier();
                            } else if (e.key === 'ArrowRight' && canMoveLater) {
                                e.preventDefault();
                                onMoveLater();
                            } else if (e.key === 'Enter' || e.key === ' ') {
                                e.preventDefault();
                            }
                        }}
                    >
                        <img src={bookmarkReorderUrl} alt="" width={20} height={20} draggable={false} />
                    </div>
                ) : null}
                <span className="bkm-card__title">{bookmark.name}</span>
            </div>
            <div className="bkm-card__location">
                <img src={pinScandinaviumUrl} alt="" width={14} height={14} />
                <span>{locationName}</span>
            </div>
        </div>
    );

    if (isReorderMode) {
        return (
            <article
                className={`bkm-card bkm-card--reorder${isDragging ? ' bkm-card--dragging' : ''}`}
                draggable
                onDragStart={handleDragStart}
                onDragEnd={onDragEnd}
                onDragOver={handleDragOver}
                onDrop={handleDrop}
            >
                {media}
                {body}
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
            {media}
            {body}
        </button>
    );
};

export default BookmarkCard;
