import React from 'react';
import { BookmarkArrowLeftIcon, BookmarkArrowRightIcon } from './BookmarkIcons';

interface BookmarkReorderArrowsProps {
    canMoveEarlier: boolean;
    canMoveLater: boolean;
    earlierLabel: string;
    laterLabel: string;
    onEarlier: () => void;
    onLater: () => void;
}

const BookmarkReorderArrows: React.FC<BookmarkReorderArrowsProps> = ({
    canMoveEarlier,
    canMoveLater,
    earlierLabel,
    laterLabel,
    onEarlier,
    onLater,
}) => (
    <div className="bkm-card__reorder-arrows">
        <button
            type="button"
            className="bkm-card__reorder-arrow bkm-card__reorder-arrow--prev"
            disabled={!canMoveEarlier}
            aria-label={earlierLabel}
            draggable={false}
            onDragStart={(e) => e.preventDefault()}
            onClick={(e) => {
                e.stopPropagation();
                onEarlier();
            }}
        >
            <BookmarkArrowLeftIcon aria-hidden />
        </button>
        <button
            type="button"
            className="bkm-card__reorder-arrow bkm-card__reorder-arrow--next"
            disabled={!canMoveLater}
            aria-label={laterLabel}
            draggable={false}
            onDragStart={(e) => e.preventDefault()}
            onClick={(e) => {
                e.stopPropagation();
                onLater();
            }}
        >
            <BookmarkArrowRightIcon aria-hidden />
        </button>
    </div>
);

export default BookmarkReorderArrows;
