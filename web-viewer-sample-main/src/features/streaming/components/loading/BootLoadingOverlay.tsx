import React, { useEffect, useMemo } from 'react';
import { useTranslation } from 'react-i18next';
import { useStream } from '../../contexts';
import { monotonicBootProgress, resetBootProgress } from './bootProgressStore';
import { progressForBootSession } from './loadingProgress';
import LoadingScreen from './LoadingScreen';
import { useLoaderSession } from './useLoaderSession';
import { useLoadingProgressCreep } from './useLoadingProgressCreep';
import { useProgressDriftToward } from './useProgressDriftToward';

/**
 * One continuous boot blocker: WebRTC connect (0–35%) then Kit scene load (35–100%).
 * Progress drifts slowly between step updates instead of sitting flat then jumping.
 */
const BootLoadingOverlay: React.FC = () => {
    const stream = useStream();
    const { t } = useTranslation();

    const webRtcPhase = !stream.streamReady;
    const kitPhase = stream.loadingPhase.phase;

    const bootActive =
        !stream.streamReady ||
        stream.sceneLoading ||
        (stream.streamReady && kitPhase !== 'ready');

    const message = webRtcPhase
        ? stream.loadingText
        : stream.loadingPhase.message || t('loading.loadingScene');

    const targetProgress = useMemo(() => {
        const slice = progressForBootSession({
            streamReady: stream.streamReady,
            sceneLoading: stream.sceneLoading,
            loadingText: stream.loadingText,
            phase: kitPhase,
            message,
        });
        return monotonicBootProgress(slice);
    }, [stream.streamReady, stream.sceneLoading, stream.loadingText, kitPhase, message]);

    const webRtcTimeCreep = useLoadingProgressCreep(webRtcPhase && bootActive, {
        start: 3,
        cap: 33,
        durationMs: 24000,
    });

    const driftProgress = useProgressDriftToward(bootActive, targetProgress, {
        catchUpPerSec: webRtcPhase ? 16 : 18,
        idleCreepPerSec: webRtcPhase ? 4.2 : 2.8,
        idleHeadroom: webRtcPhase ? 16 : 8,
    });

    const combinedProgress = Math.max(
        targetProgress,
        driftProgress,
        webRtcPhase ? webRtcTimeCreep : 0,
    );

    const { visible, progress, completing } = useLoaderSession(bootActive, combinedProgress);

    useEffect(() => {
        if (!bootActive && !visible) {
            resetBootProgress();
        }
    }, [bootActive, visible]);

    if (!visible) return null;

    const showRerequest =
        stream.sceneLoading &&
        (message.includes('longer than expected') || kitPhase === 'waiting');

    const showRetry =
        webRtcPhase &&
        (stream.loadingText.includes('timeout') || stream.loadingText.includes('failed'));

    return (
        <LoadingScreen
            message={message}
            progress={progress}
            progressSnap={completing}
            actionLabel={
                showRetry
                    ? t('loading.retryConnection')
                    : showRerequest
                      ? t('loading.reRequestStatus')
                      : undefined
            }
            onAction={
                showRetry
                    ? () => stream.retryConnection()
                    : showRerequest
                      ? stream.handleRerequestSceneStatus
                      : undefined
            }
        />
    );
};

export default BootLoadingOverlay;
