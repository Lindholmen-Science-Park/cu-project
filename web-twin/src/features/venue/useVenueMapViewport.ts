import { useCallback, useEffect, useRef, useState, type KeyboardEvent as ReactKeyboardEvent } from 'react';

export const VENUE_ZOOM_MIN = 1;
export const VENUE_ZOOM_MAX = 4;
const VENUE_ZOOM_STEP = 1.25;
const TAP_SLOP_PX = 10;

type Point = { x: number; y: number };

type ViewportState = {
  scale: number;
  panX: number;
  panY: number;
};

function clamp(value: number, min: number, max: number): number {
  return Math.min(max, Math.max(min, value));
}

function clampScale(scale: number): number {
  return clamp(scale, VENUE_ZOOM_MIN, VENUE_ZOOM_MAX);
}

function clampPan(
  state: ViewportState,
  viewport: HTMLElement | null,
  world: HTMLElement | null,
): ViewportState {
  if (!viewport || !world || state.scale <= VENUE_ZOOM_MIN + 0.001) {
    return { scale: state.scale <= VENUE_ZOOM_MIN + 0.001 ? VENUE_ZOOM_MIN : state.scale, panX: 0, panY: 0 };
  }
  const extraX = Math.max(0, (world.offsetWidth * state.scale - viewport.clientWidth) / 2);
  const extraY = Math.max(0, (world.offsetHeight * state.scale - viewport.clientHeight) / 2);
  return {
    scale: state.scale,
    panX: clamp(state.panX, -extraX, extraX),
    panY: clamp(state.panY, -extraY, extraY),
  };
}

function zoomToward(
  prev: ViewportState,
  nextScale: number,
  clientX: number,
  clientY: number,
  viewport: HTMLElement,
  world: HTMLElement | null,
): ViewportState {
  const scale = clampScale(nextScale);
  const rect = viewport.getBoundingClientRect();
  const px = clientX - rect.left;
  const py = clientY - rect.top;
  const cx = rect.width / 2;
  const cy = rect.height / 2;
  const wx = (px - cx - prev.panX) / prev.scale;
  const wy = (py - cy - prev.panY) / prev.scale;
  return clampPan(
    {
      scale,
      panX: px - cx - wx * scale,
      panY: py - cy - wy * scale,
    },
    viewport,
    world,
  );
}

