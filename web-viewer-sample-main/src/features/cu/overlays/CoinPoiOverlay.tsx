import React, { useCallback } from 'react';
import { useControl, useNavigation } from '../../streaming/contexts';
import PoiInfoCard from '../widgets/PoiInfoCard';

/**
 * CU-only listener that surfaces a `PoiInfoCard` when a POI coin pill is
 * tapped. State lives on `ControlContext` (`coinPoiOpen`, `coinPoiPayload`)
 * via `openCoinPoiFromIconConfig` (pill today; unused Kit `coinPoi.open`
 * would use the same helper). Coins have no pick collider.
 */
const CoinPoiOverlay: React.FC = () => {
    const ctrl = useControl();
    const nav = useNavigation();

    const handleClose = useCallback(() => {
        ctrl.setCoinPoiOpen(false);
        ctrl.setCoinPoiPayload(null);
    }, [ctrl.setCoinPoiOpen, ctrl.setCoinPoiPayload]);

    const handleElevatorRide = useCallback(
        (primPath: string) => {
            handleClose();
            nav.handlePoiTeleport(primPath, { transitionMessageKey: 'coin.elevatorRiding' });
        },
        [handleClose, nav.handlePoiTeleport],
    );

    if (!ctrl.coinPoiOpen || !ctrl.coinPoiPayload) return null;
    const p = ctrl.coinPoiPayload;
    return (
        <PoiInfoCard
            poiType={p.poiType}
            metadata={p.metadata}
            displayName={p.displayName}
            primPath={p.primPath}
            xformId={p.xformId}
            onClose={handleClose}
            onElevatorRide={p.poiType === 'elevator' ? handleElevatorRide : undefined}
        />
    );
};

export default CoinPoiOverlay;
