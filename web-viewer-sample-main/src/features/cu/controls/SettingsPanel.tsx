import React, { useState, useCallback, useEffect, useLayoutEffect, useRef } from 'react';
import { SettingsLanguageId } from '../types';
import {
    THEME_STORAGE_KEY,
    SETTINGS_LANGUAGES,
    getInitialLightMode,
    CU_SETTINGS_TEXT_SIZE_KEY,
    CU_SETTINGS_FULLSCREEN_NARRATION_KEY,
    CU_SETTINGS_NARRATE_DEFAULT_KEY,
    CU_SETTINGS_ENV_VOLUME_KEY,
    CU_SETTINGS_ENVIRONMENT_SOUND_ENABLED_KEY,
    CU_SETTINGS_SOUND_EFFECTS_ENABLED_KEY,
    CU_SETTINGS_LANGUAGE_KEY,
} from '../constants';
import SettingsSwitch from './SettingsSwitch';
import SettingsTrackSwitch from './SettingsTrackSwitch';
import LanguageDropdown from './LanguageDropdown';
import ExportSettingsModal from './ExportSettingsModal';
import { ThemeCloudSunIcon, ThemeMoonIcon } from '../ThemeAppearanceIcons';
import { useTranslation } from 'react-i18next';
import { sendMessage } from '../../streaming/messaging';
import { aiLanguageFor } from '../../../services/aiLanguage';
import {
    SettingsAboutChevronIcon,
    SettingsEnvTrackDotIcon,
    SettingsMenuListIcon,
    SettingsSectionCubeIcon,
    SettingsSectionGearIcon,
    SettingsSpeakerHighIcon,
    SettingsSpeakerLowIcon,
} from './settings-icons/SettingsIcons';
import World3dSettings from './World3dSettings';
import { useModalAccessibility } from '../../streaming/hooks/useModalAccessibility';
import { useSeatSheetForeground } from '../../streaming/hooks/useSeatSheetForeground';
import { useChat } from '../../streaming/contexts';
import { readStorageString } from '../../../services/settingsBundle/storage';
import exportSettingsIcon from '@icons/settings/export_icon.svg';
import trashCanIcon from '@icons/settings/icon_trashcan.svg';
import './SettingsPanel.css';

interface SettingsPanelProps {
    onClose: () => void;
    onBackToMenu: () => void;
}

type SettingsAnchor = 'general' | 'world3d';

function readNum(key: string, fallback: number): number {
    if (typeof window === 'undefined') return fallback;
    try {
        const s = window.localStorage.getItem(key);
        if (s == null) return fallback;
        const n = Number(s);
        return Number.isFinite(n) ? n : fallback;
    } catch {
        return fallback;
    }
}

function readBool(key: string, fallback: boolean): boolean {
    if (typeof window === 'undefined') return fallback;
    try {
        const s = window.localStorage.getItem(key);
        if (s === 'true') return true;
        if (s === 'false') return false;
        return fallback;
    } catch {
        return fallback;
    }
}

function persist(key: string, value: string) {
    try {
        window.localStorage.setItem(key, value);
    } catch {
        /* ignore */
    }
}

function initialLanguageId(i18nCode: string): SettingsLanguageId {
    const saved = readStorageString(CU_SETTINGS_LANGUAGE_KEY);
    const code = saved ?? i18nCode;
    return SETTINGS_LANGUAGES.find((o) => o.i18nCode === code)?.id ?? 'english';
}