export function useVenueMapViewport() {
  const viewportRef = useRef<HTMLDivElement>(null);
  const worldRef = useRef<HTMLDivElement>(null);
  const [view, setView] = useState<ViewportState>({ scale: 1, panX: 0, panY: 0 });
  const [dragging, setDragging] = useState(false);
  const viewRef = useRef(view);
  viewRef.current = view;

  const zoomAt = useCallback((nextScale: number, clientX: number, clientY: number) => {
    const viewport = viewportRef.current;
    if (!viewport) return;
    setView((prev) => zoomToward(prev, nextScale, clientX, clientY, viewport, worldRef.current));
  }, []);

  const zoomBy = useCallback(
    (factor: number, clientX?: number, clientY?: number) => {
      const viewport = viewportRef.current;
      if (!viewport) return;
      const rect = viewport.getBoundingClientRect();
      const x = clientX ?? rect.left + rect.width / 2;
      const y = clientY ?? rect.top + rect.height / 2;
      zoomAt(viewRef.current.scale * factor, x, y);
    },
    [zoomAt],
  );

  const zoomIn = useCallback(() => zoomBy(VENUE_ZOOM_STEP), [zoomBy]);
  const zoomOut = useCallback(() => zoomBy(1 / VENUE_ZOOM_STEP), [zoomBy]);

  useEffect(() => {
    const viewport = viewportRef.current;
    if (!viewport) return undefined;

    const pointers = new Map<number, Point>();
    let panOrigin: { x: number; y: number; panX: number; panY: number } | null = null;
    let pinch: { distance: number; scale: number } | null = null;
    let moved = false;
    let suppressClick = false;
    let dragActive = false;

    const values = (): Point[] => [...pointers.values()];

    const apply = (next: ViewportState) => {
      setView(clampPan(next, viewport, worldRef.current));
    };

    const onPointerDown = (event: PointerEvent) => {
      if (event.pointerType === 'mouse' && event.button !== 0) return;
      if ((event.target as HTMLElement | null)?.closest('.venue-zoom')) return;
      const fromMarker = Boolean((event.target as HTMLElement | null)?.closest('.venue-pin, .venue-camera'));
      pointers.set(event.pointerId, { x: event.clientX, y: event.clientY });
      moved = false;
      suppressClick = false;
      const pts = values();
      if (pts.length >= 2) {
        viewport.setPointerCapture(event.pointerId);
        panOrigin = null;
        pinch = {
          distance: Math.hypot(pts[0].x - pts[1].x, pts[0].y - pts[1].y),
          scale: viewRef.current.scale,
        };
        dragActive = true;
        setDragging(true);
        return;
      }
      if (fromMarker) {
        panOrigin = null;
        pinch = null;
        return;
      }
      viewport.setPointerCapture(event.pointerId);
      panOrigin = {
        x: event.clientX,
        y: event.clientY,
        panX: viewRef.current.panX,
        panY: viewRef.current.panY,
      };
      pinch = null;
    };

    const onPointerMove = (event: PointerEvent) => {
      if (!pointers.has(event.pointerId)) return;
      pointers.set(event.pointerId, { x: event.clientX, y: event.clientY });
      const pts = values();
      if (pts.length >= 2) {
        event.preventDefault();
        const [a, b] = pts;
        const distance = Math.hypot(a.x - b.x, a.y - b.y);
        if (!pinch || distance < 1) {
          pinch = { distance, scale: viewRef.current.scale };
          return;
        }
        const midX = (a.x + b.x) / 2;
        const midY = (a.y + b.y) / 2;
        const nextScale = pinch.scale * (distance / pinch.distance);
        zoomAt(nextScale, midX, midY);
        moved = true;
        if (!dragActive) {
          dragActive = true;
          setDragging(true);
        }
        return;
      }
      if (!panOrigin || viewRef.current.scale <= VENUE_ZOOM_MIN + 0.001) return;
      const dx = event.clientX - panOrigin.x;
      const dy = event.clientY - panOrigin.y;
      if (Math.hypot(dx, dy) > TAP_SLOP_PX) moved = true;
      if (!moved) return;
      event.preventDefault();
      if (!dragActive) {
        dragActive = true;
        setDragging(true);
      }
      apply({
        scale: viewRef.current.scale,
        panX: panOrigin.panX + dx,
        panY: panOrigin.panY + dy,
      });
    };

    const onPointerUp = (event: PointerEvent) => {
      if (!pointers.has(event.pointerId)) return;
      pointers.delete(event.pointerId);
      try {
        viewport.releasePointerCapture(event.pointerId);
      } catch {
        /* already released */
      }
      const pts = values();
      if (pts.length >= 2) {
        pinch = {
          distance: Math.hypot(pts[0].x - pts[1].x, pts[0].y - pts[1].y),
          scale: viewRef.current.scale,
        };
        panOrigin = null;
        return;
      }
      if (pts.length === 1) {
        pinch = null;
        panOrigin = {
          x: pts[0].x,
          y: pts[0].y,
          panX: viewRef.current.panX,
          panY: viewRef.current.panY,
        };
        return;
      }
      pinch = null;
      panOrigin = null;
      if (moved) suppressClick = true;
      if (dragActive) {
        dragActive = false;
        setDragging(false);
      }
    };

    const onClickCapture = (event: MouseEvent) => {
      if (!suppressClick) return;
      event.preventDefault();
      event.stopPropagation();
      suppressClick = false;
    };

    const onWheel = (event: WheelEvent) => {
      event.preventDefault();
      const factor = Math.exp(-event.deltaY * 0.002);
      zoomAt(viewRef.current.scale * factor, event.clientX, event.clientY);
    };

    const onDblClick = (event: MouseEvent) => {
      if ((event.target as HTMLElement | null)?.closest('button')) return;
      event.preventDefault();
      zoomAt(viewRef.current.scale * VENUE_ZOOM_STEP, event.clientX, event.clientY);
    };

    viewport.addEventListener('pointerdown', onPointerDown);
    viewport.addEventListener('pointermove', onPointerMove);
    viewport.addEventListener('pointerup', onPointerUp);
    viewport.addEventListener('pointercancel', onPointerUp);
    viewport.addEventListener('click', onClickCapture, true);
    viewport.addEventListener('wheel', onWheel, { passive: false });
    viewport.addEventListener('dblclick', onDblClick);

    return () => {
      viewport.removeEventListener('pointerdown', onPointerDown);
      viewport.removeEventListener('pointermove', onPointerMove);
      viewport.removeEventListener('pointerup', onPointerUp);
      viewport.removeEventListener('pointercancel', onPointerUp);
      viewport.removeEventListener('click', onClickCapture, true);
      viewport.removeEventListener('wheel', onWheel);
      viewport.removeEventListener('dblclick', onDblClick);
    };
  }, [zoomAt]);

  const onKeyDown = useCallback(
    (event: ReactKeyboardEvent<HTMLDivElement>) => {
      if (event.key === '+' || event.key === '=' || event.key === 'Add') {
        event.preventDefault();
        zoomIn();
        return;
      }
      if (event.key === '-' || event.key === 'Subtract') {
        event.preventDefault();
        zoomOut();
        return;
      }
      if (event.key === '0' || event.key === 'Home') {
        event.preventDefault();
        setView({ scale: 1, panX: 0, panY: 0 });
        return;
      }
      const panStep = 48;
      if (event.key === 'ArrowLeft') {
        event.preventDefault();
        setView((prev) => clampPan({ ...prev, panX: prev.panX + panStep }, viewportRef.current, worldRef.current));
      } else if (event.key === 'ArrowRight') {
        event.preventDefault();
        setView((prev) => clampPan({ ...prev, panX: prev.panX - panStep }, viewportRef.current, worldRef.current));
      } else if (event.key === 'ArrowUp') {
        event.preventDefault();
        setView((prev) => clampPan({ ...prev, panY: prev.panY + panStep }, viewportRef.current, worldRef.current));
      } else if (event.key === 'ArrowDown') {
        event.preventDefault();
        setView((prev) => clampPan({ ...prev, panY: prev.panY - panStep }, viewportRef.current, worldRef.current));
      }
    },
    [zoomIn, zoomOut],
  );

  return {
    viewportRef,
    worldRef,
    scale: view.scale,
    panX: view.panX,
    panY: view.panY,
    dragging,
    canZoomIn: view.scale < VENUE_ZOOM_MAX - 0.001,
    canZoomOut: view.scale > VENUE_ZOOM_MIN + 0.001,
    zoomIn,
    zoomOut,
    onKeyDown,
  };
}
