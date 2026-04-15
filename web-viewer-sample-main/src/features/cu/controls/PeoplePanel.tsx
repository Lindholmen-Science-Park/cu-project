import React from 'react';
import { useTranslation } from 'react-i18next';
import {
    CU_SLIDER_MIN_MINUTES,
    CU_SLIDER_MAX_MINUTES,
    formatTimeOfDayLabelHh,
} from '../constants';
import WeatherSeasonPicker from './WeatherSeasonPicker';
import PanelCloseButton from './PanelCloseButton';
import PanelSettingsButton from './PanelSettingsButton';
import trackSvg from '../figma-export-icons/Track.svg';
import sunHorizonSvg from '../figma-export-icons/SunHorizon.svg';
import moonStarsSvg from '../figma-export-icons/MoonStars.svg';
import { useEnvironment } from '../../streaming/contexts';
import { useNavigation } from '../../streaming/contexts';
import './PeoplePanel.css';

const WheelchairModeIcon: React.FC = () => (
    <svg
        className="cu-exploring-mode-icon"
        width={28}
        height={28}
        viewBox="0 0 24 24"
        fill="none"
        xmlns="http://www.w3.org/2000/svg"
        aria-hidden
    >
        <circle cx="9" cy="5.5" r="2.2" stroke="currentColor" strokeWidth="1.35" />
        <path
            d="M16 8.5h-3.2l-1.8 4.2-2.8-1.2M9 8.5v4.5l3.2 1.4"
            stroke="currentColor"
            strokeWidth="1.35"
            strokeLinecap="round"
            strokeLinejoin="round"
        />
        <circle cx="16.5" cy="17" r="3.25" stroke="currentColor" strokeWidth="1.35" />
        <path d="M6.5 17c0-2.2 1.8-4 4-4" stroke="currentColor" strokeWidth="1.35" strokeLinecap="round" />
    </svg>
);

const WalkingModeIcon: React.FC = () => (
    <svg
        className="cu-exploring-mode-icon"
        width={28}
        height={28}
        viewBox="0 0 24 24"
        fill="none"
        xmlns="http://www.w3.org/2000/svg"
        aria-hidden
    >
        <circle cx="12.5" cy="5" r="2.2" stroke="currentColor" strokeWidth="1.35" />
        <path
            d="M12.5 8v4l2.5 5M12.5 12l-2.5 4M12.5 16.5v3"
            stroke="currentColor"
            strokeWidth="1.35"
            strokeLinecap="round"
            strokeLinejoin="round"
        />
        <path d="M15 8.5h3l1.5-1.5" stroke="currentColor" strokeWidth="1.35" strokeLinecap="round" />
    </svg>
);

interface PeoplePanelProps {
    onClose: () => void;
    /** Opens full Settings panel (gear in header). */
    onOpenSettings: () => void;
    /** In bird's-eye (overview), show only time-of-day slider and close — no weather/seasons/exploring mode. */
    overviewTimeOnly?: boolean;
}

