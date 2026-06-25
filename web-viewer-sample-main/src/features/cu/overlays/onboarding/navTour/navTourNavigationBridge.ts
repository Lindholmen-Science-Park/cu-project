/** Kit route arrival / auto-move callbacks for nav-tour step 2. */

type MoveArrivalHandler = () => void;
type MoveInterruptedHandler = () => void;

let moveArrivalHandler: MoveArrivalHandler | null = null;
let moveInterruptedHandler: MoveInterruptedHandler | null = null;
let moveActive = false;

export function setNavTourMoveActive(active: boolean): void {
    moveActive = active;
}

export function setNavTourMoveArrivalHandler(handler: MoveArrivalHandler | null): void {
    moveArrivalHandler = handler;
}

export function setNavTourMoveInterruptedHandler(handler: MoveInterruptedHandler | null): void {
    moveInterruptedHandler = handler;
}

function isNavTourPlayerRoute(routeId: string): boolean {
    return routeId === 'player' || routeId === 'default';
}

export function dispatchNavTourRouteArrival(routeId: string): boolean {
    if (!moveArrivalHandler || !isNavTourPlayerRoute(routeId)) return false;
    moveActive = false;
    moveArrivalHandler();
    return true;
}

export function dispatchNavTourAutoMoveStatus(payload: Record<string, unknown>): boolean {
    const routeId = String(payload.routeId || '');
    if (!isNavTourPlayerRoute(routeId)) return false;

    const active = !!payload.active;
    const reason = String(payload.reason || '');

    // Arrival: handler is registered only during nav-tour move step — do not
    // gate on moveActive. A spurious player-route "interrupted" can clear
    // moveActive before "arrived" and would otherwise block phase 3 forever.
    if (!active && reason === 'arrived' && moveArrivalHandler) {
        moveActive = false;
        moveArrivalHandler();
        return true;
    }

    if (!moveActive) return false;

    if (!active && reason === 'interrupted' && moveInterruptedHandler) {
        moveInterruptedHandler();
        return true;
    }
    if (!active && (reason === 'cancelled' || reason === 'interrupted')) {
        return true;
    }
    return false;
}
