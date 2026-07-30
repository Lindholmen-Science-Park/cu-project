import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import type { PointerEvent as ReactPointerEvent } from 'react';
import { useTranslation } from 'react-i18next';
import type { BookmarkDragGhostState } from './BookmarkDragGhost';
import { reorderBookmarks } from './bookmarkStorage';
import { moveIdEarlier, moveIdLater, moveIdRelativeTo, type ReorderInsertSide } from './reorderList';
import type { BookmarkEntry } from './bookmarkTypes';

const POINTER_DRAG_THRESHOLD_PX = 8;

type DropIndicator = { targetId: string; side: ReorderInsertSide };

export function useBookmarkReorder(bookmarks: BookmarkEntry[]) {
    const { t } = useTranslation();

    const [isReorderMode, setIsReorderMode] = useState(false);
    const [draggingId, setDraggingId] = useState<string | null>(null);
    const [dropIndicator, setDropIndicator] = useState<DropIndicator | null>(null);
    const [dragGhost, setDragGhost] = useState<BookmarkDragGhostState | null>(null);
    const [liveMessage, setLiveMessage] = useState('');

    const pointerDragRef = useRef<{
        id: string;
        x: number;
        y: number;
        offsetX: number;
        offsetY: number;
        width: number;
    } | null>(null);
    const draggingIdRef = useRef<string | null>(null);
    const dropIndicatorRef = useRef<DropIndicator | null>(null);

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

    const commitDrop = useCallback(
        (sourceId: string, targetId: string, side: ReorderInsertSide) => {
            if (sourceId === targetId) return;
            const entry = bookmarks.find((b) => b.id === sourceId);
            applyOrder(moveIdRelativeTo(orderedIds, sourceId, targetId, side), entry);
        },
        [orderedIds, bookmarks, applyOrder],
    );

    const clearPointerDrag = useCallback(() => {
        pointerDragRef.current = null;
        draggingIdRef.current = null;
        dropIndicatorRef.current = null;
        setDraggingId(null);
        setDropIndicator(null);
        setDragGhost(null);
    }, []);

    const exitReorderMode = useCallback(() => {
        setIsReorderMode(false);
    }, []);

    const handleReorderPointerDown = useCallback((id: string, e: ReactPointerEvent) => {
        const target = e.target as HTMLElement;
        if (target.closest('.bkm-card__reorder-arrow')) return;
        const card = e.currentTarget as HTMLElement;
        const rect = card.getBoundingClientRect();
        pointerDragRef.current = {
            id,
            x: e.clientX,
            y: e.clientY,
            offsetX: e.clientX - rect.left,
            offsetY: e.clientY - rect.top,
            width: rect.width,
        };
    }, []);

    useEffect(() => {
        if (!isReorderMode) {
            clearPointerDrag();
            return;
        }

        const resolveDropIndicator = (
            clientX: number,
            clientY: number,
            activeId: string,
        ): DropIndicator | null => {
            const el = document.elementFromPoint(clientX, clientY);
            const card = el?.closest('[data-bkm-id]') as HTMLElement | null;
            if (!card) return null;
            const targetId = card.getAttribute('data-bkm-id');
            if (!targetId || targetId === activeId) return null;
            const rect = card.getBoundingClientRect();
            const side: ReorderInsertSide =
                clientX < rect.left + rect.width / 2 ? 'before' : 'after';
            return { targetId, side };
        };

        const indicatorsEqual = (a: DropIndicator | null, b: DropIndicator | null) =>
            a?.targetId === b?.targetId && a?.side === b?.side;

        const finishPointerDrag = () => {
            const activeId = draggingIdRef.current;
            const indicator = dropIndicatorRef.current;
            pointerDragRef.current = null;
            draggingIdRef.current = null;
            dropIndicatorRef.current = null;
            setDraggingId(null);
            setDropIndicator(null);
            setDragGhost(null);
            if (activeId && indicator) {
                commitDrop(activeId, indicator.targetId, indicator.side);
            }
        };

        const onPointerMove = (e: PointerEvent) => {
            const start = pointerDragRef.current;
            if (!start) return;

            const dx = e.clientX - start.x;
            const dy = e.clientY - start.y;

            if (
                !draggingIdRef.current &&
                dx * dx + dy * dy < POINTER_DRAG_THRESHOLD_PX * POINTER_DRAG_THRESHOLD_PX
            ) {
                return;
            }

            if (!draggingIdRef.current) {
                const entry = bookmarks.find((b) => b.id === start.id);
                if (!entry) return;
                draggingIdRef.current = start.id;
                setDraggingId(start.id);
                setDragGhost({
                    bookmark: entry,
                    x: e.clientX - start.offsetX,
                    y: e.clientY - start.offsetY,
                    width: start.width,
                    offsetX: start.offsetX,
                    offsetY: start.offsetY,
                });
            } else {
                setDragGhost((g) =>
                    g
                        ? {
                              ...g,
                              x: e.clientX - g.offsetX,
                              y: e.clientY - g.offsetY,
                          }
                        : null,
                );
            }

            const activeId = draggingIdRef.current;
            const nextIndicator = resolveDropIndicator(e.clientX, e.clientY, activeId);
            if (!indicatorsEqual(dropIndicatorRef.current, nextIndicator)) {
                dropIndicatorRef.current = nextIndicator;
                setDropIndicator(nextIndicator);
            }
        };

        const onPointerUp = () => finishPointerDrag();
        const onPointerCancel = () => finishPointerDrag();

        window.addEventListener('pointermove', onPointerMove);
        window.addEventListener('pointerup', onPointerUp);
        window.addEventListener('pointercancel', onPointerCancel);
        return () => {
            window.removeEventListener('pointermove', onPointerMove);
            window.removeEventListener('pointerup', onPointerUp);
            window.removeEventListener('pointercancel', onPointerCancel);
        };
    }, [isReorderMode, commitDrop, clearPointerDrag, bookmarks]);

    return {
        isReorderMode,
        enterReorderMode: () => setIsReorderMode(true),
        exitReorderMode,
        draggingId,
        dropIndicator,
        dragGhost,
        liveMessage,
        handleMoveEarlier,
        handleMoveLater,
        handleReorderPointerDown,
    };
}
