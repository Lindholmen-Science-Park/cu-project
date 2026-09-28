import React from 'react';
import type { RouteErrorAnnouncement } from '../utils/navRouteErrorMessages';
import './RouteErrorAlert.css';

export interface RouteErrorAlertProps {
    error: RouteErrorAnnouncement;
    id?: string;
}

/**
 * Visible route-failure status for POI / directions sheets (WCAG 4.1.3).
 * Red copy matches the seat panel error treatment.
 */
const RouteErrorAlert: React.FC<RouteErrorAlertProps> = ({ error, id }) => (
    <div id={id} className="cu-route-error" role="alert" aria-live="assertive">
        <span className="cu-route-error__mark" aria-hidden>
            !
        </span>
        <span className="cu-route-error__text">
            <span className="cu-route-error__title">{error.title}</span>
            {error.suggestion ? (
                <span className="cu-route-error__suggestion">{error.suggestion}</span>
            ) : null}
        </span>
    </div>
);

export default RouteErrorAlert;
