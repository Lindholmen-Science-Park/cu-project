import React from 'react';
import './ViewTransitionOverlay.css';

export type ViewTransitionPhase = 'idle' | 'fadeOut' | 'solid' | 'fadeIn';

export interface ViewTransitionOverlayProps {
    phase: ViewTransitionPhase;
    message: string;
    fadeOutMs: number;
    fadeInMs: number;
    onOpacityTransitionEnd: (e: React.TransitionEvent<HTMLDivElement>) => void;
}

/**
 * Full-screen black canvas with timed opacity transitions and optional center label.
 * Driven by {@link useViewTransitionController} for camera / spawn flows.
 */
const ViewTransitionOverlay: React.FC<ViewTransitionOverlayProps> = ({
    phase,
    message,
    fadeOutMs,
    fadeInMs,
    onOpacityTransitionEnd,
}) => {
    const style = {
        '--vt-fade-out': `${fadeOutMs}ms`,
        '--vt-fade-in': `${fadeInMs}ms`,
    } as React.CSSProperties;

    return (
        <div
            className={`view-transition-layer view-transition-layer--${phase}`}
            style={style}
            aria-hidden={phase === 'idle'}
            onTransitionEnd={onOpacityTransitionEnd}
        >
            <span className="view-transition-layer__label">{message}</span>
        </div>
    );
};

export default ViewTransitionOverlay;
