import React, { useEffect, useRef } from 'react';
import type { VenueMapOriginXz } from '../venueMapTypes';
import { drawDensityFieldOverlay } from './drawOverlay';
import type { VenueMapDensityField } from './types';
import './VenueMapSensoryOverlay.css';

interface VenueMapSensoryOverlayProps {
    layer: VenueMapDensityField;
    originXz: VenueMapOriginXz | null;
}

const VenueMapSensoryOverlay: React.FC<VenueMapSensoryOverlayProps> = ({ layer, originXz }) => {
    const canvasRef = useRef<HTMLCanvasElement>(null);

    useEffect(() => {
        const canvas = canvasRef.current;
        if (!canvas || layer.values.length === 0) return undefined;

        const redraw = () => drawDensityFieldOverlay(canvas, layer, originXz);
        redraw();

        const observer = new ResizeObserver(redraw);
        observer.observe(canvas);
        return () => observer.disconnect();
    }, [layer, originXz]);

    return <canvas ref={canvasRef} className="vm-sensory-overlay" aria-hidden />;
};

export default VenueMapSensoryOverlay;
