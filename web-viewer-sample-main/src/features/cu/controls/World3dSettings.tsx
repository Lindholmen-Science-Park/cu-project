import React from 'react';
import { useTranslation } from 'react-i18next';
import SettingsTrackSwitch from './SettingsTrackSwitch';
import eyeLeft from '../world3d-settings/eye-left.svg';
import eyeRight from '../world3d-settings/eye-right.svg';
import cameraTrack from '../world3d-settings/camera-track.svg';

const CAMERA_HEIGHT_MIN = 80;
const CAMERA_HEIGHT_MAX = 200;

export interface World3dSettingsProps {
    cameraHeight: number;
    onCameraHeightChange: (heightCm: number) => void;
    peopleVisible: boolean;
    onPeopleToggle: () => void;
}

const World3dSettings: React.FC<World3dSettingsProps> = ({
    cameraHeight,
    onCameraHeightChange,
    peopleVisible,
    onPeopleToggle,
}) => {
    const { t } = useTranslation();

    const onHeightInput = (e: React.ChangeEvent<HTMLInputElement>) => {
        const v = Number(e.target.value);
        if (Number.isFinite(v)) onCameraHeightChange(Math.min(CAMERA_HEIGHT_MAX, Math.max(CAMERA_HEIGHT_MIN, v)));
    };

    return (
        <div className="cu-settings-world3d">
            <section className="cu-settings-world3d-card" aria-labelledby="cu-w3d-camera-title">
                <h3 className="cu-settings-world3d-card-title" id="cu-w3d-camera-title">
                    {t('settings.cameraHeight')}
                </h3>
                <div className="cu-settings-world3d-slider-block">
                    <img src={eyeLeft} alt="" width={34} height={21} className="cu-settings-world3d-eye" draggable={false} />
                    <div className="cu-settings-world3d-slider-rail">
                        <img className="cu-settings-world3d-track-bg" src={cameraTrack} alt="" width={234} height={6} draggable={false} aria-hidden />
                        <input
                            type="range"
                            className="cu-settings-world3d-range"
                            min={CAMERA_HEIGHT_MIN}
                            max={CAMERA_HEIGHT_MAX}
                            step={1}
                            value={cameraHeight}
                            onChange={onHeightInput}
                            aria-label={t('settings.cameraHeight')}
                            aria-valuemin={CAMERA_HEIGHT_MIN}
                            aria-valuemax={CAMERA_HEIGHT_MAX}
                            aria-valuenow={cameraHeight}
                        />
                    </div>
                    <img src={eyeRight} alt="" width={34} height={21} className="cu-settings-world3d-eye" draggable={false} />
                </div>
            </section>

            <section className="cu-settings-world3d-card" aria-labelledby="cu-w3d-crowd-title">
                <h3 className="cu-settings-world3d-card-title" id="cu-w3d-crowd-title">
                    {t('settings.crowd')}
                </h3>
                <div className="cu-settings-world3d-toggle-host">
                    <span className="cu-settings-world3d-toggle-label" id="cu-w3d-crowd-lbl">
                        {t('settings.displayCrowd')}
                    </span>
                    <span className="cu-settings-world3d-toggle-state" aria-hidden>
                        {peopleVisible ? t('common.on') : t('common.off')}
                    </span>
                    <SettingsTrackSwitch
                        id="cu-w3d-crowd"
                        label={t('settings.displayCrowd')}
                        checked={peopleVisible}
                        onChange={(next) => {
                            if (next !== peopleVisible) onPeopleToggle();
                        }}
                    />
                </div>
            </section>
        </div>
    );
};

export default World3dSettings;
