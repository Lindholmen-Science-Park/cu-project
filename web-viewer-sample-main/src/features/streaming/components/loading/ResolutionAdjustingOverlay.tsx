import React from 'react';
import { useTranslation } from 'react-i18next';
import LoadingScreen from './LoadingScreen';
import { useLoaderSession } from './useLoaderSession';
import { useLoadingProgressCreep } from './useLoadingProgressCreep';
import { useProgressDriftToward } from './useProgressDriftToward';

export interface ResolutionAdjustingOverlayProps {
    active: boolean;
}

/**
 * Full purple screen while the stream reconnects after a viewport resize.
 * Creeps toward the next step, completes to 100%, then dismisses (same beat as quick loaders).
 */
const ResolutionAdjustingOverlay: React.FC<ResolutionAdjustingOverlayProps> = ({ active }) => {
    const { t } = useTranslation();

    const creep = useLoadingProgressCreep(active, {
        start: 6,
        cap: 88,
        durationMs: 14000,
    });

    const drift = useProgressDriftToward(active, creep, {
        catchUpPerSec: 18,
        idleCreepPerSec: 3.2,
        idleHeadroom: 10,
    });

    const combinedProgress = Math.max(creep, drift);
    const { visible, progress, completing } = useLoaderSession(active, combinedProgress);

    if (!visible) return null;

    return (
        <LoadingScreen
            message={t('loading.readjustingResolution')}
            progress={progress}
            progressSnap={completing}
        />
    );
};

export default ResolutionAdjustingOverlay;
