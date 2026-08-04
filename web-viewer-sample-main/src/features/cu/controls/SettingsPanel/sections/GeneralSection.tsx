import React from 'react';
import { useTranslation } from 'react-i18next';
import { SettingsSectionGearIcon } from '../../settings-icons/SettingsIcons';
import type { SettingsLanguageId } from '../../../types';
import GlobalSettingsCard from './GlobalSettingsCard';
import AiChatSettingsCard from './AiChatSettingsCard';
import VisualSettingsCard from './VisualSettingsCard';
import AudioSettingsCard from './AudioSettingsCard';
import AboutSettingsCard from './AboutSettingsCard';

interface GeneralSectionProps {
    sectionRef: React.RefObject<HTMLElement>;
    settingsLightMode: boolean;
    settingsLanguageId: SettingsLanguageId;
    textSizePct: number;
    fullScreenNarration: boolean;
    narrateTextByDefault: boolean;
    environmentSoundEnabled: boolean;
    soundEffectsEnabled: boolean;
    envVolume: number;
    onThemeChange: (light: boolean) => void;
    onLanguageChange: (id: SettingsLanguageId) => void;
    onTextSizeChange: (pct: number) => void;
    onFullScreenNarrationChange: (next: boolean) => void;
    onNarrateByDefaultChange: (next: boolean) => void;
    onEnvironmentSoundChange: (next: boolean) => void;
    onSoundEffectsChange: (next: boolean) => void;
    onEnvVolumeChange: (pct: number) => void;
    onSwitchToDevMode: () => void;
}

const GeneralSection: React.FC<GeneralSectionProps> = ({
    sectionRef,
    settingsLightMode,
    settingsLanguageId,
    textSizePct,
    fullScreenNarration,
    narrateTextByDefault,
    environmentSoundEnabled,
    soundEffectsEnabled,
    envVolume,
    onThemeChange,
    onLanguageChange,
    onTextSizeChange,
    onFullScreenNarrationChange,
    onNarrateByDefaultChange,
    onEnvironmentSoundChange,
    onSoundEffectsChange,
    onEnvVolumeChange,
    onSwitchToDevMode,
}) => {
    const { t } = useTranslation();

    return (
        <section
            ref={sectionRef}
            id="cu-settings-section-general"
            className="cu-settings-anchor-section"
            aria-labelledby="cu-settings-heading-general"
        >
            <h2 className="cu-settings-anchor-section-title" id="cu-settings-heading-general">
                <SettingsSectionGearIcon className="cu-settings-anchor-section-title-icon" />
                <span>{t('settings.tabGeneral')}</span>
            </h2>
            <GlobalSettingsCard
                settingsLightMode={settingsLightMode}
                settingsLanguageId={settingsLanguageId}
                onThemeChange={onThemeChange}
                onLanguageChange={onLanguageChange}
            />
            <AiChatSettingsCard />
            <VisualSettingsCard
                textSizePct={textSizePct}
                fullScreenNarration={fullScreenNarration}
                narrateTextByDefault={narrateTextByDefault}
                onTextSizeChange={onTextSizeChange}
                onFullScreenNarrationChange={onFullScreenNarrationChange}
                onNarrateByDefaultChange={onNarrateByDefaultChange}
            />
            <AudioSettingsCard
                environmentSoundEnabled={environmentSoundEnabled}
                soundEffectsEnabled={soundEffectsEnabled}
                envVolume={envVolume}
                onEnvironmentSoundChange={onEnvironmentSoundChange}
                onSoundEffectsChange={onSoundEffectsChange}
                onEnvVolumeChange={onEnvVolumeChange}
            />
            <AboutSettingsCard onSwitchToDevMode={onSwitchToDevMode} />
        </section>
    );
};

export default GeneralSection;
