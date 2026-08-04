import React from 'react';
import { useTranslation } from 'react-i18next';
import { SettingsSpeakerHighIcon, SettingsSpeakerLowIcon } from '../../settings-icons/SettingsIcons';

interface SettingsVolumeSliderProps {
    value: number;
    disabled: boolean;
    onChange: (value: number) => void;
}

const SettingsVolumeSlider: React.FC<SettingsVolumeSliderProps> = ({ value, disabled, onChange }) => {
    const { t } = useTranslation();

    const onInput = (e: React.ChangeEvent<HTMLInputElement>) => {
        const v = Number(e.target.value);
        if (Number.isFinite(v)) onChange(v);
    };

    return (
        <div className={`cu-settings-slider-block${disabled ? ' cu-settings-slider-block--disabled' : ''}`}>
            <div className="cu-settings-slider-label-row">
                <span className="cu-settings-slider-label">{t('settings.volume')}</span>
            </div>
            <div className="cu-settings-slider-rail cu-settings-slider-rail--volume">
                <span className="cu-settings-volume-icon cu-settings-volume-icon--env-start" aria-hidden>
                    <SettingsSpeakerLowIcon />
                </span>
                <input
                    type="range"
                    className="cu-settings-range cu-settings-range--volume"
                    min={0}
                    max={100}
                    step={1}
                    value={value}
                    onChange={onInput}
                    disabled={disabled}
                    aria-valuemin={0}
                    aria-valuemax={100}
                    aria-valuenow={value}
                    aria-valuetext={t('settings.environmentSoundsAria', { pct: value })}
                    aria-label={t('settings.environmentSounds')}
                />
                <span className="cu-settings-volume-icon cu-settings-volume-icon--env-end" aria-hidden>
                    <SettingsSpeakerHighIcon />
                </span>
            </div>
        </div>
    );
};

export default SettingsVolumeSlider;
