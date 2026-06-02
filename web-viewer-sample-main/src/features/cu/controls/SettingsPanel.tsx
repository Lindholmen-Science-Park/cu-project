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
    SettingsSpeakerHighIcon,
    SettingsSpeakerLowIcon,
} from './settings-icons/SettingsIcons';
import World3dSettings from './World3dSettings';
import { useModalAccessibility } from '../../streaming/hooks/useModalAccessibility';
import { useSeatSheetForeground } from '../../streaming/hooks/useSeatSheetForeground';
import { useChat } from '../../streaming/contexts';
import { readStorageString } from '../../../services/settingsBundle/storage';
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
    /** Which section is in view (scroll spy — visual + aria-pressed only; never aria-current). */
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
    const worldSectionRef = useRef<HTMLElement>(null);
    const activeAnchorRef = useRef<SettingsAnchor>(activeAnchor);
    activeAnchorRef.current = activeAnchor;
    const seatSheetForeground = useSeatSheetForeground();
    useModalAccessibility(dialogRef, { enabled: !seatSheetForeground });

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

    useEffect(() => {
        const root = scrollRef.current;
        const general = generalSectionRef.current;
        const world = worldSectionRef.current;
        if (!root || !general || !world) return;

        const sections: { id: SettingsAnchor; el: HTMLElement }[] = [
            { id: 'general', el: general },
            { id: 'world3d', el: world },
        ];

        const observer = new IntersectionObserver(
            (entries) => {
                const visible = entries
                    .filter((e) => e.isIntersecting)
                    .sort((a, b) => b.intersectionRatio - a.intersectionRatio);
                const top = visible[0]?.target;
                if (!top) return;
                const match = sections.find((s) => s.el === top);
                if (!match || match.id === activeAnchorRef.current) return;
                setActiveAnchor(match.id);
            },
            { root, threshold: [0.15, 0.35, 0.55], rootMargin: '-12% 0px -45% 0px' },
        );

        sections.forEach((s) => observer.observe(s.el));
        return () => observer.disconnect();
    }, []);

    const scrollToAnchor = useCallback((anchor: SettingsAnchor) => {
        const el = anchor === 'general' ? generalSectionRef.current : worldSectionRef.current;
        el?.scrollIntoView({ behavior: 'smooth', block: 'start' });
        setActiveAnchor(anchor);
        activeAnchorRef.current = anchor;
    }, []);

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
        <div
            ref={dialogRef}
            id="cu-settings-dialog"
            className={`cu-settings-frost${useDarkFrost ? ' cu-settings-frost--dark' : ''}${
                activeAnchor === 'world3d' ? ' cu-settings-frost--world3d-tab' : ''
            } cu-settings-frost--scroll`}
            role="dialog"
            aria-modal="true"
            aria-labelledby="cu-settings-panel-title"
            aria-label={t('settings.title')}
            aria-hidden={seatSheetForeground ? true : undefined}
            inert={seatSheetForeground ? true : undefined}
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
                <nav className="cu-settings-anchor-nav" aria-label={t('settings.sectionNav')}>
                    <button
                        type="button"
                        className={`cu-settings-anchor-pill${activeAnchor === 'general' ? ' cu-settings-anchor-pill--active' : ''}`}
                        aria-pressed={activeAnchor === 'general'}
                        onClick={() => scrollToAnchor('general')}
                    >
                        {t('settings.tabGeneral')}
                    </button>
                    <button
                        type="button"
                        className={`cu-settings-anchor-pill${activeAnchor === 'world3d' ? ' cu-settings-anchor-pill--active' : ''}`}
                        aria-pressed={activeAnchor === 'world3d'}
                        onClick={() => scrollToAnchor('world3d')}
                    >
                        {t('settings.tabWorld3d')}
                    </button>
                </nav>
            </header>

            <div
                ref={scrollRef}
                className="cu-settings-frost-body cu-settings-frost-body--with-footer"
                onClick={(e) => e.stopPropagation()}
            >
                <div className="cu-settings-stack">
                    <section
                        ref={generalSectionRef}
                        id="cu-settings-section-general"
                        className="cu-settings-scroll-section"
                        aria-labelledby="cu-settings-section-general-title"
                    >
                        <h2 className="cu-settings-section-heading" id="cu-settings-section-general-title">
                            {t('settings.tabGeneral')}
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
                                    {t('settings.deleteChatHistory')}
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
                        ref={worldSectionRef}
                        id="cu-settings-section-world3d"
                        className="cu-settings-scroll-section cu-settings-scroll-section--world3d"
                        aria-labelledby="cu-settings-section-world3d-title"
                    >
                        <h2 className="cu-settings-section-heading" id="cu-settings-section-world3d-title">
                            {t('settings.tabWorld3d')}
                        </h2>
                        <div className="cu-settings-section cu-settings-section--world3d">
                            <World3dSettings />
                        </div>
                    </section>
                </div>
            </div>

            <footer className="cu-settings-export-footer" onClick={(e) => e.stopPropagation()}>
                <button
                    type="button"
                    className="cu-settings-export-cta"
                    onClick={() => setExportOpen(true)}
                >
                    {t('settings.export.open')}
                </button>
            </footer>

            {exportOpen && (
                <ExportSettingsModal
                    languageCode={languageCode}
                    onClose={() => setExportOpen(false)}
                />
            )}
        </div>
    );
};

export default SettingsPanel;
