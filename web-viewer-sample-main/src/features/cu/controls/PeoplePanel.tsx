import React, { useState, useCallback } from 'react';
import { useTranslation } from 'react-i18next';
import {
    CloudSunIcon,
    CloudRainIcon,
    CloudFogIcon,
    SeasonSummerIcon,
    SeasonSpringIcon,
    SeasonAutumnIcon,
    SeasonWinterIcon,
} from '../WeatherIcons';
import { WeatherOption, SeasonOption } from '../types';
import {
    MINUTES_PER_DAY,
    DEFAULT_TIME_OF_DAY_MINUTES,
    formatTimeOfDayLabelHh,
} from '../constants';
import { sendMessage } from '../../streaming/messaging';
import trackSvg from '../figma-export-icons/Track.svg';
import sunHorizonSvg from '../figma-export-icons/SunHorizon.svg';
import moonStarsSvg from '../figma-export-icons/MoonStars.svg';
import './PeoplePanel.css';

interface PeoplePanelProps {
    onClose: () => void;
}

const WEATHER_PRESET: Record<WeatherOption, string> = {
    sun: 'partlyCloudy',
    rain: 'rainy',
    fog: 'foggy',
};

const SEASON_DAY_OF_YEAR: Record<SeasonOption, number> = {
    summer: 172,
    spring: 80,
    autumn: 266,
    winter: 355,
};

const SEASON_ORDER: SeasonOption[] = ['summer', 'spring', 'autumn', 'winter'];

const SeasonIcon: Record<SeasonOption, React.FC> = {
    summer: SeasonSummerIcon,
    spring: SeasonSpringIcon,
    autumn: SeasonAutumnIcon,
    winter: SeasonWinterIcon,
};

const SEASON_I18N: Record<SeasonOption, { title: string; aria: string }> = {
    summer: { title: 'people.seasonSummer', aria: 'people.seasonAriaSummer' },
    spring: { title: 'people.seasonSpring', aria: 'people.seasonAriaSpring' },
    autumn: { title: 'people.seasonAutumn', aria: 'people.seasonAriaAutumn' },
    winter: { title: 'people.seasonWinter', aria: 'people.seasonAriaWinter' },
};

const PeoplePanel: React.FC<PeoplePanelProps> = ({ onClose }) => {
    const [selectedWeather, setSelectedWeather] = useState<WeatherOption>('sun');
    const [selectedSeason, setSelectedSeason] = useState<SeasonOption>('summer');
    const [timeOfDayMinutes, setTimeOfDayMinutes] = useState(DEFAULT_TIME_OF_DAY_MINUTES);
    const { t } = useTranslation();

    const applyWeather = useCallback((w: WeatherOption) => {
        setSelectedWeather(w);
        sendMessage('skyControlRequest', { weatherPreset: WEATHER_PRESET[w] });
    }, []);

    const applySeason = useCallback((s: SeasonOption) => {
        setSelectedSeason(s);
        sendMessage('skyControlRequest', { dayOfYear: SEASON_DAY_OF_YEAR[s] });
    }, []);

    return (
        <div
            className="cu-people-panel cu-people-card cu-world-settings-panel"
            role="dialog"
            aria-modal="true"
            aria-labelledby="cu-world-settings-title"
        >
            <div className="cu-weather-inner">
                <div className="cu-weather-container">
                    <div className="cu-world-settings-header">
                        <h2 className="cu-world-settings-title" id="cu-world-settings-title">
                            {t('people.worldSettingsTitle')}
                        </h2>
                        <button
                            type="button"
                            className="cu-people-close-btn cu-people-close-btn--round"
                            onClick={onClose}
                            aria-label={t('people.closePanel')}
                        >
                            <span className="cu-people-close-x" aria-hidden>
                                ×
                            </span>
                        </button>
                    </div>

                    <div
                        className="cu-weather-box cu-env-toggle-row"
                        role="group"
                        aria-labelledby="cu-weather-panel-title"
                    >
                        <span className="cu-weather-label" id="cu-weather-panel-title">
                            {t('people.weather')}
                        </span>
                        <button
                            type="button"
                            className={`cu-weather-btn ${selectedWeather === 'sun' ? 'active' : ''}`}
                            title={t('people.sun')}
                            aria-label={t('people.weatherSun')}
                            aria-pressed={selectedWeather === 'sun'}
                            onClick={() => applyWeather('sun')}
                        >
                            <CloudSunIcon />
                        </button>
                        <button
                            type="button"
                            className={`cu-weather-btn ${selectedWeather === 'rain' ? 'active' : ''}`}
                            title={t('people.rain')}
                            aria-label={t('people.weatherRain')}
                            aria-pressed={selectedWeather === 'rain'}
                            onClick={() => applyWeather('rain')}
                        >
                            <CloudRainIcon />
                        </button>
                        <button
                            type="button"
                            className={`cu-weather-btn ${selectedWeather === 'fog' ? 'active' : ''}`}
                            title={t('people.fog')}
                            aria-label={t('people.weatherFog')}
                            aria-pressed={selectedWeather === 'fog'}
                            onClick={() => applyWeather('fog')}
                        >
                            <CloudFogIcon />
                        </button>
                    </div>

                    <div
                        className="cu-seasons-box cu-env-toggle-row"
                        role="group"
                        aria-labelledby="cu-seasons-panel-title"
                    >
                        <span className="cu-weather-label" id="cu-seasons-panel-title">
                            {t('people.seasons')}
                        </span>
                        <div className="cu-seasons-icons">
                            {SEASON_ORDER.map((season) => {
                                const Icon = SeasonIcon[season];
                                const keys = SEASON_I18N[season];
                                return (
                                    <button
                                        key={season}
                                        type="button"
                                        className={`cu-weather-btn ${selectedSeason === season ? 'active' : ''}`}
                                        title={t(keys.title)}
                                        aria-label={t(keys.aria)}
                                        aria-pressed={selectedSeason === season}
                                        onClick={() => applySeason(season)}
                                    >
                                        <Icon />
                                    </button>
                                );
                            })}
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
                            <div className="cu-time-slider-row">
                                <div className="cu-time-slider-rail">
                                    <img
                                        className="cu-time-slider-end-icon"
                                        src={sunHorizonSvg}
                                        alt=""
                                        width={28}
                                        height={28}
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
                                            min={0}
                                            max={MINUTES_PER_DAY - 1}
                                            step={60}
                                            value={timeOfDayMinutes}
                                            onChange={(e) => {
                                                const mins = Number(e.target.value);
                                                setTimeOfDayMinutes(mins);
                                                sendMessage('skyControlRequest', { timeOfDay: mins / 60 });
                                            }}
                                            aria-label={t('people.timeOfDayAria')}
                                            aria-valuemin={0}
                                            aria-valuemax={MINUTES_PER_DAY - 1}
                                            aria-valuenow={timeOfDayMinutes}
                                            aria-valuetext={formatTimeOfDayLabelHh(timeOfDayMinutes)}
                                        />
                                    </div>
                                    <img
                                        className="cu-time-slider-end-icon"
                                        src={moonStarsSvg}
                                        alt=""
                                        width={28}
                                        height={28}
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
                </div>
            </div>
        </div>
    );
};

export default PeoplePanel;
