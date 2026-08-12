import React from 'react';
import { useTranslation } from 'react-i18next';
import {
    SettingsEnvTrackDotIcon,
    SettingsFontSizeBigIcon,
    SettingsFontSizeSmallIcon,
} from '../../settings-icons/SettingsIcons';

interface SettingsTextSizeSliderProps {
    value: number;
    onChange: (value: number) => void;
}

const SettingsTextSizeSlider: React.FC<SettingsTextSizeSliderProps> = ({ value, onChange }) => {
    const { t } = useTranslation();

    const onInput = (e: React.ChangeEvent<HTMLInputElement>) => {
        const v = Number(e.target.value);
        if (Number.isFinite(v)) onChange(v);
    };

    return (
        <div className="cu-settings-slider-block">
            <div className="cu-settings-slider-label-row">
                <span className="cu-settings-slider-label">{t('settings.textSize')}</span>
            </div>
            <div className="cu-settings-slider-rail cu-settings-slider-rail--text-size">
                <SettingsFontSizeSmallIcon className="cu-settings-slider-icon-a cu-settings-slider-icon-a--track-start" />
                <input
                    type="range"
                    className="cu-settings-range cu-settings-range--text-size"
                    min={85}
                    max={115}
                    step={1}
                    value={value}
                    onChange={onInput}
                    aria-valuemin={85}
                    aria-valuemax={115}
                    aria-valuenow={value}
                    aria-valuetext={t('settings.textSizeAria', { pct: value })}
                    aria-label={t('settings.textSize')}
                />
                <SettingsFontSizeBigIcon className="cu-settings-slider-icon-a cu-settings-slider-icon-a--track-end" />
                <div className="cu-settings-env-track-dots" aria-hidden="true">
                    <span className="cu-settings-env-track-dot-wrap">
                        <SettingsEnvTrackDotIcon />
                    </span>
                    <span className="cu-settings-env-track-dot-wrap">
                        <SettingsEnvTrackDotIcon />
                    </span>
                </div>
            </div>
        </div>
    );
};

export default SettingsTextSizeSlider;
