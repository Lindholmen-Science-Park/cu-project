import type { SettingsBundleWorldV1 } from './types';

export type ApplyWorldHandlers = {
    applyTimeOfDay: (mins: number) => void;
    handleCameraHeightChange: (heightCm: number) => void;
    handleNavmeshModeChange: (mode: 'walking' | 'wheelchair') => void;
    handlePeopleToggle: () => void;
    peopleVisible: boolean;
};

export function applyWorldFromBundle(world: SettingsBundleWorldV1, handlers: ApplyWorldHandlers): void {
    if (world.timeOfDayMinutes != null) {
        handlers.applyTimeOfDay(world.timeOfDayMinutes);
    }
    if (world.cameraHeight != null) {
        handlers.handleCameraHeightChange(world.cameraHeight);
    }
    if (world.navmeshMode != null) {
        handlers.handleNavmeshModeChange(world.navmeshMode);
    }
    if (world.peopleVisible != null && world.peopleVisible !== handlers.peopleVisible) {
        handlers.handlePeopleToggle();
    }
}
