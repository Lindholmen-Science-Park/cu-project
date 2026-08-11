import React, { useCallback, useEffect } from 'react';
import { useTranslation } from 'react-i18next';
import { setDirectionsLoaderVisible } from '../directionsLoaderVisibility';
import { useDirectionsLoadingActive } from '../hooks/useDirectionsLoadingActive';
import PanelQuickLoadingOverlay from '../PanelQuickLoadingOverlay';

const DirectionsLoadingOverlay: React.FC = () => {
    const { t } = useTranslation();
    const active = useDirectionsLoadingActive();

    const onVisibleChange = useCallback((visible: boolean) => {
        setDirectionsLoaderVisible(visible);
    }, []);

    useEffect(() => () => setDirectionsLoaderVisible(false), []);

    return (
        <PanelQuickLoadingOverlay
            active={active}
            message={t('search.findingDirections')}
            onVisibleChange={onVisibleChange}
        />
    );
};

export default DirectionsLoadingOverlay;