const PeoplePanel: React.FC<PeoplePanelProps> = ({ onClose, onOpenSettings, overviewTimeOnly = false }) => {
    const { timeOfDayMinutes, applyTimeOfDay } = useEnvironment();
    const { navmeshMode, navmeshBaking, handleNavmeshModeChange } = useNavigation();
    const { t } = useTranslation();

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
                            {overviewTimeOnly ? t('people.quickSettingsTitle') : t('people.worldSettingsTitle')}
                        </h2>
                        <div className="cu-world-settings-header-actions">
                            <PanelSettingsButton onClick={onOpenSettings} />
                            <PanelCloseButton onClick={onClose} />
                        </div>
                    </div>

                    {!overviewTimeOnly && <WeatherSeasonPicker />}

                    <div className="cu-weather-time-block">
                        <span className="cu-weather-sublabel" id="cu-time-of-day-label">
                            {t('people.timeOfDay')}
                        </span>
                        <div
                            className="cu-time-slider-block"
                            role="group"
                            aria-labelledby="cu-time-of-day-label"
                        >
                            <div className="cu-time-slider-row">
                                <div className="cu-time-slider-rail">
                                    <img
                                        className="cu-time-slider-end-icon"
                                        src={sunHorizonSvg}
                                        alt=""
                                        width={24}
                                        height={24}
                                        draggable={false}
                                        aria-hidden
                                    />
                                    <div className="cu-time-slider-track-wrap">
                                        <img
                                            className="cu-time-slider-track-img"
                                            src={trackSvg}
                                            alt=""
                                            width={254}
                                            height={6}
                                            draggable={false}
                                            aria-hidden
                                        />
                                        <input
                                            id="cu-time-of-day-slider"
                                            type="range"
                                            className="cu-time-slider"
                                            min={CU_SLIDER_MIN_MINUTES}
                                            max={CU_SLIDER_MAX_MINUTES}
                                            step={60}
                                            value={timeOfDayMinutes === 0 ? CU_SLIDER_MAX_MINUTES : Math.max(CU_SLIDER_MIN_MINUTES, Math.min(CU_SLIDER_MAX_MINUTES, timeOfDayMinutes))}
                                            onChange={(e) => {
                                                const raw = Number(e.target.value);
                                                applyTimeOfDay(raw >= CU_SLIDER_MAX_MINUTES ? 0 : raw);
                                            }}
                                            aria-label={t('people.timeOfDayAria')}
                                            aria-valuemin={CU_SLIDER_MIN_MINUTES}
                                            aria-valuemax={CU_SLIDER_MAX_MINUTES}
                                            aria-valuenow={timeOfDayMinutes}
                                            aria-valuetext={formatTimeOfDayLabelHh(timeOfDayMinutes)}
                                        />
                                    </div>
                                    <img
                                        className="cu-time-slider-end-icon"
                                        src={moonStarsSvg}
                                        alt=""
                                        width={24}
                                        height={24}
                                        draggable={false}
                                        aria-hidden
                                    />
                                </div>
                            </div>
                            <div className="cu-time-slider-ticks" aria-hidden>
                                <span>{t('people.timeTick08')}</span>
                                <span>{t('people.timeTick12')}</span>
                                <span>{t('people.timeTick16')}</span>
                                <span>{t('people.timeTick19')}</span>
                                <span>{t('people.timeTick00')}</span>
                            </div>
                        </div>
                    </div>

                    {!overviewTimeOnly && (
                    <div className="cu-exploring-mode-block">
                        <span className="cu-weather-sublabel" id="cu-exploring-mode-label">
                            {t('people.exploringMode')}
                        </span>
                        <div
                            className="cu-exploring-mode-segment"
                            role="group"
                            aria-labelledby="cu-exploring-mode-label"
                        >
                            <button
                                type="button"
                                className={`cu-exploring-mode-btn ${navmeshMode === 'wheelchair' ? 'cu-exploring-mode-btn--active' : ''}`}
                                aria-pressed={navmeshMode === 'wheelchair'}
                                aria-label={t('people.ariaWheelchairMode')}
                                disabled={navmeshBaking}
                                title={navmeshBaking ? t('people.navmeshRebakingHint') : undefined}
                                onClick={() => handleNavmeshModeChange('wheelchair')}
                            >
                                <WheelchairModeIcon />
                                <span className="cu-exploring-mode-btn-text">
                                    <span className="cu-exploring-mode-btn-line">{t('people.wheelchairModeLine1')}</span>
                                    <span className="cu-exploring-mode-btn-line">{t('people.wheelchairModeLine2')}</span>
                                </span>
                            </button>
                            <button
                                type="button"
                                className={`cu-exploring-mode-btn ${navmeshMode === 'walking' ? 'cu-exploring-mode-btn--active' : ''}`}
                                aria-pressed={navmeshMode === 'walking'}
                                aria-label={t('people.ariaWalkingMode')}
                                disabled={navmeshBaking}
                                title={navmeshBaking ? t('people.navmeshRebakingHint') : undefined}
                                onClick={() => handleNavmeshModeChange('walking')}
                            >
                                <WalkingModeIcon />
                                <span className="cu-exploring-mode-btn-text">
                                    <span className="cu-exploring-mode-btn-line">{t('people.walkingModeLine1')}</span>
                                    <span className="cu-exploring-mode-btn-line">{t('people.walkingModeLine2')}</span>
                                </span>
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
