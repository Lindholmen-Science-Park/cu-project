import React, { useCallback, useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { sendMessage } from '../../streaming/messaging';
import SettingsTrackSwitch from './SettingsTrackSwitch';
import { CameraHeightIconHigh } from '../world3d-settings/CameraHeightIconHigh';
import { CameraHeightIconLow } from '../world3d-settings/CameraHeightIconLow';
import timeSliderTrack from '../world3d-settings/track-254.svg';
import personWalk from '../world3d-settings/person-walk.svg';
import moonStars from '../world3d-settings/moon-stars.svg';
import sunHorizon from '../world3d-settings/sun-horizon.svg';
import wheelchairAccessible from '../world3d-settings/wheelchair-accessible.svg';
import { useEnvironment } from '../../streaming/contexts';
import { useControl } from '../../streaming/contexts';
import { CU_SLIDER_MAX_MINUTES, CU_SLIDER_MIN_MINUTES } from '../constants';

/**
 * Five discrete character heights shown to the user.
 * Camera height = character height − 15 cm ("eye" sits ~15 cm below the top
 * of the character's head), which is what we send to Kit.
 */
const HEIGHT_STEPS = [
    { label: '1m',   cameraHeight: 85  },
    { label: '1m20', cameraHeight: 105 },
    { label: '1m40', cameraHeight: 125 },
    { label: '1m70', cameraHeight: 155 },
    { label: '1m95', cameraHeight: 180 },
] as const;

const STORAGE_EXPLORING = 'cu.settings.world3dExploringMode';
type ExploringMode = 'walking' | 'wheelchair';

const TIME_TICK_MINUTES = [8 * 60, 12 * 60, 16 * 60, 19 * 60, 24 * 60] as const;
const TIME_TICK_LABEL_KEYS = [
    'settings.timeOfDay0800',
    'settings.timeOfDay1200',
    'settings.timeOfDay1600',
    'settings.timeOfDay1900',
    'settings.timeOfDay0000',
] as const;

function loadExploringMode(): ExploringMode {
    try {
        const r = window.localStorage.getItem(STORAGE_EXPLORING);
        if (r === 'walking' || r === 'wheelchair') return r;
    } catch {
        /* ignore */
    }
    return 'walking';
}

const World3dSettings: React.FC = () => {
    const { cameraHeight, handleCameraHeightChange, timeOfDayMinutes, applyTimeOfDay } = useEnvironment();
    const { peopleVisible, handlePeopleToggle, poiMarkersVisible, handlePoiMarkersToggle } = useControl();
    const { t } = useTranslation();

    const [exploringMode, setExploringMode] = useState<ExploringMode>(loadExploringMode);

    useEffect(() => {
        try {
            window.localStorage.setItem(STORAGE_EXPLORING, exploringMode);
        } catch {
            /* ignore */
        }
        try {
            sendMessage('explorationModePreference', { mode: exploringMode });
        } catch {
            /* ignore */
        }
    }, [exploringMode]);

    // Snap current cameraHeight to the nearest step index for display.
    const heightIndex = HEIGHT_STEPS.reduce(
        (best, step, i) =>
            Math.abs(step.cameraHeight - cameraHeight) <
            Math.abs(HEIGHT_STEPS[best].cameraHeight - cameraHeight)
                ? i
                : best,
        0,
    );

    const onHeightInput = (e: React.ChangeEvent<HTMLInputElement>) => {
        const idx = Number(e.target.value);
        if (idx >= 0 && idx < HEIGHT_STEPS.length) {
            handleCameraHeightChange(HEIGHT_STEPS[idx].cameraHeight);
        }
    };

    const onTimeInput = (e: React.ChangeEvent<HTMLInputElement>) => {
        const v = Number(e.target.value);
        if (Number.isFinite(v)) {
            applyTimeOfDay(Math.min(CU_SLIDER_MAX_MINUTES, Math.max(CU_SLIDER_MIN_MINUTES, Math.round(v))));
        }
    };

    const setExploring = useCallback((mode: ExploringMode) => {
        setExploringMode(mode);
    }, []);

    return (
        <div className="cu-settings-world3d">
            <section
                className="cu-settings-world3d-card cu-settings-world3d-card--time-of-day"
                aria-labelledby="cu-w3d-time-title"
            >
                <h3 className="cu-settings-world3d-card-title" id="cu-w3d-time-title">
                    {t('settings.timeOfDay')}
                </h3>
                <div className="cu-settings-world3d-time-slider-stack">
                    <div className="cu-settings-world3d-slider-block cu-settings-world3d-slider-block--time-of-day">
                        <img
                            src={sunHorizon}
                            alt=""
                            width={24}
                            height={24}
                            className="cu-settings-world3d-time-icon"
                            draggable={false}
                        />
                        <div className="cu-settings-world3d-slider-rail cu-settings-world3d-slider-rail--time-of-day">
                            <img className="cu-settings-world3d-track-bg" src={timeSliderTrack} alt="" width={254} height={6} draggable={false} aria-hidden={true} />
                            <input
                                type="range"
                                className="cu-settings-world3d-range cu-settings-world3d-range--time-of-day"
                                min={CU_SLIDER_MIN_MINUTES}
                                max={CU_SLIDER_MAX_MINUTES}
                                step={1}
                                value={timeOfDayMinutes}
                                onChange={onTimeInput}
                                aria-label={t('settings.timeOfDay')}
                                aria-valuemin={CU_SLIDER_MIN_MINUTES}
                                aria-valuemax={CU_SLIDER_MAX_MINUTES}
                                aria-valuenow={timeOfDayMinutes}
                            />
                        </div>
                        <img
                            src={moonStars}
                            alt=""
                            width={24}
                            height={24}
                            className="cu-settings-world3d-time-icon cu-settings-world3d-time-icon--moon"
                            draggable={false}
                        />
                    </div>
                    <div className="cu-settings-world3d-time-ticks" aria-hidden={true}>
                        {TIME_TICK_LABEL_KEYS.map((key, i) => (
                            <span key={TIME_TICK_MINUTES[i]} className="cu-settings-world3d-time-tick">
                                {t(key)}
                            </span>
                        ))}
                    </div>
                </div>
            </section>

            <section className="cu-settings-world3d-card cu-settings-world3d-card--camera-height" aria-labelledby="cu-w3d-camera-title">
                <h3 className="cu-settings-world3d-card-title" id="cu-w3d-camera-title">
                    {t('settings.cameraHeight')}
                </h3>
                <div className="cu-settings-world3d-camera-slider-block" role="group" aria-labelledby="cu-w3d-camera-title">
                    <div className="cu-settings-world3d-camera-slider-row">
                        <div className="cu-settings-world3d-camera-slider-rail">
                            <CameraHeightIconLow className="cu-settings-world3d-camera-end-icon" />
                            <div className="cu-settings-world3d-camera-track-wrap">
                                <img
                                    className="cu-settings-world3d-track-bg"
                                    src={timeSliderTrack}
                                    alt=""
                                    width={254}
                                    height={6}
                                    draggable={false}
                                    aria-hidden={true}
                                />
                                <input
                                    type="range"
                                    id="cu-w3d-camera-height-slider"
                                    className="cu-settings-world3d-range cu-settings-world3d-range--camera-height"
                                    min={0}
                                    max={HEIGHT_STEPS.length - 1}
                                    step={1}
                                    value={heightIndex}
                                    onChange={onHeightInput}
                                    aria-label={t('settings.cameraHeight')}
                                    aria-valuemin={0}
                                    aria-valuemax={HEIGHT_STEPS.length - 1}
                                    aria-valuenow={heightIndex}
                                    aria-valuetext={HEIGHT_STEPS[heightIndex].label}
                                />
                            </div>
                            <CameraHeightIconHigh className="cu-settings-world3d-camera-end-icon" />
                        </div>
                    </div>
                    <div className="cu-settings-world3d-camera-ticks" aria-hidden={true}>
                        {HEIGHT_STEPS.map((step) => (
                            <span key={step.label}>{step.label}</span>
                        ))}
                    </div>
                </div>
            </section>

            <section
                className="cu-settings-world3d-card cu-settings-world3d-card--display"
                aria-labelledby="cu-w3d-display-title"
            >
                <h3 className="cu-settings-world3d-card-title" id="cu-w3d-display-title">
                    {t('settings.display')}
                </h3>
                <div className="cu-settings-world3d-toggle-stack">
                    <div className="cu-settings-toggle-row">
                        <span className="cu-settings-toggle-row-label" id="cu-w3d-crowd-lbl">
                            {t('settings.displayCrowd')}
                        </span>
                        <span className="cu-settings-toggle-row-state" aria-hidden={true}>
                            {peopleVisible ? t('common.on') : t('common.off')}
                        </span>
                        <SettingsTrackSwitch
                            id="cu-w3d-crowd"
                            label={t('settings.displayCrowd')}
                            checked={peopleVisible}
                            onChange={(next) => {
                                if (next !== peopleVisible) handlePeopleToggle();
                            }}
                        />
                    </div>
                    <div className="cu-settings-toggle-row">
                        <span className="cu-settings-toggle-row-label" id="cu-w3d-signs-lbl">
                            {t('settings.showSigns')}
                        </span>
                        <span className="cu-settings-toggle-row-state" aria-hidden={true}>
                            {poiMarkersVisible ? t('common.on') : t('common.off')}
                        </span>
                        <SettingsTrackSwitch
                            id="cu-w3d-signs"
                            label={t('settings.showSigns')}
                            checked={poiMarkersVisible}
                            onChange={(next) => {
                                if (next !== poiMarkersVisible) handlePoiMarkersToggle();
                            }}
                        />
                    </div>
                </div>
            </section>

            <section
                className="cu-settings-world3d-card cu-settings-world3d-card--exploring-mode"
                aria-labelledby="cu-w3d-explore-title"
            >
                <h3 className="cu-settings-world3d-card-title" id="cu-w3d-explore-title">
                    {t('settings.exploringMode')}
                </h3>
                <div className="cu-settings-world3d-explore" role="radiogroup" aria-label={t('settings.exploringMode')}>
                    <button
                        type="button"
                        role="radio"
                        aria-checked={exploringMode === 'walking'}
                        className={`cu-settings-world3d-explore-btn${exploringMode === 'walking' ? ' cu-settings-world3d-explore-btn--active' : ''}`}
                        onClick={() => setExploring('walking')}
                    >
                        <img src={personWalk} alt="" width={22} height={22} className="cu-settings-world3d-explore-btn-icon" draggable={false} />
                        <span className="cu-settings-world3d-explore-btn-label">{t('settings.walking')}</span>
                    </button>
                    <button
                        type="button"
                        role="radio"
                        aria-checked={exploringMode === 'wheelchair'}
                        className={`cu-settings-world3d-explore-btn${exploringMode === 'wheelchair' ? ' cu-settings-world3d-explore-btn--active' : ''}`}
                        onClick={() => setExploring('wheelchair')}
                    >
                        <img src={wheelchairAccessible} alt="" width={22} height={22} className="cu-settings-world3d-explore-btn-icon" draggable={false} />
                        <span className="cu-settings-world3d-explore-btn-label">{t('settings.wheelchair')}</span>
                    </button>
                </div>
            </section>
        </div>
    );
};

export default World3dSettings;
