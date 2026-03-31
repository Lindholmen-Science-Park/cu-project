import React, { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { CloudSunIcon, CloudRainIcon, CloudFogIcon } from '../WeatherIcons';
import { WeatherOption } from '../types';
import { MINUTES_PER_DAY, DEFAULT_TIME_OF_DAY_MINUTES, formatClockFromMinutes } from '../constants';
import { sendMessage } from '../../streaming/streamConstants';
import trackSvg from '../figma-export-icons/Track.svg';
import sunHorizonSvg from '../figma-export-icons/SunHorizon.svg';
import moonStarsSvg from '../figma-export-icons/MoonStars.svg';
import './PeoplePanel.css';

interface PeoplePanelProps {
    onClose: () => void;
}

const PeoplePanel: React.FC<PeoplePanelProps> = ({ onClose }) => {
    const [selectedWeather, setSelectedWeather] = useState<WeatherOption>('sun');
    const [timeOfDayMinutes, setTimeOfDayMinutes] = useState(DEFAULT_TIME_OF_DAY_MINUTES);
    const { t } = useTranslation();

    return (
        <div
            className="cu-people-panel cu-people-card"
            role="dialog"
            aria-modal="true"
            aria-labelledby="cu-weather-panel-title"
        >
            <div className="cu-weather-inner">
                <div className="cu-weather-container">
                    <div className="cu-weather-header-row">
                        {/* Weather buttons hidden until connected to real functionality */}
                        <div
                            className="cu-weather-box"
                            role="group"
                            aria-labelledby="cu-weather-panel-title"
                            style={{ display: 'none' }}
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
                                onClick={() => setSelectedWeather('sun')}
                            >
                                <CloudSunIcon />
                            </button>
                            <button
                                type="button"
                                className={`cu-weather-btn ${selectedWeather === 'rain' ? 'active' : ''}`}
                                title={t('people.rain')}
                                aria-label={t('people.weatherRain')}
                                aria-pressed={selectedWeather === 'rain'}
                                onClick={() => setSelectedWeather('rain')}
                            >
                                <CloudRainIcon />
                            </button>
                            <button
                                type="button"
                                className={`cu-weather-btn ${selectedWeather === 'fog' ? 'active' : ''}`}
                                title={t('people.fog')}
                                aria-label={t('people.weatherFog')}
                                aria-pressed={selectedWeather === 'fog'}
                                onClick={() => setSelectedWeather('fog')}
                            >
                                <CloudFogIcon />
                            </button>
                        </div>
                        <button
                            type="button"
                            className="cu-people-close-btn"
                            style={{ marginLeft: 'auto' }}
                            onClick={onClose}
                            aria-label={t('people.closePanel')}
                        >
                            <span className="cu-people-close-x" aria-hidden>
                                ×
                            </span>
                        </button>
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
                                            aria-valuetext={formatClockFromMinutes(timeOfDayMinutes)}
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
                                <span>00:00</span>
                                <span>06:00</span>
                                <span>12:00</span>
                                <span>18:00</span>
                                <span>23:00</span>
                            </div>
                        </div>
                    </div>
                </div>
            </div>
        </div>
    );
};

export default PeoplePanel;
