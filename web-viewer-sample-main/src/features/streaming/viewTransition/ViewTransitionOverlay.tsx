import React from 'react';
import { LoadingScreen } from '../components/loading';
import { progressFromViewTransitionPhase } from '../components/loading/loadingProgress';
import { useLoadingProgressCreep } from '../components/loading/useLoadingProgressCreep';
import { useProgressDriftToward } from '../components/loading/useProgressDriftToward';
import './ViewTransitionOverlay.css';

export type ViewTransitionPhase = 'idle' | 'fadeOut' | 'solid' | 'complete' | 'fadeIn';

export interface ViewTransitionOverlayProps {
    phase: ViewTransitionPhase;
    message: string;
    fadeOutMs: number;
    fadeInMs: number;
    onOpacityTransitionEnd: (e: React.TransitionEvent<HTMLDivElement>) => void;
}

/**
 * Full-screen brand canvas with timed opacity transitions for camera / spawn
 * flows. Driven by {@link useViewTransitionController}: idle → fadeOut →
 * solid (Kit work) → complete (100% hold) → fadeIn → idle.
 *
 * The wrapper div stays mounted so idle → fadeOut can animate opacity and
 * fire transitionend (unmounting on idle breaks that chain).
 */
const ViewTransitionOverlay: React.FC<ViewTransitionOverlayProps> = ({
    phase,
    message,
    fadeOutMs,
    fadeInMs,
    onOpacityTransitionEnd,
}) => {
    const solidCreep = useLoadingProgressCreep(phase === 'solid', {
        start: 10,
        cap: 92,
        durationMs: 20000,
    });
    const targetProgress = progressFromViewTransitionPhase(phase, solidCreep);
    const driftProgress = useProgressDriftToward(phase !== 'idle', targetProgress, {
        catchUpPerSec: 22,
        idleCreepPerSec: 2.5,
        idleHeadroom: 6,
    });

    const progress = phase === 'complete' || phase === 'fadeIn' ? 100 : driftProgress;
    const progressSnap = phase === 'complete' || phase === 'fadeIn';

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
            {phase !== 'idle' ? (
                <LoadingScreen
                    message={message}
                    visible
                    blocking={false}
                    fadeMs={0}
                    progress={progress}
                    progressSnap={progressSnap}
                />
            ) : null}
        </div>
    );
};

export default ViewTransitionOverlay;
