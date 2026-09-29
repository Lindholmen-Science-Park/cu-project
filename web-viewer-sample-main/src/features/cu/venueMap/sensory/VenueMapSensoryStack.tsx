import React from 'react';
import type { VenueMapOriginXz } from '../venueMapTypes';
import VenueMapSensoryOverlay from './VenueMapSensoryOverlay';
import type { VenueMapDensityField } from './types';

interface VenueMapSensoryStackProps {
    layers: VenueMapDensityField[];
    originXz: VenueMapOriginXz | null;
}

/** One canvas. Overlapping cameras keep the higher people-per-square-metre cell. */
const VenueMapSensoryStack: React.FC<VenueMapSensoryStackProps> = ({ layers, originXz }) => {
    if (layers.length === 0) return null;
    return <VenueMapSensoryOverlay layers={layers} originXz={originXz} />;
};

export default VenueMapSensoryStack;
