import React from 'react';
import { useTranslation } from 'react-i18next';
import './SpectatorJoinGate.css';

export interface ViewerSlotOccupiedGateProps {
    onRetry: () => void;
}

/**
 * Full-screen gate when the office-demo supervisor reports another viewer holds the slot.
 */
const ViewerSlotOccupiedGate: React.FC<ViewerSlotOccupiedGateProps> = ({ onRetry }) => {
    const { t } = useTranslation();

    return (
        <div
            className="spectator-join-gate"
            role="alertdialog"
            aria-modal="true"
            aria-labelledby="viewer-slot-occupied-title"
            aria-describedby="viewer-slot-occupied-hint"
        >
            <div className="spectator-join-gate__badge">{t('streaming.userAlreadyAssignedBadge')}</div>
            <div id="viewer-slot-occupied-title" className="spectator-join-gate__title">
                {t('streaming.userAlreadyAssigned')}
            </div>
            <button type="button" className="spectator-join-gate__cta" onClick={onRetry}>
                {t('streaming.userAlreadyAssignedRetry')}
            </button>
            <div id="viewer-slot-occupied-hint" className="spectator-join-gate__hint">
                {t('streaming.userAlreadyAssignedHint')}
            </div>
        </div>
    );
};

export default ViewerSlotOccupiedGate;