const SettingsPanel: React.FC<SettingsPanelProps> = ({
    onClose,
    onBackToMenu,
}) => {
    const { t, i18n } = useTranslation();
    const chat = useChat();
    const [activeAnchor, setActiveAnchor] = useState<SettingsAnchor>('general');
    const [exportOpen, setExportOpen] = useState(false);
    const [settingsLightMode, setSettingsLightMode] = useState(getInitialLightMode);
    const isSettingsLightMode = settingsLightMode;
    const [settingsLanguage, setSettingsLanguage] = useState<SettingsLanguageId>(() =>
        initialLanguageId(i18n.language),
    );
    const [isAboutExpanded, setIsAboutExpanded] = useState(false);

    const [textSizePct, setTextSizePct] = useState(() =>
        Math.min(115, Math.max(85, readNum(CU_SETTINGS_TEXT_SIZE_KEY, 100))),
    );
    const [fullScreenNarration, setFullScreenNarration] = useState(() =>
        readBool(CU_SETTINGS_FULLSCREEN_NARRATION_KEY, false),
    );
    const [narrateByDefault, setNarrateByDefault] = useState(() =>
        readBool(CU_SETTINGS_NARRATE_DEFAULT_KEY, true),
    );
    const [environmentSoundEnabled, setEnvironmentSoundEnabled] = useState(() =>
        readBool(CU_SETTINGS_ENVIRONMENT_SOUND_ENABLED_KEY, true),
    );
    const [soundEffectsEnabled, setSoundEffectsEnabled] = useState(() =>
        readBool(CU_SETTINGS_SOUND_EFFECTS_ENABLED_KEY, true),
    );
    const [envVolume, setEnvVolume] = useState(() =>
        Math.min(100, Math.max(0, readNum(CU_SETTINGS_ENV_VOLUME_KEY, 70))),
    );

    const dialogRef = useRef<HTMLDivElement>(null);
    const scrollRef = useRef<HTMLDivElement>(null);
    const generalSectionRef = useRef<HTMLElement>(null);
    const world3dSectionRef = useRef<HTMLElement>(null);
    const generalPillRef = useRef<HTMLButtonElement>(null);
    const world3dPillRef = useRef<HTMLButtonElement>(null);
    const scrollLockRef = useRef(false);
    const seatSheetForeground = useSeatSheetForeground();
    const settingsBackgroundInert = seatSheetForeground || exportOpen;
    useModalAccessibility(dialogRef, { enabled: !settingsBackgroundInert });

    useEffect(() => {
        const onKeyDown = (e: KeyboardEvent) => {
            if (e.key === 'Escape') {
                if (exportOpen) setExportOpen(false);
                else onClose();
            }
        };
        window.addEventListener('keydown', onKeyDown);
        return () => window.removeEventListener('keydown', onKeyDown);
    }, [onClose, exportOpen]);

    const handleLanguageChange = useCallback(
        (id: SettingsLanguageId) => {
            setSettingsLanguage(id);
            const lang = SETTINGS_LANGUAGES.find((o) => o.id === id);
            sendMessage('ai.agent.setLanguage', { language: aiLanguageFor(lang?.i18nCode) });
            if (lang?.i18nCode) {
                i18n.changeLanguage(lang.i18nCode);
                persist(CU_SETTINGS_LANGUAGE_KEY, lang.i18nCode);
            }
        },
        [i18n],
    );

    useLayoutEffect(() => {
        if (typeof document === 'undefined') return;
        document.documentElement.setAttribute('data-theme', settingsLightMode ? 'light' : 'dark');
        document.documentElement.style.setProperty('--cu-app-font-scale', String(textSizePct / 100));
    }, [settingsLightMode, textSizePct]);

    useEffect(() => {
        try {
            window.localStorage.setItem(THEME_STORAGE_KEY, settingsLightMode ? 'light' : 'dark');
        } catch {
            /* ignore */
        }
    }, [settingsLightMode]);

    useEffect(() => {
        persist(CU_SETTINGS_TEXT_SIZE_KEY, String(textSizePct));
    }, [textSizePct]);

    useEffect(() => {
        persist(CU_SETTINGS_FULLSCREEN_NARRATION_KEY, String(fullScreenNarration));
    }, [fullScreenNarration]);

    useEffect(() => {
        persist(CU_SETTINGS_NARRATE_DEFAULT_KEY, String(narrateByDefault));
    }, [narrateByDefault]);

    useEffect(() => {
        persist(CU_SETTINGS_ENV_VOLUME_KEY, String(envVolume));
    }, [envVolume]);

    useEffect(() => {
        persist(CU_SETTINGS_ENVIRONMENT_SOUND_ENABLED_KEY, String(environmentSoundEnabled));
    }, [environmentSoundEnabled]);

    useEffect(() => {
        persist(CU_SETTINGS_SOUND_EFFECTS_ENABLED_KEY, String(soundEffectsEnabled));
    }, [soundEffectsEnabled]);

    const scrollToAnchor = useCallback((anchor: SettingsAnchor) => {
        const target = anchor === 'general' ? generalSectionRef.current : world3dSectionRef.current;
        if (!target) return;
        scrollLockRef.current = true;
        setActiveAnchor(anchor);
        target.scrollIntoView({ behavior: 'smooth', block: 'start' });
        window.setTimeout(() => {
            scrollLockRef.current = false;
        }, 500);
    }, []);

    useEffect(() => {
        const scroller = scrollRef.current;
        const world3d = world3dSectionRef.current;
        if (!scroller || !world3d) return;

        const syncActiveFromScroll = () => {
            if (scrollLockRef.current) return;
            const rootRect = scroller.getBoundingClientRect();
            const mid = rootRect.top + rootRect.height * 0.35;
            const worldTop = world3d.getBoundingClientRect().top;
            setActiveAnchor(worldTop <= mid ? 'world3d' : 'general');
        };

        scroller.addEventListener('scroll', syncActiveFromScroll, { passive: true });
        syncActiveFromScroll();
        return () => scroller.removeEventListener('scroll', syncActiveFromScroll);
    }, []);

    const onSettingsAnchorNavKeyDown = useCallback(
        (e: React.KeyboardEvent<HTMLElement>) => {
            const order: SettingsAnchor[] = ['general', 'world3d'];
            const idx = order.indexOf(activeAnchor);
            if (idx < 0) return;

            let next: SettingsAnchor | null = null;
            if (e.key === 'ArrowRight') next = order[(idx + 1) % order.length];
            else if (e.key === 'ArrowLeft') next = order[(idx - 1 + order.length) % order.length];
            else if (e.key === 'Home') next = order[0];
            else if (e.key === 'End') next = order[order.length - 1];
            else return;

            e.preventDefault();
            scrollToAnchor(next);
            (next === 'general' ? generalPillRef : world3dPillRef).current?.focus({ preventScroll: true });
        },
        [activeAnchor, scrollToAnchor],
    );

    const onTextSizeInput = (e: React.ChangeEvent<HTMLInputElement>) => {
        const v = Number(e.target.value);
        if (Number.isFinite(v)) setTextSizePct(Math.min(115, Math.max(85, v)));
    };

    const onEnvVolumeInput = (e: React.ChangeEvent<HTMLInputElement>) => {
        const v = Number(e.target.value);
        if (Number.isFinite(v)) setEnvVolume(Math.min(100, Math.max(0, v)));
    };

    const handleClearChatHistory = useCallback(() => {
        chat.conversation.clearAllConversations();
    }, [chat.conversation]);

    const languageCode =
        SETTINGS_LANGUAGES.find((o) => o.id === settingsLanguage)?.i18nCode ?? i18n.language.split('-')[0];

    const useDarkFrost = !isSettingsLightMode && activeAnchor !== 'world3d';

    return (
        <>
        <div
            ref={dialogRef}
            id="cu-settings-dialog"
            className={`cu-settings-frost${useDarkFrost ? ' cu-settings-frost--dark' : ''}${
                activeAnchor === 'world3d' ? ' cu-settings-frost--world3d-tab' : ''
            } cu-settings-frost--scroll`}
            role="dialog"
            aria-modal={exportOpen ? undefined : true}
            aria-labelledby="cu-settings-panel-title"
            aria-label={t('settings.title')}
            aria-hidden={settingsBackgroundInert ? true : undefined}
            inert={settingsBackgroundInert ? true : undefined}
            onClick={onClose}
        >
            <header className="cu-settings-header-bar" onClick={(e) => e.stopPropagation()}>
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
                        <SettingsMenuListIcon />
                    </button>
                </div>
                <nav
                    className="cu-settings-anchor-nav"
                    aria-label={t('settings.sectionNav')}
                    onKeyDown={onSettingsAnchorNavKeyDown}
                >
                    <button
                        ref={generalPillRef}
                        type="button"
                        id="cu-settings-anchor-general"
                        className={`cu-settings-anchor-pill${activeAnchor === 'general' ? ' cu-settings-anchor-pill--active' : ''}`}
                        aria-current={activeAnchor === 'general' ? 'true' : undefined}
                        onClick={() => scrollToAnchor('general')}
                    >
                        {t('settings.tabGeneral')}
                    </button>
                    <button
                        ref={world3dPillRef}
                        type="button"
                        id="cu-settings-anchor-world3d"
                        className={`cu-settings-anchor-pill${activeAnchor === 'world3d' ? ' cu-settings-anchor-pill--active' : ''}`}
                        aria-current={activeAnchor === 'world3d' ? 'true' : undefined}
                        onClick={() => scrollToAnchor('world3d')}
                    >
                        {t('settings.tabWorld3d')}
                    </button>
                </nav>
            </header>

            <div className="cu-settings-scroll-stage" onClick={(e) => e.stopPropagation()}>
            <div
                ref={scrollRef}
                className="cu-settings-frost-body"
            >
                <div className="cu-settings-stack">
                    <section
                        ref={generalSectionRef}
                        id="cu-settings-section-general"
                        className="cu-settings-anchor-section"
                        aria-labelledby="cu-settings-heading-general"
                    >
                        <h2 className="cu-settings-anchor-section-title" id="cu-settings-heading-general">
                            <SettingsSectionGearIcon className="cu-settings-anchor-section-title-icon" />
                            <span>{t('settings.tabGeneral')}</span>
                        </h2>
                        <div className="cu-settings-section" aria-labelledby="cu-settings-grp-global">
                            <div className="cu-settings-switch-host cu-settings-switch-host--global">
                                <h3
                                    className="cu-settings-card-title cu-settings-switch-host-title"
                                    id="cu-settings-grp-global"
                                >
                                    {t('settings.global')}
                                </h3>
                                <div className="cu-settings-global-theme-lang">
                                    <SettingsSwitch
                                        id="cu-settings-theme"
                                        label={t('settings.themeAppearance')}
                                        checked={settingsLightMode}
                                        onChange={setSettingsLightMode}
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
                                    <LanguageDropdown value={settingsLanguage} onChange={handleLanguageChange} />
                                </div>
                            </div>
                        </div>

                        <div className="cu-settings-section cu-settings-section--ai" aria-labelledby="cu-settings-grp-ai">
                            <div className="cu-settings-switch-host cu-settings-switch-host--ai">
                                <h3 className="cu-settings-card-title cu-settings-switch-host-title" id="cu-settings-grp-ai">
                                    {t('settings.aiChat')}
                                </h3>
                                <button
                                    type="button"
                                    className="cu-settings-delete-chat-btn"
                                    onClick={handleClearChatHistory}
                                >
                                    <img
                                        className="cu-settings-delete-chat-btn-icon"
                                        src={trashCanIcon}
                                        alt=""
                                        width={17}
                                        height={20}
                                        aria-hidden
                                    />
                                    <span className="cu-settings-delete-chat-btn-label">
                                        {t('settings.deleteChatHistory')}
                                    </span>
                                </button>
                            </div>
                        </div>

                        <div
                            className="cu-settings-section cu-settings-section--visual"
                            aria-labelledby="cu-settings-grp-visual"
                        >
                            <div className="cu-settings-switch-host cu-settings-switch-host--visual">
                                <h3 className="cu-settings-card-title cu-settings-switch-host-title" id="cu-settings-grp-visual">
                                    {t('settings.visualSettings')}
                                </h3>
                                <div className="cu-settings-slider-block">
                                    <div className="cu-settings-slider-label-row">
                                        <span className="cu-settings-slider-label">{t('settings.textSize')}</span>
                                    </div>
                                    <div className="cu-settings-slider-rail cu-settings-slider-rail--text-size">
                                        <span
                                            className="cu-settings-slider-icon-a cu-settings-slider-icon-a--track-start"
                                            aria-hidden
                                        >
                                            Aa
                                        </span>
                                        <input
                                            type="range"
                                            className="cu-settings-range cu-settings-range--text-size"
                                            min={85}
                                            max={115}
                                            step={1}
                                            value={textSizePct}
                                            onChange={onTextSizeInput}
                                            aria-valuemin={85}
                                            aria-valuemax={115}
                                            aria-valuenow={textSizePct}
                                            aria-valuetext={t('settings.textSizeAria', { pct: textSizePct })}
                                            aria-label={t('settings.textSize')}
                                        />
                                        <span
                                            className="cu-settings-slider-icon-a cu-settings-slider-icon-a--lg cu-settings-slider-icon-a--track-end"
                                            aria-hidden
                                        >
                                            Aa
                                        </span>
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
                                <div className="cu-settings-toggle-row">
                                    <span className="cu-settings-toggle-row-label" id="cu-settings-fs-narr-label">
                                        {t('settings.fullScreenNarration')}
                                    </span>
                                    <span className="cu-settings-toggle-row-state" aria-hidden={true}>
                                        {fullScreenNarration ? t('common.on') : t('common.off')}
                                    </span>
                                    <SettingsTrackSwitch
                                        id="cu-settings-fullscreen-narration"
                                        label={t('settings.fullScreenNarration')}
                                        checked={fullScreenNarration}
                                        onChange={setFullScreenNarration}
                                    />
                                </div>
                                <div className="cu-settings-toggle-row">
                                    <span className="cu-settings-toggle-row-label" id="cu-settings-narr-default-label">
                                        {t('settings.narrateTextByDefault')}
                                    </span>
                                    <span className="cu-settings-toggle-row-state" aria-hidden={true}>
                                        {narrateByDefault ? t('common.on') : t('common.off')}
                                    </span>
                                    <SettingsTrackSwitch
                                        id="cu-settings-narrate-default"
                                        label={t('settings.narrateTextByDefault')}
                                        checked={narrateByDefault}
                                        onChange={setNarrateByDefault}
                                    />
                                </div>
                            </div>
                        </div>

                        <div
                            className="cu-settings-section cu-settings-section--audio"
                            aria-labelledby="cu-settings-grp-audio"
                        >
                            <div className="cu-settings-switch-host cu-settings-switch-host--audio">
                                <h3 className="cu-settings-card-title cu-settings-switch-host-title" id="cu-settings-grp-audio">
                                    {t('settings.audioSettings')}
                                </h3>
                                <div
                                    className={`cu-settings-slider-block${
                                        !environmentSoundEnabled ? ' cu-settings-slider-block--disabled' : ''
                                    }`}
                                >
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
                                            value={envVolume}
                                            onChange={onEnvVolumeInput}
                                            disabled={!environmentSoundEnabled}
                                            aria-valuemin={0}
                                            aria-valuemax={100}
                                            aria-valuenow={envVolume}
                                            aria-valuetext={t('settings.environmentSoundsAria', { pct: envVolume })}
                                            aria-label={t('settings.environmentSounds')}
                                        />
                                        <span className="cu-settings-volume-icon cu-settings-volume-icon--env-end" aria-hidden>
                                            <SettingsSpeakerHighIcon />
                                        </span>
                                    </div>
                                </div>
                                <div className="cu-settings-toggle-row">
                                    <span className="cu-settings-toggle-row-label">{t('settings.environmentSound')}</span>
                                    <span className="cu-settings-toggle-row-state" aria-hidden={true}>
                                        {environmentSoundEnabled ? t('common.on') : t('common.off')}
                                    </span>
                                    <SettingsTrackSwitch
                                        id="cu-settings-environment-sound"
                                        label={t('settings.environmentSound')}
                                        checked={environmentSoundEnabled}
                                        onChange={setEnvironmentSoundEnabled}
                                    />
                                </div>
                                <div className="cu-settings-toggle-row">
                                    <span className="cu-settings-toggle-row-label">{t('settings.soundEffects')}</span>
                                    <span className="cu-settings-toggle-row-state" aria-hidden={true}>
                                        {soundEffectsEnabled ? t('common.on') : t('common.off')}
                                    </span>
                                    <SettingsTrackSwitch
                                        id="cu-settings-sound-effects"
                                        label={t('settings.soundEffects')}
                                        checked={soundEffectsEnabled}
                                        onChange={setSoundEffectsEnabled}
                                    />
                                </div>
                            </div>
                        </div>

                        <div
                            className="cu-settings-section cu-settings-section--about"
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
                                    <SettingsAboutChevronIcon expanded={isAboutExpanded} />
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
                        </div>
                    </section>

                    <section
                        ref={world3dSectionRef}
                        id="cu-settings-section-world3d"
                        className="cu-settings-anchor-section cu-settings-anchor-section--world3d"
                        aria-labelledby="cu-settings-heading-world3d"
                    >
                        <h2 className="cu-settings-anchor-section-title" id="cu-settings-heading-world3d">
                            <SettingsSectionCubeIcon className="cu-settings-anchor-section-title-icon" />
                            <span>{t('settings.tabWorld3d')}</span>
                        </h2>
                        <div className="cu-settings-section cu-settings-section--world3d">
                            <World3dSettings />
                        </div>
                    </section>
                </div>
            </div>

            <footer className="cu-settings-export-footer">
                <button
                    type="button"
                    className="cu-settings-export-cta"
                    onClick={() => setExportOpen(true)}
                >
                    <img
                        className="cu-settings-export-cta-icon"
                        src={exportSettingsIcon}
                        alt=""
                        width={20}
                        height={20}
                        aria-hidden
                    />
                    <span className="cu-settings-export-cta-label">{t('settings.export.open')}</span>
                </button>
            </footer>
            </div>
        </div>

        {exportOpen ? (
            <ExportSettingsModal
                languageCode={languageCode}
                onClose={() => setExportOpen(false)}
            />
        ) : null}
        </>
    );
};

export default SettingsPanel;
