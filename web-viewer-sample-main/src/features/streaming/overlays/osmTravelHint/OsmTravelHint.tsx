import React, { useSyncExternalStore } from 'react';
import { useTranslation } from 'react-i18next';
import {
    getOsmTravelHintSnapshot,
    subscribeOsmTravelHint,
} from './osmTravelHintStore';

/** Same lower-stream pill as hold-to-nudge (`stream-position-adjust-hint`). */
const OsmTravelHint: React.FC = () => {
    const { t } = useTranslation();
    const hint = useSyncExternalStore(subscribeOsmTravelHint, getOsmTravelHintSnapshot);
    if (!hint) return null;

    const text = hint === 'bridge'
        ? t('stream.osmBridgeActive')
        : t('stream.osmPathActive');

    return (
        <div
            className="cu-pill-btn stream-position-adjust-hint"
            role="status"
            aria-live="polite"
        >
            {text}
        </div>
    );
};

export default OsmTravelHint;
