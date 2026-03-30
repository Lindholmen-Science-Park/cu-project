import { notifyViewTransitionKitReady } from '../../viewTransition';
import type { EventStateSetters } from './types';

export function handleSceneEvents(event: any, s: EventStateSetters): void {
    if (event.event_type === 'viewTransitionReady') {
        notifyViewTransitionKitReady();
        return;
    }

    if (event.event_type === 'scene.loaded') {
        const vt = String((event.payload || {}).viewType || '');
        if (vt === 'firstPerson') s.setCurrentCamera('first_person');
        else if (vt === 'birdEye') s.setCurrentCamera('bird_eye');
        return;
    }

    if (event.event_type === 'sceneListSync') {
        const list = event.payload?.scenes;
        if (Array.isArray(list)) {
            s.setAvailableScenes(list.map((sc: any) => ({ id: String(sc.id || ''), label: String(sc.label || sc.id || '') })));
        }
        return;
    }

    if (event.event_type === 'stadiumLodResponse') {
        const p = event.payload || {};
        if (p.result === 'success' && p.lod) {
            s.setStadiumLodLight(p.lod === 'full');
        }
        return;
    }

    if (event.event_type === 'peopleToggleStatus') {
        s.setPeopleVisible(event.payload.enabled === true);
        console.log(`People: enabled=${event.payload.enabled}`);
        return;
    }

    if (event.event_type === 'lightCullingToggleStatus') {
        s.setLightCullingEnabled(event.payload.enabled === true);
        console.log(`Light culling: enabled=${event.payload.enabled}`);
        return;
    }

    if (event.event_type === 'tileCullingToggleStatus') {
        s.setTileCullingEnabled(event.payload.enabled === true);
        console.log(`Tile culling: enabled=${event.payload.enabled}`);
        return;
    }

    if (event.event_type === 'npcStatus') {
        const p = event.payload || {};
        const id = String(p.npcId || '');
        if (id.startsWith('test_npc_')) s.setNpcTestActive(p.active === true);
        return;
    }

    if (event.event_type === 'npcArrived') {
        const p = event.payload || {};
        const id = String(p.npcId || '');
        if (id.startsWith('test_npc_')) s.setNpcTestActive(false);
        return;
    }

    if (event.event_type === 'maintenanceBotStatus') {
        s.setMaintenanceBotsActive((event.payload || {}).active === true);
        return;
    }

    if (event.event_type === 'maintenanceBotIncidentUpdate') {
        const p = event.payload || {};
        const eta = p.eta != null ? ` ETA=${p.eta}s` : '';
        console.log(`[MaintenanceBot] ${p.action || ''}: bot=${p.botId || '?'} incident=${p.incidentId || '?'} severity=${p.severity ?? '?'} status=${p.status || ''}${eta}`);
        return;
    }

    if (event.event_type === 'soundDataCalcStatus') {
        const p = event.payload || {};
        const status = String(p.status || '');
        const active = Boolean(p.active);
        if (status === 'baking') { s.setSoundDataCalcBaking(true); }
        else { s.setSoundDataCalcBaking(false); s.setSoundDataCalcActive(active); }
        return;
    }

    if (event.event_type === 'viewportCaptureResult') {
        const p = event.payload || {};
        const status = String(p.status || '');
        if (status === 'capturing') {
            s.setViewportCaptureStatus('capturing');
        } else if (status === 'ready') {
            const port = Number(p.port);
            const captureId = String(p.captureId || '');
            const filename = String(p.filename || 'capture.jpg');
            const host = window.location.hostname || '127.0.0.1';
            const url = `http://${host}:${port}/${captureId}`;
            const link = document.createElement('a');
            link.href = url;
            link.download = filename;
            link.click();
            s.setViewportCaptureStatus('idle');
            console.log(`[viewport_capture] Downloading rendered capture ${p.width}x${p.height} from ${url}`);
        } else if (status === 'error') {
            console.error(`[viewport_capture] Error: ${p.error}`);
            s.setViewportCaptureStatus('idle');
        }
        return;
    }
}
