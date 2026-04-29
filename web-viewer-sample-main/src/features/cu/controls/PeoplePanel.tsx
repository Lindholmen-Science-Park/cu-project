import React, { useEffect } from 'react';
import { useTranslation } from 'react-i18next';
import {
    CU_SLIDER_MIN_MINUTES,
    CU_SLIDER_MAX_MINUTES,
    formatTimeOfDayLabelHh,
} from '../constants';
import WeatherSeasonPicker from './WeatherSeasonPicker';
import PanelCloseButton from './PanelCloseButton';
import RangeTrackWithIcons from './RangeTrackWithIcons';
import CuDiscreteSliderTicks from './CuDiscreteSliderTicks';
import CuCameraHeightSlider from './CuCameraHeightSlider';
import { SettingsIconAssets, SettingsSliderEndIcons } from './settings-icons/SettingsIcons';
import { useControl, useEnvironment } from '../../streaming/contexts';
import './PeoplePanel.css';

/** Quick settings: optional Weather row (seasons row is always shown when not overview-only). */
const SHOW_WEATHER_IN_QUICK_SETTINGS = false;

/** Quick settings: “Show crowd” row — set `true` to show again. */
const SHOW_DISPLAY_CROWD_IN_QUICK_SETTINGS = false;

interface PeoplePanelProps {
    onClose: () => void;
    /** In bird's-eye (overview), show only time-of-day slider and close — no weather/seasons/crowd. */
    overviewTimeOnly?: boolean;
}

const PeoplePanel: React.FC<PeoplePanelProps> = ({ onClose, overviewTimeOnly = false }) => {
    const { timeOfDayMinutes, applyTimeOfDay } = useEnvironment();
    const { peopleVisible, handlePeopleToggle } = useControl();
    const { t } = useTranslation();

    // WCAG 2.1.1 — Escape closes the dialog from anywhere on the page.
    useEffect(() => {
        const onKeyDown = (e: KeyboardEvent) => {
            if (e.key === 'Escape') onClose();
        };
        window.addEventListener('keydown', onKeyDown);
        return () => window.removeEventListener('keydown', onKeyDown);
    }, [onClose]);

    const timeSliderMinutes =
        timeOfDayMinutes === 0
            ? CU_SLIDER_MAX_MINUTES
            : Math.max(CU_SLIDER_MIN_MINUTES, Math.min(CU_SLIDER_MAX_MINUTES, timeOfDayMinutes));

    return (
        <div
            className={`cu-people-panel cu-people-card cu-world-settings-panel${overviewTimeOnly ? ' cu-people-card--overview-time-only' : ''}`}
            role="dialog"
            aria-modal="true"
            aria-labelledby="cu-world-settings-title"
        >
            <div className="cu-weather-inner">
                <div className="cu-weather-container">
                    <div className="cu-world-settings-header">
                        <h2 className="cu-world-settings-title" id="cu-world-settings-title">
                            {t('people.quickSettingsTitle')}
                        </h2>
                        <div className="cu-world-settings-header-actions">
                            <PanelCloseButton onClick={onClose} />
                        </div>
                    </div>

                    <div className="cu-weather-time-block">
                        <span className="cu-weather-sublabel" id="cu-time-of-day-label">
                            {t('people.timeOfDay')}
                        </span>
                        <div
                            className="cu-time-slider-block"
                            role="group"
                            aria-labelledby="cu-time-of-day-label"
                        >
                            <div className="cu-time-slider-stack">
                                <RangeTrackWithIcons
                                    railClassName="cu-time-slider-rail cu-time-slider-rail--quick"
                                    startIconClassName="cu-time-slider-end-icon"
                                    endIconClassName="cu-time-slider-end-icon"
                                    trackWrapClassName="cu-time-slider-track-wrap cu-time-slider-track-wrap--230"
                                    trackClassName="cu-time-slider-track-img"
                                    trackSrc={SettingsIconAssets.track254}
                                    startIcon={SettingsSliderEndIcons.quickTimeStart}
                                    endIcon={SettingsSliderEndIcons.quickTimeEnd}
                                >
                                    <input
                                        id="cu-time-of-day-slider"
                                        type="range"
                                        className="cu-time-slider"
                                        min={CU_SLIDER_MIN_MINUTES}
                                        max={CU_SLIDER_MAX_MINUTES}
                                        step={60}
                                        value={timeSliderMinutes}
                                        onChange={(e) => {
                                            const raw = Number(e.target.value);
                                            applyTimeOfDay(raw >= CU_SLIDER_MAX_MINUTES ? 0 : raw);
                                        }}
                                        aria-label={t('people.timeOfDayAria')}
                                        aria-valuemin={CU_SLIDER_MIN_MINUTES}
                                        aria-valuemax={CU_SLIDER_MAX_MINUTES}
                                        aria-valuenow={timeSliderMinutes}
                                        aria-valuetext={formatTimeOfDayLabelHh(timeOfDayMinutes)}
                                    />
                                </RangeTrackWithIcons>
                                <CuDiscreteSliderTicks
                                    labels={[
                                        t('people.timeTick08'),
                                        t('people.timeTick12'),
                                        t('people.timeTick16'),
                                        t('people.timeTick19'),
                                        t('people.timeTick00'),
                                    ]}
                                    className="cu-discrete-slider-ticks--quick"
                                />
                            </div>
                        </div>
                    </div>

                    {!overviewTimeOnly && (
                        <WeatherSeasonPicker showWeather={SHOW_WEATHER_IN_QUICK_SETTINGS} />
                    )}

                    {!overviewTimeOnly && (
                        <div className="cu-weather-time-block">
                            <span className="cu-weather-sublabel" id="cu-quick-camera-height-label">
                                {t('settings.cameraHeight')}
                            </span>
                            <div
                                className="cu-time-slider-block"
                                role="group"
                                aria-labelledby="cu-quick-camera-height-label"
                            >
                                <CuCameraHeightSlider variant="quick" />
                            </div>
                        </div>
                    )}

                    {!overviewTimeOnly && SHOW_DISPLAY_CROWD_IN_QUICK_SETTINGS && (
                    <div
                        className="cu-display-crowd-box"
                        role="group"
                        aria-labelledby="cu-display-crowd-label"
                    >
                        <span className="cu-weather-sublabel cu-display-crowd-heading" id="cu-display-crowd-label">
                            {t('settings.displayCrowd')}
                        </span>
                        <div className="cu-display-crowd-toggle-wrap">
                            <span className="cu-display-crowd-state" aria-hidden>
                                {peopleVisible ? t('common.on') : t('common.off')}
                            </span>
                            <button
                                type="button"
                                className={`cu-display-crowd-switch${peopleVisible ? ' cu-display-crowd-switch--on' : ''}`}
                                role="switch"
                                aria-checked={peopleVisible}
                                aria-labelledby="cu-display-crowd-label"
                                onClick={handlePeopleToggle}
                            >
                                <span className="cu-display-crowd-thumb" />
                            </button>
                        </div>
                    </div>
                    )}
                </div>
            </div>
        </div>
    );
};

export default PeoplePanel;
