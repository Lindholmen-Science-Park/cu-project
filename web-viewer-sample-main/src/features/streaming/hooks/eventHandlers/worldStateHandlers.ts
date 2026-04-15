import type { EventStateSetters } from './types';
import type { WeatherOption, SeasonOption } from '../../../cu/types';
import { notifyViewTransitionKitReady } from '../../viewTransition';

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

export function handleWorldStateEvents(event: any, s: EventStateSetters): boolean {
    if (event.event_type === 'seasonChangeStarted') {
        return true;
    }
    if (event.event_type === 'seasonChangeCompleted') {
        notifyViewTransitionKitReady();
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

    if (p.cameraHeight != null && s.setCameraHeight) s.setCameraHeight(Number(p.cameraHeight));
    if (p.fogIntensity != null && s.setFogIntensity) s.setFogIntensity(Number(p.fogIntensity));
    if (p.timeOfDay != null && s.setTimeOfDay) s.setTimeOfDay(Number(p.timeOfDay));
    if (p.dayOfYear != null && s.setDayOfYear) s.setDayOfYear(Number(p.dayOfYear));
    if (p.cloudCoverage != null && s.setCloudCoverage) s.setCloudCoverage(Number(p.cloudCoverage));
    if (p.cumulusEnabled != null && s.setCumulusEnabled) s.setCumulusEnabled(!!p.cumulusEnabled);
    if (p.weatherPreset != null && s.setWeatherPreset) s.setWeatherPreset(String(p.weatherPreset));
    if (p.physicsState != null && s.setCurrentPhysics) s.setCurrentPhysics(p.physicsState === 'enabled' ? 'enabled' : 'disabled');

    if (p.cameraViewType != null) {
        const mapped = p.cameraViewType === 'firstPerson' ? 'first_person' : 'bird_eye';
        s.setCurrentCamera(mapped as any);
    }

    if (p.movementSpeed != null && s.setMovementSpeed) s.setMovementSpeed(Number(p.movementSpeed));

    if (s.setFirstPersonLocation) {
        if (p.lastFirstPersonPosition != null && typeof p.lastFirstPersonPosition === 'object') {
            s.setFirstPersonLocation({
                x: Number(p.lastFirstPersonPosition.x),
                y: Number(p.lastFirstPersonPosition.y),
                z: Number(p.lastFirstPersonPosition.z),
            });
        } else if ('lastFirstPersonPosition' in p && p.lastFirstPersonPosition == null) {
            s.setFirstPersonLocation(null);
        }
    }

    return true;
}
