import type { UiInteractionBoxesUpdate } from '../../../../streaming/overlays/interactionBoxes/InteractionBoxesOverlay';
import { computeVideoContentRect, type ContentRect } from '../../../../streaming/overlays/overlayUtils';
import { sendMessage } from '../../../../streaming/messaging';
import {
    NAV_TOUR_LOOK_CENTER_TOLERANCE,
    NAV_TOUR_SAGA_ANCHOR_XZ,
    NAV_TOUR_SAGA_MAP_MARKER_ID,
    NAV_TOUR_SAGA_NPC_ID,
} from './navTourConstants';

const SAGA_POINTER_ID = `${NAV_TOUR_SAGA_NPC_ID}__pointer`;

export type SagaWorldPos = { x: number; y: number; z: number };

function isSagaProjectedItem(item: UiInteractionBoxesUpdate['items'][number]): boolean {
    if (
        item.id === NAV_TOUR_SAGA_NPC_ID
        || item.id === SAGA_POINTER_ID
        || item.id === NAV_TOUR_SAGA_MAP_MARKER_ID
    ) {
        return true;
    }
    const path = String(item.path || '');
    return path === '/World/Saga' || path.startsWith('/World/Saga/');
}

function getStreamContentRect(): ContentRect | null {
    const video = document.getElementById('remote-video') as HTMLVideoElement | null;
    if (!video) return null;
    return computeVideoContentRect(video);
}

/** Map Kit viewport pixels to browser client coords (object-fit: cover). */
function kitScreenToClient(
    screen: { x: number; y: number },
    viewport: { width: number; height: number },
    contentRect: ContentRect,
): { x: number; y: number } {
    return {
        x: contentRect.left + (screen.x / viewport.width) * contentRect.width,
        y: contentRect.top + (screen.y / viewport.height) * contentRect.height,
    };
}

export function findSagaProjectedItem(
    boxes: UiInteractionBoxesUpdate | null,
): UiInteractionBoxesUpdate['items'][number] | null {
    if (!boxes) return null;
    return boxes.items.find(
        (item) => isSagaProjectedItem(item) && item.inView && item.screen,
    ) ?? null;
}

/** Saga world position from uiInteractionBoxes (no in-view requirement). */
export function getSagaWorldFromBoxes(
    boxes: UiInteractionBoxesUpdate | null,
): SagaWorldPos | null {
    if (!boxes) return null;
    const saga = boxes.items.find(
        (item) => isSagaProjectedItem(item) && item.world,
    );
    if (!saga?.world) return null;
    return {
        x: Number(saga.world.x),
        y: Number(saga.world.y),
        z: Number(saga.world.z),
    };
}

/** Resolve Saga world XZ for camera facing (live projection, then USD anchor fallback). */
export function resolveSagaFaceXZ(
    boxes: UiInteractionBoxesUpdate | null,
): { x: number; z: number } {
    const fromBoxes = getSagaWorldFromBoxes(boxes);
    if (fromBoxes) return { x: fromBoxes.x, z: fromBoxes.z };
    return { x: NAV_TOUR_SAGA_ANCHOR_XZ.x, z: NAV_TOUR_SAGA_ANCHOR_XZ.z };
}

const FACE_TOWARD_SAGA_DELAYS_MS = [100, 350, 750] as const;

/** Smooth yaw toward Saga; retries after auto-move stop / projection sync. */
export function scheduleFaceTowardSaga(
    getBoxes: () => UiInteractionBoxesUpdate | null,
): number[] {
    const timerIds: number[] = [];
    const faceOnce = (delayMs: number) => {
        const boxes = getBoxes();
        const { x, z } = resolveSagaFaceXZ(boxes);
        try {
            sendMessage('playerFaceWorldXZ', { x, z });
        } catch {
            /* ignore */
        }
    };
    for (const delay of FACE_TOWARD_SAGA_DELAYS_MS) {
        timerIds.push(window.setTimeout(() => faceOnce(delay), delay));
    }
    return timerIds;
}

/**
 * True when Saga's projected screen position is near the visible stream center.
 * Uses the same cover-rect mapping as InteractionBoxesOverlay (not raw Kit viewport).
 */
export function isSagaNearScreenCenter(
    boxes: UiInteractionBoxesUpdate | null,
    toleranceRatio = NAV_TOUR_LOOK_CENTER_TOLERANCE,
): boolean {
    if (!boxes?.viewport) return false;
    const contentRect = getStreamContentRect();
    if (!contentRect) return false;

    const saga = findSagaProjectedItem(boxes);
    if (!saga?.screen) return false;

    const client = kitScreenToClient(saga.screen, boxes.viewport, contentRect);
    const cx = contentRect.left + contentRect.width / 2;
    const cy = contentRect.top + contentRect.height / 2;
    const dx = client.x - cx;
    const dy = client.y - cy;
    const tolerance = Math.min(contentRect.width, contentRect.height) * toleranceRatio;
    return Math.hypot(dx, dy) <= tolerance;
}
