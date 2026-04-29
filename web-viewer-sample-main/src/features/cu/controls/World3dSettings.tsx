import React, { useCallback, useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { sendMessage } from '../../streaming/messaging';
import SettingsTrackSwitch from './SettingsTrackSwitch';
import CuCameraHeightSlider from './CuCameraHeightSlider';
import CuTimeOfDaySlider from './CuTimeOfDaySlider';
import { SettingsIconAssets } from './settings-icons/SettingsIcons';
import { useControl } from '../../streaming/contexts';

const STORAGE_EXPLORING = 'cu.settings.world3dExploringMode';
type ExploringMode = 'walking' | 'wheelchair';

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
                <CuTimeOfDaySlider variant="world3d" />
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
