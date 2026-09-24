import type { EventStateSetters } from './types';
import { notifyXformViewCameraReady } from '../../overlays/xformViewCameraChannel';

export function handleCameraEvents(event: any, s: EventStateSetters): void {
    if (event.event_type === 'cameraDataVisualizationHeatmapStatus') {
        if (event.payload.active === true) {
            s.vizModeSwitchInFlightRef.current = false;
            s.setCameraDataVizMode('heatmap');
        } else if (event.payload.active === false && !s.vizModeSwitchInFlightRef.current) {
            s.setCameraDataVizMode('off');
            s.setCameraDataTimelineMeta(null);
        }
        if (event.payload.playback === 'timeline' || event.payload.playback === 'loop') {
            s.setCameraDataPlayback(event.payload.playback);
        }
        return;
    }

    if (event.event_type === 'cameraDataVisualizationDensityCloudStatus') {
        if (event.payload.active === true) {
            s.vizModeSwitchInFlightRef.current = false;
            s.setCameraDataVizMode('crowd_density');
        } else if (event.payload.active === false && !s.vizModeSwitchInFlightRef.current) {
            s.setCameraDataVizMode('off');
            s.setCameraDataTimelineMeta(null);
        }
        if (event.payload.playback === 'timeline' || event.payload.playback === 'loop') {
            s.setCameraDataPlayback(event.payload.playback);
        }
        return;
    }

    if (event.event_type === 'cameraDataVisualizationHeatmapTimeline') {
        const p = event.payload || {};
        const bins = Array.isArray(p.bins)
            ? p.bins.map((b: any, i: number) => ({
                index: Number(b.index ?? i),
                activity: Number(b.activity ?? 0),
                label: String(b.label ?? ''),
            }))
            : [];
        s.setCameraDataTimelineMeta({
            playback: 'timeline',
            binCount: Number(p.binCount ?? bins.length),
            bins,
            fullClipActivity: Number(p.fullClipActivity ?? 0),
            selectedStartBin: Number(p.selectedStartBin ?? 0),
            selectedEndBin: Number(p.selectedEndBin ?? Math.max(0, bins.length - 1)),
        });
        return;
    }

    if (event.event_type === 'cameraDataVisualizationTrackerStatus') {
        s.setCameraDataTrackerActive(event.payload.active === true);
        console.log(`Camera data tracker ${event.payload.active ? 'activated' : 'deactivated'}`);
        if (!event.payload.active) s.setCameraDataStats(null);
        return;
    }

    if (event.event_type === 'cameraDataVisualizationStats') {
        s.setCameraDataStats({
            current: event.payload.current || 0,
            unique_last_1m: event.payload.unique_last_1m || 0,
            avg_concurrent_1m: event.payload.avg_concurrent_1m || 0,
            traffic_level: event.payload.traffic_level || 'low',
        });
        return;
    }

    if (event.event_type === 'fixedCameraStatus') {
        const p = event.payload || {};
        s.setActiveFixedCamera(p.active === true && p.cameraId ? p.cameraId : null);
        return;
    }

    if (event.event_type === 'xformViewCameraReady') {
        // See xformViewCameraChannel.ts.
        const p = event.payload || {};
        notifyXformViewCameraReady({
            primPath: String(p.primPath || ''),
            ok: p.ok !== false,
        });
        return;
    }

    if (event.event_type === 'placedCamerasSync') {
        const p = event.payload || {};
        const cameras: { id: string; label: string; primPath?: string }[] = Array.isArray(p.cameras)
            ? p.cameras.map((c: any) => ({ id: String(c.id || ''), label: String(c.label || c.id || ''), primPath: c.primPath ? String(c.primPath) : undefined }))
            : [];
        s.setPlacedCameras(cameras);
        return;
    }

    if (event.event_type === 'placedCameraPosition') {
        const p = event.payload || {};
        const cameraId = String(p.cameraId || '');
        if (!cameraId) return;
        s.setPlacedCameraPosition({
            cameraId,
            x: Number(p.x) || 0,
            y: Number(p.y) || 0,
            z: Number(p.z) || 0,
            yaw: Number(p.yaw) || 0,
            pitch: Number(p.pitch) || 0,
            focalLength: Number(p.focalLength) || 12,
            lat: p.lat != null ? Number(p.lat) : undefined,
            lon: p.lon != null ? Number(p.lon) : undefined,
            geoReady: p.geoReady === true,
        });
        return;
    }

    if (event.event_type === 'cameraDepthStatus') {
        const p = event.payload || {};
        const status = String(p.status || 'idle');
        if (status === 'capturing') s.setCameraDepthStatus('capturing');
        else if (status === 'done') { s.setCameraDepthStatus('done'); s.setCameraDepthPointCount(Number(p.pointCount) || 0); console.log(`[camera_depth] Point cloud created: ${p.pointCount} points`); }
        else if (status === 'detecting') s.setCameraDepthStatus('detecting');
        else if (status === 'obstacles_done') { s.setCameraDepthStatus('obstacles_done'); s.setCameraDepthObstacleCount(Number(p.obstacleCount) || 0); console.log(`[camera_depth] Obstacle areas created: ${p.obstacleCount}`); }
        else if (status === 'cleared') { s.setCameraDepthStatus('idle'); s.setCameraDepthPointCount(0); s.setCameraDepthObstacleCount(0); s.setCameraDepthPointsVisible(true); s.setCameraDepthAreasVisible(true); console.log('[camera_depth] Point cloud and obstacles cleared'); }
        else if (status === 'toggle_update') {
            if (p.pointsVisible != null) s.setCameraDepthPointsVisible(Boolean(p.pointsVisible));
            if (p.areasVisible != null) s.setCameraDepthAreasVisible(Boolean(p.areasVisible));
        }
        else if (status === 'error') { s.setCameraDepthStatus('error'); console.error(`[camera_depth] Error: ${p.error}`); }
        return;
    }

    if (event.event_type === 'cameraDataCalcStatus') {
        const p = event.payload || {};
        const status = String(p.status || '');
        const active = Boolean(p.active);
        if (status === 'baking') { s.setCameraDataCalcBaking(true); }
        else { s.setCameraDataCalcBaking(false); s.setCameraDataCalcActive(active); }
        return;
    }
}
