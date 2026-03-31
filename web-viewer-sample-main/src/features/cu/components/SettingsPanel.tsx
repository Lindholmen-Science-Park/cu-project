import React, { useState, useCallback, useEffect } from 'react';
import { SettingsLanguageId } from '../types';
import { THEME_STORAGE_KEY, SETTINGS_LANGUAGES, getInitialLightMode } from '../constants';
import SettingsSwitch from './SettingsSwitch';
import LanguageDropdown from './LanguageDropdown';
import { ThemeCloudSunIcon, ThemeMoonIcon } from '../ThemeAppearanceIcons';
import listSvg from '../List.svg';
import './SettingsPanel.css';

interface SettingsPanelProps {
    onClose: () => void;
    onBackToMenu: () => void;
}

const SettingsPanel: React.FC<SettingsPanelProps> = ({ onClose, onBackToMenu }) => {
    const [settingsLightMode, setSettingsLightMode] = useState(getInitialLightMode);
    const isSettingsLightMode = settingsLightMode;
    const [settingsLanguage, setSettingsLanguage] = useState<SettingsLanguageId>('english');
    const [isAboutExpanded, setIsAboutExpanded] = useState(false);

    const handleLanguageChange = useCallback((id: SettingsLanguageId) => {
        setSettingsLanguage(id);
        const apiCode = SETTINGS_LANGUAGES.find((o) => o.id === id)?.code?.toLowerCase();
        if (apiCode) {
            const fn = (window as any).sendCustomMessage;
            if (fn) fn('ai.agent.setLanguage', { language: apiCode });
        }
    }, []);

    // Apply theme to document
    useEffect(() => {
        if (typeof document === 'undefined') return;
        const mode = settingsLightMode ? 'light' : 'dark';
        document.documentElement.setAttribute('data-theme', mode);
        try {
            window.localStorage.setItem(THEME_STORAGE_KEY, mode);
        } catch {
            // ignore storage write failures
        }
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
            aria-label="Settings"
            onClick={onClose}
        >
            <header
                className="cu-settings-header-bar"
                onClick={(e) => e.stopPropagation()}
            >
                <div className="cu-settings-header-inner">
                    <h1 className="cu-settings-page-title" id="cu-settings-panel-title">
                        Settings
                    </h1>
                    <button
                        type="button"
                        className="cu-hamburger cu-settings-header-hamburger"
                        title="Back to quick actions"
                        aria-label="Back to controls menu. Explore, Settings, and Dev Mode."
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
                                Global
                            </h2>
                            <SettingsSwitch
                                id="cu-settings-theme"
                                label="Theme appearance"
                                checked={settingsLightMode}
                                onChange={setSettingsLightMode}
                                leftContent={
                                    <>
                                        <ThemeMoonIcon className="cu-settings-switch-seg-icon" />
                                        <span className="cu-settings-switch-seg-text">Dark</span>
                                    </>
                                }
                                rightContent={
                                    <>
                                        <ThemeCloudSunIcon className="cu-settings-switch-seg-icon" />
                                        <span className="cu-settings-switch-seg-text">Light</span>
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
                                <span className="cu-settings-about-trigger-label">About</span>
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
                                            <dt className="cu-settings-about-dt">Version</dt>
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
