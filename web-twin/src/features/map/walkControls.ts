import mapboxgl, { type Map as MapboxMap } from 'mapbox-gl';

import { WALK_VIEW } from './mapCameras';
import { screenHitIsBuilding } from './walkCollision';
import { bearingTo, clampWalkDistance, distanceMeters, walkDurationMs } from './walkGeo';

const DRAG_THRESHOLD_PX = 8;
const BEARING_PER_PX = 0.28;
const PITCH_PER_PX = 0.18;

function clamp(value: number, min: number, max: number): number {
  return Math.min(max, Math.max(min, value));
}

function prefersReducedMotion(): boolean {
  return typeof window !== 'undefined' && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
}

function canvasPixel(canvas: HTMLCanvasElement, event: PointerEvent): mapboxgl.Point {
  const rect = canvas.getBoundingClientRect();
  return new mapboxgl.Point(event.clientX - rect.left, event.clientY - rect.top);
}

function walkTo(map: MapboxMap, dest: { lng: number; lat: number }): void {
  const from = map.getCenter();
  const meters = distanceMeters(from, dest);
  if (meters < 0.5) return;
  const reduced = prefersReducedMotion();
  const duration = walkDurationMs(meters, reduced);
  const bearing = bearingTo(from, dest);
  map.stop();
  if (reduced || duration === 0) {
    map.jumpTo({ center: dest, bearing, pitch: map.getPitch(), zoom: map.getZoom() });
    return;
  }
  map.easeTo({
    center: dest,
    bearing,
    pitch: map.getPitch(),
    zoom: map.getZoom(),
    duration,
    essential: false,
    easing: (t) => t * (2 - t),
  });
}

export function attachWalkControls(map: MapboxMap): () => void {
  const canvas = map.getCanvas();
  let pointerId: number | null = null;
  let startX = 0;
  let startY = 0;
  let startBearing = 0;
  let startPitch = 0;
  let dragging = false;

  const setLooking = (on: boolean) => {
    canvas.classList.toggle('is-looking', on);
  };

  const onPointerDown = (event: PointerEvent) => {
    if (event.button !== 0) return;
    if (event.target !== canvas) return;
    if (pointerId !== null) return;
    map.stop();
    pointerId = event.pointerId;
    startX = event.clientX;
    startY = event.clientY;
    startBearing = map.getBearing();
    startPitch = map.getPitch();
    dragging = false;
    try {
      canvas.setPointerCapture(event.pointerId);
    } catch {
      /* capture is optional; click-to-walk still works */
    }
  };

  const onPointerMove = (event: PointerEvent) => {
    if (pointerId !== event.pointerId) return;
    const dx = event.clientX - startX;
    const dy = event.clientY - startY;
    if (!dragging && Math.hypot(dx, dy) < DRAG_THRESHOLD_PX) return;
    dragging = true;
    setLooking(true);
    map.setBearing(startBearing + dx * BEARING_PER_PX);
    map.setPitch(clamp(startPitch - dy * PITCH_PER_PX, WALK_VIEW.minPitch, WALK_VIEW.maxPitch));
  };

  const onPointerUp = (event: PointerEvent) => {
    if (pointerId !== event.pointerId) return;
    const wasDrag = dragging;
    pointerId = null;
    dragging = false;
    setLooking(false);
    if (wasDrag) return;
    const pixel = canvasPixel(canvas, event);
    if (screenHitIsBuilding(map, pixel)) return;
    const ground = map.unproject(pixel);
    const capped = clampWalkDistance(map.getCenter(), { lng: ground.lng, lat: ground.lat });
    if (!capped) return;
    walkTo(map, capped);
  };

  const onPointerCancel = (event: PointerEvent) => {
    if (pointerId !== event.pointerId) return;
    pointerId = null;
    dragging = false;
    setLooking(false);
  };

  canvas.addEventListener('pointerdown', onPointerDown);
  canvas.addEventListener('pointermove', onPointerMove);
  canvas.addEventListener('pointerup', onPointerUp);
  canvas.addEventListener('pointercancel', onPointerCancel);

  return () => {
    canvas.removeEventListener('pointerdown', onPointerDown);
    canvas.removeEventListener('pointermove', onPointerMove);
    canvas.removeEventListener('pointerup', onPointerUp);
    canvas.removeEventListener('pointercancel', onPointerCancel);
    setLooking(false);
  };
}
