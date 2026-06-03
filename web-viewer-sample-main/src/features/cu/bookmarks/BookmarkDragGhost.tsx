import React from 'react';
import { createPortal } from 'react-dom';
import { BookmarkCardContent } from './BookmarkCard';
import type { BookmarkEntry } from './bookmarkTypes';

export interface BookmarkDragGhostState {
    bookmark: BookmarkEntry;
    x: number;
    y: number;
    width: number;
    height: number;
    offsetX: number;
    offsetY: number;
}

interface BookmarkDragGhostProps {
    ghost: BookmarkDragGhostState;
}

const BookmarkDragGhost: React.FC<BookmarkDragGhostProps> = ({ ghost }) =>
    createPortal(
        <div
            className="bkm-drag-ghost"
            style={{
                left: ghost.x,
                top: ghost.y,
                width: ghost.width,
            }}
            aria-hidden
        >
            <article className="bkm-card bkm-card--reorder bkm-card--ghost">
                <BookmarkCardContent bookmark={ghost.bookmark} showReorderHandle />
            </article>
        </div>,
        document.body,
    );

export default BookmarkDragGhost;
