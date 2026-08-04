import React from 'react';
import { useTranslation } from 'react-i18next';
import SettingsVolumeSlider from '../components/SettingsVolumeSlider';
import SettingsToggleRow from '../components/SettingsToggleRow';

interface AudioSettingsCardProps {
    environmentSoundEnabled: boolean;
    soundEffectsEnabled: boolean;
    envVolume: number;
    onEnvironmentSoundChange: (next: boolean) => void;
    onSoundEffectsChange: (next: boolean) => void;
    onEnvVolumeChange: (pct: number) => void;
}

const AudioSettingsCard: React.FC<AudioSettingsCardProps> = ({
    environmentSoundEnabled,
    soundEffectsEnabled,
    envVolume,
    onEnvironmentSoundChange,
    onSoundEffectsChange,
    onEnvVolumeChange,
}) => {
    const { t } = useTranslation();

    return (
        <div className="cu-settings-section cu-settings-section--audio" aria-labelledby="cu-settings-grp-audio">
            <div className="cu-settings-switch-host cu-settings-switch-host--audio">
                <h3 className="cu-settings-card-title cu-settings-switch-host-title" id="cu-settings-grp-audio">
                    {t('settings.audioSettings')}
                </h3>
                <SettingsVolumeSlider
                    value={envVolume}
                    disabled={!environmentSoundEnabled}
                    onChange={onEnvVolumeChange}
                />
                <SettingsToggleRow
                    id="cu-settings-environment-sound"
                    label={t('settings.environmentSound')}
                    checked={environmentSoundEnabled}
                    onChange={onEnvironmentSoundChange}
                />
                <SettingsToggleRow
                    id="cu-settings-sound-effects"
                    label={t('settings.soundEffects')}
                    checked={soundEffectsEnabled}
                    onChange={onSoundEffectsChange}
                />
            </div>
        </div>
    );
};

export default AudioSettingsCard;
