import React, { useState, useCallback, useEffect } from 'react';
import { SettingsLanguageId } from '../types';
import { THEME_STORAGE_KEY, SETTINGS_LANGUAGES, getInitialLightMode } from '../constants';
import SettingsSwitch from './SettingsSwitch';
import LanguageDropdown from './LanguageDropdown';
import { ThemeCloudSunIcon, ThemeMoonIcon } from '../ThemeAppearanceIcons';
import listSvg from '../List.svg';
import { useTranslation } from 'react-i18next';
import './SettingsPanel.css';

interface SettingsPanelProps {
    onClose: () => void;
    onBackToMenu: () => void;
}

const SettingsPanel: React.FC<SettingsPanelProps> = ({ onClose, onBackToMenu }) => {
    const { t, i18n } = useTranslation();
    const [settingsLightMode, setSettingsLightMode] = useState(getInitialLightMode);
    const isSettingsLightMode = settingsLightMode;
    const [settingsLanguage, setSettingsLanguage] = useState<SettingsLanguageId>(
        () => SETTINGS_LANGUAGES.find((o) => o.i18nCode === i18n.language)?.id ?? 'english',
    );
    const [isAboutExpanded, setIsAboutExpanded] = useState(false);

    const handleLanguageChange = useCallback((id: SettingsLanguageId) => {
        setSettingsLanguage(id);
        const lang = SETTINGS_LANGUAGES.find((o) => o.id === id);
        const AI_SUPPORTED_LANGS = ['en', 'sv'];
        const aiLang = lang?.i18nCode && AI_SUPPORTED_LANGS.includes(lang.i18nCode) ? lang.code.toLowerCase() : 'en';
        const fn = (window as any).sendCustomMessage;
        if (fn) fn('ai.agent.setLanguage', { language: aiLang });
        if (lang?.i18nCode) i18n.changeLanguage(lang.i18nCode);
    }, [i18n]);

    // Apply theme to document
    useEffect(() => {
        if (typeof document === 'undefined') return;
        const mode = settingsLightMode ? 'light' : 'dark';
        document.documentElement.setAttribute('data-theme', mode);
        // To persist theme choice across sessions, uncomment:
        // try {
        //     window.localStorage.setItem(THEME_STORAGE_KEY, mode);
        // } catch {}

    }, [settingsLightMode]);

    // Escape to close
    useEffect(() => {
        const onKeyDown = (e: KeyboardEvent) => {
            if (e.key === 'Escape') onClose();
        };
        window.addEventListener('keydown', onKeyDown);
        return () => window.removeEventListener('keydown', onKeyDown);
    }, [onClose]);

    return (
        <div
            id="cu-settings-dialog"
            className={`cu-settings-frost${isSettingsLightMode ? '' : ' cu-settings-frost--dark'}`}
            role="dialog"
            aria-modal="true"
            aria-labelledby="cu-settings-panel-title"
            aria-label={t('settings.title')}
            onClick={onClose}
        >
            <header
                className="cu-settings-header-bar"
                onClick={(e) => e.stopPropagation()}
            >
                <div className="cu-settings-header-inner">
                    <h1 className="cu-settings-page-title" id="cu-settings-panel-title">
                        {t('settings.title')}
                    </h1>
                    <button
                        type="button"
                        className="cu-hamburger cu-settings-header-hamburger"
                        title={t('settings.backToQuickActions')}
                        aria-label={t('settings.backToControlsMenu')}
                        onClick={(e) => {
                            e.stopPropagation();
                            onBackToMenu();
                        }}
                    >
                        <img src={listSvg} alt="" className="cu-hamburger-icon" />
                    </button>
                </div>
            </header>

            <div
                className="cu-settings-frost-body"
                onClick={(e) => e.stopPropagation()}
            >
                <div className="cu-settings-stack">
                    <section
                        className="cu-settings-section"
                        aria-labelledby="cu-settings-grp-global"
                    >
                        <div className="cu-settings-switch-host">
                            <h2
                                className="cu-settings-card-title cu-settings-switch-host-title"
                                id="cu-settings-grp-global"
                            >
                                {t('settings.global')}
                            </h2>
                            <SettingsSwitch
                                id="cu-settings-theme"
                                label={t('settings.themeAppearance')}
                                checked={settingsLightMode}
                                onChange={setSettingsLightMode}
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
                            <LanguageDropdown
                                value={settingsLanguage}
                                onChange={handleLanguageChange}
                            />
                        </div>
                    </section>

                    <section
                        className="cu-settings-section"
                        aria-labelledby="cu-settings-grp-about"
                    >
                        <div className="cu-settings-switch-host cu-settings-about-host">
                            <button
                                type="button"
                                className={`cu-settings-about-trigger${isAboutExpanded ? ' cu-settings-about-trigger--open' : ''}`}
                                aria-expanded={isAboutExpanded}
                                aria-controls="cu-settings-about-content"
                                onClick={() => setIsAboutExpanded((v) => !v)}
                            >
                                <span className="cu-settings-about-trigger-label">{t('settings.about')}</span>
                                <svg
                                    className={`cu-settings-about-caret${isAboutExpanded ? ' cu-settings-about-caret--open' : ''}`}
                                    width={20}
                                    height={20}
                                    viewBox="0 0 20 20"
                                    fill="none"
                                    xmlns="http://www.w3.org/2000/svg"
                                    aria-hidden
                                >
                                    <path
                                        d="M5 7.5L10 12.5L15 7.5"
                                        stroke="currentColor"
                                        strokeWidth="1.8"
                                        strokeLinecap="round"
                                        strokeLinejoin="round"
                                    />
                                </svg>
                            </button>
                            {isAboutExpanded && (
                                <div
                                    id="cu-settings-about-content"
                                    className="cu-settings-about-body"
                                    role="region"
                                    aria-labelledby="cu-settings-grp-about"
                                >
                                    <dl className="cu-settings-about-list">
                                        <div className="cu-settings-about-row">
                                            <dt className="cu-settings-about-dt">{t('settings.version')}</dt>
                                            <dd className="cu-settings-about-dd">0.1</dd>
                                        </div>
                                    </dl>
                                </div>
                            )}
                        </div>
                    </section>
                </div>
            </div>
        </div>
    );
};

export default SettingsPanel;
