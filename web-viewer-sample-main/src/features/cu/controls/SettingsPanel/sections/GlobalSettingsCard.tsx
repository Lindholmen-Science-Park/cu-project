import React from 'react';
import { useTranslation } from 'react-i18next';
import { ThemeCloudSunIcon, ThemeMoonIcon } from '../../../ThemeAppearanceIcons';
import LanguageDropdown from '../../LanguageDropdown';
import SettingsSwitch from '../components/SettingsSwitch';
import { SHOW_SETTINGS_THEME_SWITCH } from '../constants';
import type { SettingsLanguageId } from '../../../types';

interface GlobalSettingsCardProps {
    settingsLightMode: boolean;
    settingsLanguageId: SettingsLanguageId;
    onThemeChange: (light: boolean) => void;
    onLanguageChange: (id: SettingsLanguageId) => void;
}

const GlobalSettingsCard: React.FC<GlobalSettingsCardProps> = ({
    settingsLightMode,
    settingsLanguageId,
    onThemeChange,
    onLanguageChange,
}) => {
    const { t } = useTranslation();

    return (
        <div className="cu-settings-section" aria-labelledby="cu-settings-grp-global">
            <div className="cu-settings-switch-host cu-settings-switch-host--global">
                <h3 className="cu-settings-card-title cu-settings-switch-host-title" id="cu-settings-grp-global">
                    {t('settings.global')}
                </h3>
                <div className="cu-settings-global-theme-lang">
                    {SHOW_SETTINGS_THEME_SWITCH ? (
                        <SettingsSwitch
                            id="cu-settings-theme"
                            label={t('settings.themeAppearance')}
                            checked={settingsLightMode}
                            onChange={onThemeChange}
                            variant="theme"
                            leftContent={
                                <>
                                    <ThemeMoonIcon className="cu-settings-switch-seg-icon" />
                                    <span className="cu-settings-switch-seg-text">{t('settings.dark')}</span>
                                </>
                            }
                            rightContent={
                                <>
                                    <ThemeCloudSunIcon className="cu-settings-switch-seg-icon" />
                                    <span className="cu-settings-switch-seg-text">{t('settings.light')}</span>
                                </>
                            }
                        />
                    ) : null}
                    <LanguageDropdown value={settingsLanguageId} onChange={onLanguageChange} />
                </div>
            </div>
        </div>
    );
};

export default GlobalSettingsCard;
