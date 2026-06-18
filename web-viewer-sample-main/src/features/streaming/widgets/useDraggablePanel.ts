import { useCallback, useEffect, useRef, useState } from 'react';

export interface PanelPosition {
    x: number;
    y: number;
}

interface UseDraggablePanelOptions {
    storageKey: string;
    getDefaultPosition: () => PanelPosition;
    /** Measured panel size for viewport clamping (updated on mount / resize). */
    panelWidth?: number;
    panelHeight?: number;
}

function readSavedPosition(key: string): PanelPosition | null {
    try {
        const raw = sessionStorage.getItem(key);
        if (!raw) return null;
        const parsed = JSON.parse(raw) as PanelPosition;
        if (typeof parsed?.x === 'number' && typeof parsed?.y === 'number') {
            return parsed;
        }
    } catch {
        /* ignore */
    }
    return null;
}

function clampPosition(
    pos: PanelPosition,
    panelW: number,
    panelH: number,
): PanelPosition {
    const margin = 8;
    const maxX = Math.max(margin, window.innerWidth - panelW - margin);
    const maxY = Math.max(margin, window.innerHeight - panelH - margin);
    return {
        x: Math.min(Math.max(margin, pos.x), maxX),
        y: Math.min(Math.max(margin, pos.y), maxY),
    };
}

export function useDraggablePanel({
    storageKey,
    getDefaultPosition,
    panelWidth = 520,
    panelHeight = 180,
}: UseDraggablePanelOptions) {
    const [pos, setPos] = useState<PanelPosition>(() => (
        readSavedPosition(storageKey) ?? getDefaultPosition()
    ));
    const [dragging, setDragging] = useState(false);
    const panelRef = useRef<HTMLDivElement | null>(null);
    const dragStartRef = useRef({ pointerX: 0, pointerY: 0, posX: 0, posY: 0 });

    const clampToViewport = useCallback((next: PanelPosition) => {
        const el = panelRef.current;
        const w = el?.offsetWidth ?? panelWidth;
        const h = el?.offsetHeight ?? panelHeight;
        return clampPosition(next, w, h);
    }, [panelWidth, panelHeight]);

    useEffect(() => {
        const onResize = () => {
            setPos((prev) => clampToViewport(prev));
        };
        window.addEventListener('resize', onResize);
        return () => window.removeEventListener('resize', onResize);
    }, [clampToViewport]);

    useEffect(() => {
        if (!dragging) return;
        const onMove = (e: PointerEvent) => {
            const { pointerX, pointerY, posX, posY } = dragStartRef.current;
            const next = clampToViewport({
                x: posX + (e.clientX - pointerX),
                y: posY + (e.clientY - pointerY),
            });
            setPos(next);
        };
        const onUp = () => {
            setDragging(false);
            setPos((prev) => {
                const clamped = clampToViewport(prev);
                try {
                    sessionStorage.setItem(storageKey, JSON.stringify(clamped));
                } catch {
                    /* ignore */
                }
                return clamped;
            });
        };
        window.addEventListener('pointermove', onMove);
        window.addEventListener('pointerup', onUp);
        window.addEventListener('pointercancel', onUp);
        return () => {
            window.removeEventListener('pointermove', onMove);
            window.removeEventListener('pointerup', onUp);
            window.removeEventListener('pointercancel', onUp);
        };
    }, [dragging, clampToViewport, storageKey]);

    const onDragHandlePointerDown = useCallback((e: React.PointerEvent) => {
        if (e.button !== 0) return;
        if ((e.target as HTMLElement).closest('button, input, a')) return;
        e.preventDefault();
        (e.currentTarget as HTMLElement).setPointerCapture(e.pointerId);
        dragStartRef.current = {
            pointerX: e.clientX,
            pointerY: e.clientY,
            posX: pos.x,
            posY: pos.y,
        };
        setDragging(true);
    }, [pos.x, pos.y]);

    return {
        panelRef,
        pos,
        dragging,
        onDragHandlePointerDown,
    };
}

export function crowdDensityTimelineDefaultPosition(): PanelPosition {
    const vw = typeof window !== 'undefined' ? window.innerWidth : 800;
    const vh = typeof window !== 'undefined' ? window.innerHeight : 600;
    const panelW = Math.min(vw * 0.92, 520);
    return {
        x: Math.max(8, vw - panelW - 16),
        y: Math.max(8, vh - 200),
    };
}
