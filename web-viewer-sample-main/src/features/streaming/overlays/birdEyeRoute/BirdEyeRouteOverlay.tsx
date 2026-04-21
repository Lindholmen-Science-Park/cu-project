import React, { useEffect, useMemo, useRef, useState } from 'react';
import { useControl, useEnvironment, useNavigation, useStream } from '../../contexts';
import { computeVideoContentRect, type ContentRect } from '../overlayUtils';
import flagPennantUrl from '../../widgets/directions-icons/flag-pennant.svg';
import mapPinUrl from '../../../cu/figma-export-icons/MapPinSimpleArea.svg';
import './BirdEyeRouteOverlay.css';

const VIDEO_ID = 'remote-video';

/**
 * Bird's-eye dashed route from Kit (`birdEyeRouteOverlay` → `birdEyeRoutePoints`).
 * Endpoint bubbles (flag + map pin) show during map-marker "Get directions" preview.
 */
const BirdEyeRouteOverlay: React.FC = () => {
    const ctrl = useControl();
    const env = useEnvironment();
    const nav = useNavigation();
    const stream = useStream();
    const rootRef = useRef<HTMLDivElement | null>(null);
    const [contentRect, setContentRect] = useState<ContentRect | null>(null);

    const data = ctrl.birdEyeRoutePoints;
    const directionsPreview =
        nav.mapMarkerDirectionsPreview != null && !nav.movingToPoiId;
    // When the user flips the start/end inputs in the directions panel, the
    // panel-side icons swap. The map markers must follow so the same
    // semantics ("which end is the destination") are presented consistently.
    // The route polyline is always Kit's first→last path, so we just swap
    // which icon goes on which endpoint without touching the geometry.
    const swapped = nav.mapMarkerDirectionsSwapped;

    useEffect(() => {
        const video = document.getElementById(VIDEO_ID) as HTMLVideoElement | null;
        if (!video) return;

        let raf = 0;
        const refresh = () => {
            try {
                setContentRect(computeVideoContentRect(video));
            } catch {
                setContentRect(null);
            }
        };
        const onResize = () => {
            cancelAnimationFrame(raf);
            raf = requestAnimationFrame(refresh);
        };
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
        if (!data?.points?.length) return;
        const video = document.getElementById(VIDEO_ID) as HTMLVideoElement | null;
        if (!video) return;
        try {
            setContentRect(computeVideoContentRect(video));
        } catch {
            /* ignore */
        }
    }, [data?.points, data?.viewport]);

    const layout = useMemo(() => {
        if (
            stream.sceneLoading ||
            env.currentCamera !== 'bird_eye' ||
            !data?.points?.length ||
            data.points.length < 2 ||
            !data.viewport ||
            data.viewport.width <= 0 ||
            data.viewport.height <= 0 ||
            !contentRect
        ) {
            return null;
        }

        const vp = data.viewport;
        const rootRect = rootRef.current?.getBoundingClientRect() ?? { left: 0, top: 0 };

        const mapPt = (sx: number, sy: number) => {
            const xClient = contentRect.left + (sx / vp.width) * contentRect.width;
            const yClient = contentRect.top + (sy / vp.height) * contentRect.height;
            return { x: xClient - rootRect.left, y: yClient - rootRect.top };
        };

        const mapped = data.points.map((p) => mapPt(p.sx, p.sy));
        const polylinePoints = mapped.map((p) => `${p.x},${p.y}`).join(' ');

        const first = mapped[0];
        const last = mapped[mapped.length - 1];

        return { polylinePoints, first, last, showBubbles: directionsPreview };
    }, [stream.sceneLoading, env.currentCamera, data, contentRect, directionsPreview]);

    if (!layout) return null;

    return (
        <div ref={rootRef} className="bird-eye-route-overlay" aria-hidden={!layout.showBubbles}>
            <svg className="bird-eye-route-overlay__svg" width="100%" height="100%">
                <polyline
                    className="bird-eye-route-overlay__track"
                    fill="none"
                    points={layout.polylinePoints}
                />
            </svg>
            {layout.showBubbles ? (
                <>
                    <div
                        className="bird-eye-route-bubble bird-eye-route-bubble--start"
                        style={{ left: layout.first.x, top: layout.first.y }}
                    >
                        <img
                            src={swapped ? flagPennantUrl : mapPinUrl}
                            alt=""
                            width={22}
                            height={22}
                            draggable={false}
                        />
                        <span className="bird-eye-route-bubble__pointer" aria-hidden />
                        <span className="bird-eye-route-bubble__ground" aria-hidden>
                            <span className="bird-eye-route-bubble__ground-dot" />
                        </span>
                    </div>
                    <div
                        className="bird-eye-route-bubble bird-eye-route-bubble--destination"
                        style={{ left: layout.last.x, top: layout.last.y }}
                    >
                        <img
                            src={swapped ? mapPinUrl : flagPennantUrl}
                            alt=""
                            width={22}
                            height={22}
                            draggable={false}
                        />
                        <span className="bird-eye-route-bubble__pointer" aria-hidden />
                    </div>
                </>
            ) : null}
        </div>
    );
};

export default BirdEyeRouteOverlay;
