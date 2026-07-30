import React from 'react';

interface BookmarkReorderArrowsProps {
    canMoveEarlier: boolean;
    canMoveLater: boolean;
    earlierLabel: string;
    laterLabel: string;
    onEarlier: () => void;
    onLater: () => void;
}

const ChevronLeft: React.FC = () => (
    <svg width="14" height="14" viewBox="0 0 14 14" fill="none" aria-hidden>
        <path
            d="M9 2L4 7L9 12"
            stroke="currentColor"
            strokeWidth="2"
            strokeLinecap="round"
            strokeLinejoin="round"
        />
    </svg>
);

const ChevronRight: React.FC = () => (
    <svg width="14" height="14" viewBox="0 0 14 14" fill="none" aria-hidden>
        <path
            d="M5 2L10 7L5 12"
            stroke="currentColor"
            strokeWidth="2"
            strokeLinecap="round"
            strokeLinejoin="round"
        />
    </svg>
);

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
            <ChevronLeft />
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
            <ChevronRight />
        </button>
    </div>
);

export default BookmarkReorderArrows;
