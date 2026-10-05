import React, { useSyncExternalStore } from 'react';
import { useTranslation } from 'react-i18next';
import {
    getOsmTravelHintSnapshot,
    subscribeOsmTravelHint,
} from './osmTravelHintStore';

/** Same lower-stream pill as hold-to-nudge (`stream-position-adjust-hint`). */
const OsmTravelHint: React.FC = () => {
    const { t } = useTranslation();
    const snap = useSyncExternalStore(subscribeOsmTravelHint, getOsmTravelHintSnapshot);
    if (!snap) return null;

    const text = snap.hint === 'bridge_navmesh'
        ? (snap.venue
            ? t('stream.osmBridgeToNavmesh', { venue: snap.venue })
            : t('stream.osmBridgeToNavmeshPlain'))
        : snap.hint === 'bridge_osm'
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
