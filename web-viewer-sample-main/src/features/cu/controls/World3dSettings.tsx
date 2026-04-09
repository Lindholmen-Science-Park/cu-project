import React, { useCallback, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { WeatherOption, SeasonOption } from '../types';
import { sendMessage } from '../../streaming/messaging';
import SettingsTrackSwitch from './SettingsTrackSwitch';
import eyeLeft from '../world3d-settings/eye-left.svg';
import eyeRight from '../world3d-settings/eye-right.svg';
import cameraTrack from '../world3d-settings/camera-track.svg';
import weatherSun from '../world3d-settings/weather-sun.svg';
import weatherRain from '../world3d-settings/weather-rain.svg';
import weatherFog from '../world3d-settings/weather-fog.svg';
import seasonSun from '../world3d-settings/season-sun.svg';
import seasonTulip from '../world3d-settings/season-tulip.svg';
import seasonLeaf from '../world3d-settings/season-leaf.svg';
import seasonSnowflake from '../world3d-settings/season-snowflake.svg';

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

const WEATHER_ORDER: WeatherOption[] = ['sun', 'rain', 'fog'];
const SEASON_ORDER: SeasonOption[] = ['summer', 'spring', 'autumn', 'winter'];

const WEATHER_IMG: Record<WeatherOption, string> = {
    sun: weatherSun,
    rain: weatherRain,
    fog: weatherFog,
};

const SEASON_IMG: Record<SeasonOption, string> = {
    summer: seasonSun,
    spring: seasonTulip,
    autumn: seasonLeaf,
    winter: seasonSnowflake,
};

/** Figma: ~80–200 cm; default matches env hook */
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
    const [weather, setWeather] = useState<WeatherOption>('sun');
    const [season, setSeason] = useState<SeasonOption>('summer');

    const applyWeather = useCallback((w: WeatherOption) => {
        setWeather(w);
        sendMessage('skyControlRequest', { weatherPreset: WEATHER_PRESET[w] });
    }, []);

    const applySeason = useCallback((s: SeasonOption) => {
        setSeason(s);
        sendMessage('skyControlRequest', { dayOfYear: SEASON_DAY_OF_YEAR[s] });
    }, []);

    const onHeightInput = (e: React.ChangeEvent<HTMLInputElement>) => {
        const v = Number(e.target.value);
        if (Number.isFinite(v)) onCameraHeightChange(Math.min(CAMERA_HEIGHT_MAX, Math.max(CAMERA_HEIGHT_MIN, v)));
    };

    return (
        <div className="cu-settings-world3d">
            <section className="cu-settings-world3d-card" aria-labelledby="cu-w3d-look-title">
                <h3 className="cu-settings-world3d-card-title" id="cu-w3d-look-title">
                    {t('settings.world3dLook')}
                </h3>

                <div className="cu-settings-world3d-row" role="group" aria-labelledby="cu-w3d-weather-lbl">
                    <span className="cu-settings-world3d-row-label" id="cu-w3d-weather-lbl">
                        {t('people.weather')}
                    </span>
                    <div className="cu-settings-world3d-icon-group">
                        {WEATHER_ORDER.map((w) => (
                            <button
                                key={w}
                                type="button"
                                className={`cu-settings-world3d-icon-btn${weather === w ? ' cu-settings-world3d-icon-btn--active' : ''}`}
                                aria-pressed={weather === w}
                                aria-label={t(w === 'sun' ? 'people.weatherSun' : w === 'rain' ? 'people.weatherRain' : 'people.weatherFog')}
                                onClick={() => applyWeather(w)}
                            >
                                <img src={WEATHER_IMG[w]} alt="" width={22} height={22} draggable={false} className="cu-settings-world3d-icon-btn-img" />
                            </button>
                        ))}
                    </div>
                </div>

                <div className="cu-settings-world3d-row" role="group" aria-labelledby="cu-w3d-seasons-lbl">
                    <span className="cu-settings-world3d-row-label" id="cu-w3d-seasons-lbl">
                        {t('people.seasons')}
                    </span>
                    <div className="cu-settings-world3d-icon-group cu-settings-world3d-icon-group--seasons">
                        {SEASON_ORDER.map((s) => (
                            <button
                                key={s}
                                type="button"
                                className={`cu-settings-world3d-icon-btn${season === s ? ' cu-settings-world3d-icon-btn--active' : ''}`}
                                aria-pressed={season === s}
                                aria-label={t(
                                    s === 'summer'
                                        ? 'people.seasonAriaSummer'
                                        : s === 'spring'
                                          ? 'people.seasonAriaSpring'
                                          : s === 'autumn'
                                            ? 'people.seasonAriaAutumn'
                                            : 'people.seasonAriaWinter',
                                )}
                                onClick={() => applySeason(s)}
                            >
                                <img src={SEASON_IMG[s]} alt="" width={22} height={22} draggable={false} className="cu-settings-world3d-icon-btn-img" />
                            </button>
                        ))}
                    </div>
                </div>
            </section>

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
