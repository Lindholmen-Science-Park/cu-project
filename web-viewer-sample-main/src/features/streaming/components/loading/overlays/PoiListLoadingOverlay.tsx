import React from 'react';
import { useTranslation } from 'react-i18next';
import { usePoiListLoadingActive } from '../hooks/usePoiListLoadingActive';
import PanelQuickLoadingOverlay from '../PanelQuickLoadingOverlay';

const PoiListLoadingOverlay: React.FC = () => {
    const { t } = useTranslation();
    const { active, messageKey } = usePoiListLoadingActive();

    return (
        <PanelQuickLoadingOverlay
            active={active}
            message={messageKey ? t(messageKey) : undefined}
        />
    );
};

export default PoiListLoadingOverlay;
