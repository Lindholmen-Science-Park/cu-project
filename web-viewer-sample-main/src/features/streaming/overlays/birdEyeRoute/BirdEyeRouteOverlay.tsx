import React, { useMemo, useState, useEffect } from 'react';
import { useControl, useEnvironment } from '../../contexts';
import { computeVideoContentRect, type ContentRect } from '../overlayUtils';
import './BirdEyeRouteOverlay.css';

const ROUTE_COLOR = '#DCFF7D';

const BirdEyeRouteOverlay: React.FC = () => {
    const ctrl = useControl();
    const env = useEnvironment();
    const routeData = ctrl.birdEyeRoutePoints;
    const [contentRect, setContentRect] = useState<ContentRect | null>(null);

    useEffect(() => {
        const video = document.getElementById('remote-video') as HTMLVideoElement | null;
        if (!video) return;

        let raf = 0;
        const refresh = () => {
            try { setContentRect(computeVideoContentRect(video)); } catch { setContentRect(null); }
        };

        const onResize = () => { cancelAnimationFrame(raf); raf = requestAnimationFrame(refresh); };
        refresh();
        window.addEventListener('resize', onResize);
        video.addEventListener('loadedmetadata', onResize);
        video.addEventListener('resize', onResize as any);

        return () => {
            cancelAnimationFrame(raf);
            window.removeEventListener('resize', onResize);
            video.removeEventListener('loadedmetadata', onResize);
            video.removeEventListener('resize', onResize as any);
        };
    }, []);

    useEffect(() => {
        if (!routeData) return;
        const video = document.getElementById('remote-video') as HTMLVideoElement | null;
        if (!video) return;
        try { setContentRect(computeVideoContentRect(video)); } catch {}
    }, [routeData]);

    const screenPoints = useMemo(() => {
        if (!routeData || !routeData.viewport || !contentRect || routeData.points.length === 0) return [];
        const { viewport, points } = routeData;
        if (viewport.width <= 0 || viewport.height <= 0) return [];

        return points.map((pt) => ({
            x: contentRect.left + (pt.sx / viewport.width) * contentRect.width,
            y: contentRect.top + (pt.sy / viewport.height) * contentRect.height,
        }));
    }, [routeData, contentRect]);

    if (env.currentCamera !== 'bird_eye' || screenPoints.length < 2) return null;

    const polylinePoints = screenPoints.map((p) => `${p.x},${p.y}`).join(' ');

    return (
        <div className="bird-eye-route-overlay">
            <svg>
                <polyline
                    points={polylinePoints}
                    fill="none"
                    stroke={ROUTE_COLOR}
                    strokeWidth={3}
                    strokeDasharray="3 5"
                    strokeLinecap="round"
                    strokeLinejoin="round"
                    opacity={0.9}
                />
            </svg>
        </div>
    );
};

export default BirdEyeRouteOverlay;
