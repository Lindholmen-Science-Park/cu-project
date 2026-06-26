import React, { useEffect, useSyncExternalStore } from 'react';
import { useTranslation } from 'react-i18next';
import QuickLoadingOverlay from '../../components/loading/QuickLoadingOverlay';
import { useEnvironment, useStream } from '../../contexts';
import {
    endBirdEyePinPlacing,
    getBirdEyePinPlacingSnapshot,
    subscribeBirdEyePinPlacing,
} from '../../birdEyePinPlacingStore';

const BirdEyePinPlacingOverlay: React.FC = () => {
    const { t } = useTranslation();
    const env = useEnvironment();
    const stream = useStream();
    const placing = useSyncExternalStore(
        subscribeBirdEyePinPlacing,
        getBirdEyePinPlacingSnapshot,
    );

    useEffect(() => {
        if (env.currentCamera !== 'bird_eye') {
            endBirdEyePinPlacing();
        }
    }, [env.currentCamera]);

    useEffect(() => {
        if (!stream.streamReady) {
            endBirdEyePinPlacing();
        }
    }, [stream.streamReady]);

    if (!placing || env.currentCamera !== 'bird_eye') return null;

    return <QuickLoadingOverlay message={t('mapMarkers.placingPin')} />;
};

export default BirdEyePinPlacingOverlay;
