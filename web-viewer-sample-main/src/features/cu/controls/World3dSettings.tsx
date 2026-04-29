import React, { useCallback, useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { sendMessage } from '../../streaming/messaging';
import SettingsTrackSwitch from './SettingsTrackSwitch';
import RangeTrackWithIcons from './RangeTrackWithIcons';
import CuDiscreteSliderTicks from './CuDiscreteSliderTicks';
import CuCameraHeightSlider from './CuCameraHeightSlider';
import { SettingsIconAssets, SettingsSliderEndIcons } from './settings-icons/SettingsIcons';
import { useEnvironment } from '../../streaming/contexts';
import { useControl } from '../../streaming/contexts';
import { CU_SLIDER_MAX_MINUTES, CU_SLIDER_MIN_MINUTES } from '../constants';

const STORAGE_EXPLORING = 'cu.settings.world3dExploringMode';
type ExploringMode = 'walking' | 'wheelchair';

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
    const { timeOfDayMinutes, applyTimeOfDay } = useEnvironment();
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
                    <RangeTrackWithIcons
                        railClassName="cu-settings-world3d-slider-block cu-settings-world3d-slider-block--time-of-day"
                        startIconClassName="cu-settings-world3d-time-icon"
                        endIconClassName="cu-settings-world3d-time-icon cu-settings-world3d-time-icon--moon"
                        trackWrapClassName="cu-settings-world3d-slider-rail-inner-time"
                        trackClassName="cu-settings-world3d-track-bg"
                        trackSrc={SettingsIconAssets.track254}
                        startIcon={SettingsSliderEndIcons.worldTimeStart}
                        endIcon={SettingsSliderEndIcons.worldTimeEnd}
                        trackColumnClassName="cu-settings-world3d-time-track-column cu-settings-world3d-slider-rail--time-of-day"
                        belowTrack={
                            <CuDiscreteSliderTicks
                                labels={TIME_TICK_LABEL_KEYS.map((key) => t(key))}
                                className="cu-discrete-slider-ticks--under-world3d-time-track"
                            />
                        }
                    >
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
                    </RangeTrackWithIcons>
                </div>
            </section>

            <section className="cu-settings-world3d-card cu-settings-world3d-card--camera-height" aria-labelledby="cu-w3d-camera-title">
                <h3 className="cu-settings-world3d-card-title" id="cu-w3d-camera-title">
                    {t('settings.cameraHeight')}
                </h3>
                <div className="cu-settings-world3d-camera-slider-block" role="group" aria-labelledby="cu-w3d-camera-title">
                    <div className="cu-settings-world3d-camera-slider-row">
                        <CuCameraHeightSlider variant="world3d" />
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
                        <img src={SettingsIconAssets.personWalkExplore} alt="" width={22} height={22} className="cu-settings-world3d-explore-btn-icon" draggable={false} />
                        <span className="cu-settings-world3d-explore-btn-label">{t('settings.walking')}</span>
                    </button>
                    <button
                        type="button"
                        role="radio"
                        aria-checked={exploringMode === 'wheelchair'}
                        className={`cu-settings-world3d-explore-btn${exploringMode === 'wheelchair' ? ' cu-settings-world3d-explore-btn--active' : ''}`}
                        onClick={() => setExploring('wheelchair')}
                    >
                        <img src={SettingsIconAssets.wheelchairAccessible} alt="" width={22} height={22} className="cu-settings-world3d-explore-btn-icon" draggable={false} />
                        <span className="cu-settings-world3d-explore-btn-label">{t('settings.wheelchair')}</span>
                    </button>
                </div>
            </section>
        </div>
    );
};

export default World3dSettings;
