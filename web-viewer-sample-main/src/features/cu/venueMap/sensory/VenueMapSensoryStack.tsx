import React from 'react';
import type { VenueMapOriginXz } from '../venueMapTypes';
import VenueMapSensoryOverlay from './VenueMapSensoryOverlay';
import type { VenueMapDensityField } from './types';

interface VenueMapSensoryStackProps {
    layers: VenueMapDensityField[];
    originXz: VenueMapOriginXz | null;
}

/** Renders one canvas per density layer (multi-camera / multi-zone ready). */
const VenueMapSensoryStack: React.FC<VenueMapSensoryStackProps> = ({ layers, originXz }) => {
    if (layers.length === 0) return null;

    return (
        <>
            {layers.map((layer) => (
                <VenueMapSensoryOverlay key={layer.layerId} layer={layer} originXz={originXz} />
            ))}
        </>
    );
};

export default VenueMapSensoryStack;
