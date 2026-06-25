/** Lets NavTour consume Saga clicks without reordering ChatProvider / NavTourProvider. */

type SagaClickHandler = () => void;

let sagaClickHandler: SagaClickHandler | null = null;
/** Swallow late Kit ``avatarChat.open`` after the tour-complete click clears the handler. */
let tourSagaClickGraceUntil = 0;

/** Grace window after a tour-complete Saga click (ms). */
export const NAV_TOUR_SAGA_CLICK_GRACE_MS = 800;

export function setNavTourSagaClickHandler(handler: SagaClickHandler | null): void {
    sagaClickHandler = handler;
}

export function tryConsumeNavTourSagaClick(avatarId: string): boolean {
    if (avatarId !== 'saga') return false;
    if (Date.now() < tourSagaClickGraceUntil) return true;
    if (!sagaClickHandler) return false;
    tourSagaClickGraceUntil = Date.now() + NAV_TOUR_SAGA_CLICK_GRACE_MS;
    sagaClickHandler();
    return true;
}
