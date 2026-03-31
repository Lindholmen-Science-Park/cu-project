import { RouteMeasure } from '../../streamConstants';

export interface SeatQuery {
    section: string;
    row: string;
    seat: string;
    useWaypoints?: boolean;
}

export interface SeatNavigateWidgetProps {
    onClose: () => void;
    onSeatNavigate: (query: SeatQuery) => void;
    onSeatRouteDismiss?: () => void;
    activeSeatRouteId: string | null;
    movingToSeatId: string | null;
    onSeatMoveStart: () => void;
    onSeatMoveStop: () => void;
    onSeatTeleport?: (query: SeatQuery) => void;
    accessibilityMode: 'wheelchair' | 'walking';
    routeMeasure?: RouteMeasure;
    routeMeasureEnabled: boolean;
    onRefreshRouteMeasure?: () => void;
    avoidCrowds: boolean;
    avoidNoise: boolean;
    onAvoidCrowdsToggle: () => void;
    onAvoidNoiseToggle: () => void;
    variant?: 'default' | 'cu';
    onNavmeshModeChange?: (mode: 'walking' | 'wheelchair') => void;
    navmeshBaking?: boolean;
    hideRouteMeasureInPanel?: boolean;
    forceExpandSignal?: number;
    initialDraft?: { section: string; row: string; seat: string };
    onDraftChange?: (draft: { section: string; row: string; seat: string }) => void;
}
