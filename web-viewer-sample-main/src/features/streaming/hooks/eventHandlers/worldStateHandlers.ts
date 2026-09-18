import type { EventStateSetters } from './types';
import type { WeatherOption, SeasonOption } from '../../../cu/types';
import { cameraHeightToM } from '../../../cu/constants';
import { notifyViewTransitionKitReady } from '../../viewTransition';
import { getEnvironmentalSoundEngine, parseEnvironmentalSoundsConfig } from '../../audio/environmentalSoundEngine';
import { sendMessage } from '../../messaging';
import { setLastPlayerPoseFromKit } from '../../../cu/bookmarks/lastPlayerPose';
import {
    readStoredCameraHeightM,
} from '../../../../services/userPrefs/userPrefsStorage';
import {
    shouldDeferCameraHeightWorldSync,
} from '../../../../services/userPrefs/cameraHeightWorldSync';
import { parseCmsEventListItems } from '../../utils/cmsEventCatalog';
import { setKitFpsSample } from '../../overlays/kitFps/kitFpsStore';

const PRESET_TO_WEATHER: Record<string, WeatherOption> = {
    partlyCloudy: 'sun',
    clearSky: 'sun',
    cloudy: 'sun',
    overcast: 'sun',
    rainy: 'rain',
    darkStorm: 'rain',
    foggy: 'fog',
    snowy: 'snow',
    lightSnow: 'snow',
    heavySnow: 'snow',
};

function dayOfYearToSeason(day: number): SeasonOption {
    if (day >= 60 && day < 152) return 'spring';
    if (day >= 152 && day < 244) return 'summer';
    if (day >= 244 && day < 335) return 'autumn';
    return 'winter';
}

/** Apply zone catalog from Kit and ask for a fresh audibility snapshot (gains are not in worldStateSync). */
function applyEnvironmentalSoundsCatalogFromKit(raw: unknown, warnContext?: unknown): void {
    const config = parseEnvironmentalSoundsConfig(raw);
    if (!config && warnContext !== undefined) {
        console.warn('[environmentalSound] catalog disabled — select a CMS event with environmentalSound rows', warnContext);
    }
    getEnvironmentalSoundEngine().setConfig(config);
    if (!config) return;
    try {
        sendMessage('environmentalSounds.request', {});
    } catch {
        /* stream not ready */
    }
}

