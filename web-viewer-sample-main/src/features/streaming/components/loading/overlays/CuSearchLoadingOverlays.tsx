import React from 'react';
import DirectionsLoadingOverlay from './DirectionsLoadingOverlay';
import PoiListLoadingOverlay from './PoiListLoadingOverlay';

/**
 * CU search-panel loaders (POI list measurement + get-directions route calc).
 * Mounted from SharedOverlayLayer — not inside individual widgets.
 */
const CuSearchLoadingOverlays: React.FC = () => (
    <>
        <PoiListLoadingOverlay />
        <DirectionsLoadingOverlay />
    </>
);

export default CuSearchLoadingOverlays;
