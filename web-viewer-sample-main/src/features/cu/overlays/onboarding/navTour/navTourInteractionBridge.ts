/** Ends the nav-tour interact step when Saga's chat opens, without blocking that open. */

type SagaClickHandler = () => void;

let sagaClickHandler: SagaClickHandler | null = null;
/** Ignore a second open from the same click so the tour only completes once. */
let tourSagaClickGraceUntil = 0;

/** Grace window after a tour Saga click (ms). */
export const NAV_TOUR_SAGA_CLICK_GRACE_MS = 800;

export function setNavTourSagaClickHandler(handler: SagaClickHandler | null): void {
    sagaClickHandler = handler;
}

/**
 * Finish the tour when Saga chat is opening.
 * Returns false so the caller still opens the chat. CMS range is not involved.
 */
export function tryConsumeNavTourSagaClick(avatarId: string): boolean {
    if (avatarId !== 'saga') return false;
    if (Date.now() < tourSagaClickGraceUntil) return false;
    if (!sagaClickHandler) return false;
    tourSagaClickGraceUntil = Date.now() + NAV_TOUR_SAGA_CLICK_GRACE_MS;
    sagaClickHandler();
    return false;
}