export function handleWorldStateEvents(event: any, s: EventStateSetters): boolean {
    if (event.event_type === 'kitFpsSync') {
        const p = event.payload ?? {};
        const fps = Number(p.fps);
        if (Number.isFinite(fps) && fps >= 0) {
            setKitFpsSample({
                fps,
                dtAvgMs: Number(p.dtAvgMs) || 0,
                dtWall: Number(p.dtWall) || 0,
            });
        }
        return true;
    }

    if (event.event_type === 'seasonChangeStarted') {
        return true;
    }
    if (event.event_type === 'seasonChangeCompleted') {
        notifyViewTransitionKitReady();
        return true;
    }

    if (event.event_type === 'environmentalSoundsStatus') {
        applyEnvironmentalSoundsCatalogFromKit(event.payload?.config, event.payload?.config);
        return true;
    }

    if (event.event_type === 'environmentalSoundAudibility') {
        getEnvironmentalSoundEngine().setAudibility(event.payload ?? null);
        return true;
    }

    if (event.event_type === 'playerPose') {
        const p = event.payload ?? {};
        if (Array.isArray(p.pos) && Array.isArray(p.forward) && Array.isArray(p.up)) {
            setLastPlayerPoseFromKit({
                pos: p.pos,
                forward: p.forward,
                bodyRotX: p.bodyRotX,
                bodyRotY: p.bodyRotY,
                bodyRotZ: p.bodyRotZ,
                camRotX: p.camRotX,
                camRotY: p.camRotY,
            });
        }
        return true;
    }

    if (event.event_type !== 'worldStateSync') return false;

    const p = event.payload ?? {};

    if (p.navmeshMode != null) s.setNavmeshMode(p.navmeshMode === 'wheelchair' ? 'wheelchair' : 'walking');
    if (p.navmeshBaking != null) s.setNavmeshBaking(!!p.navmeshBaking);
    if (p.peopleVisible != null) s.setPeopleVisible(!!p.peopleVisible);

    if (p.weatherPreset != null && s.setWeather) {
        const mapped = PRESET_TO_WEATHER[p.weatherPreset];
        if (mapped) s.setWeather(mapped);
    }
    if (p.season != null && s.setSeason) {
        const valid: SeasonOption[] = ['summer', 'spring', 'autumn', 'winter'];
        if (valid.includes(p.season as SeasonOption)) s.setSeason(p.season as SeasonOption);
    } else if (p.dayOfYear != null && s.setSeason) {
        s.setSeason(dayOfYearToSeason(Number(p.dayOfYear)));
    }
    if (p.timeOfDay != null && s.setTimeOfDayMinutes) {
        s.setTimeOfDayMinutes(Math.round(Number(p.timeOfDay) * 60));
    }

    if (p.cameraHeight != null && s.setCameraHeight) {
        s.setCameraHeight(
            shouldDeferCameraHeightWorldSync()
                ? readStoredCameraHeightM()
                : cameraHeightToM(Number(p.cameraHeight)),
        );
    }
    if (p.fogIntensity != null && s.setFogIntensity) s.setFogIntensity(Number(p.fogIntensity));
    if (p.timeOfDay != null && s.setTimeOfDay) s.setTimeOfDay(Number(p.timeOfDay));
    if (p.dayOfYear != null && s.setDayOfYear) s.setDayOfYear(Number(p.dayOfYear));
    if (p.cloudCoverage != null && s.setCloudCoverage) s.setCloudCoverage(Number(p.cloudCoverage));
    if (p.cumulusEnabled != null && s.setCumulusEnabled) s.setCumulusEnabled(!!p.cumulusEnabled);
    if (p.weatherPreset != null && s.setWeatherPreset) s.setWeatherPreset(String(p.weatherPreset));
    if (p.physicsState != null && s.setCurrentPhysics) s.setCurrentPhysics(p.physicsState === 'enabled' ? 'enabled' : 'disabled');

    if (p.cameraViewType != null) {
        const mapped = p.cameraViewType === 'firstPerson' ? 'first_person' : 'bird_eye';
        // Don't overwrite the web-only 'space' mode — Kit doesn't know about
        // it, and the user is currently in the globe overlay. The exit-back-
        // to-bird_eye flow already calls setCurrentCamera('bird_eye') from
        // handleCameraChange when the user clicks a pin.
        s.setCurrentCamera((cur) => (cur === 'space' ? cur : (mapped as any)));
        getEnvironmentalSoundEngine().snapSilentZoneGains();
    }

    if (p.movementSpeed != null && s.setMovementSpeed) s.setMovementSpeed(Number(p.movementSpeed));

    if (p.mediaContentTheme != null && s.setMediaContentTheme) {
        s.setMediaContentTheme(String(p.mediaContentTheme));
    }

    if ('cmsEvents' in p && s.setCmsEvents) {
        const items = parseCmsEventListItems(p.cmsEvents);
        s.setCmsEvents(items);
        // Empty `cmsEvents: []` is the world-state default *before* GET /events
        // finishes. That is not “zero events” — restore must wait.
        if (items.length > 0) {
            s.setCmsCatalogSynced?.(true);
        }
    }
    if (p.cmsCatalogReady === true) {
        s.setCmsCatalogSynced?.(true);
    }
    if ('selectedCmsEventId' in p && s.setSelectedCmsEventId) {
        const raw = p.selectedCmsEventId;
        s.setSelectedCmsEventId(raw == null || raw === '' ? null : String(raw));
    }

    if (p.accessibilityDiffOverlayVisible !== undefined && p.accessibilityDiffOverlayVisible !== null && s.setAccessibilityDiffVisible) {
        s.setAccessibilityDiffVisible(!!p.accessibilityDiffOverlayVisible);
    }
    if (p.navmeshDebugOverlayVisible !== undefined && p.navmeshDebugOverlayVisible !== null && s.setNavmeshDebugOverlayVisible) {
        s.setNavmeshDebugOverlayVisible(!!p.navmeshDebugOverlayVisible);
    }
    if (p.colliderDebugOverlayVisible !== undefined && p.colliderDebugOverlayVisible !== null && s.setColliderDebugOverlayVisible) {
        s.setColliderDebugOverlayVisible(!!p.colliderDebugOverlayVisible);
    }
    if (p.playerFlyMode !== undefined && p.playerFlyMode !== null && s.setPlayerFlyMode) {
        s.setPlayerFlyMode(!!p.playerFlyMode);
    }
    if (p.navmeshEdgeGuardianVisible !== undefined && p.navmeshEdgeGuardianVisible !== null && s.setNavmeshEdgeGuardianVisible) {
        s.setNavmeshEdgeGuardianVisible(!!p.navmeshEdgeGuardianVisible);
    }
    if (p.arenaRingsOverlayVisible !== undefined && p.arenaRingsOverlayVisible !== null && s.setArenaRingsOverlayVisible) {
        s.setArenaRingsOverlayVisible(!!p.arenaRingsOverlayVisible);
    }
    if ('environmentalSounds' in p) {
        applyEnvironmentalSoundsCatalogFromKit(p.environmentalSounds);
    }

    if (s.setFirstPersonLocation) {
        if (p.lastFirstPersonPosition != null && typeof p.lastFirstPersonPosition === 'object') {
            const fp = {
                x: Number(p.lastFirstPersonPosition.x),
                y: Number(p.lastFirstPersonPosition.y),
                z: Number(p.lastFirstPersonPosition.z),
            };
            s.setFirstPersonLocation(fp);
        } else if ('lastFirstPersonPosition' in p && p.lastFirstPersonPosition == null) {
            s.setFirstPersonLocation(null);
        }
    }

    return true;
}
