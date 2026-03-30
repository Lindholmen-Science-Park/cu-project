import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { flushSync } from 'react-dom';
import { useAppMode } from '../../context/AppModeContext';
import { CloudSunIcon, CloudRainIcon, CloudFogIcon } from './WeatherIcons';
import trackSvg from './figma-export-icons/Track.svg';
import sunHorizonSvg from './figma-export-icons/SunHorizon.svg';
import moonStarsSvg from './figma-export-icons/MoonStars.svg';
import chatsSvg from './figma-export-icons/Chats.svg';
import overviewMapGif from './menu-icons/OverviewMap.gif';
import settingsMenuGif from './menu-icons/Settings.gif';
import searchAssistantAvatarUrl from './search-assistant-avatar.svg';
import searchChipSeatPng from './search-suggestion-icons/search-chip-seat.png';
import searchChipToiletPng from './search-suggestion-icons/search-chip-toilet.png';
import searchChipQuietPng from './search-suggestion-icons/search-chip-quiet.png';
import searchBarMicSvg from './search-bar-icons/Microphone.svg';
import searchBarSearchSvg from './search-bar-icons/Search.svg';
import listSvg from './List.svg';
import { ThemeCloudSunIcon, ThemeMoonIcon } from './ThemeAppearanceIcons';
import { sendMessage } from '../streaming/streamConstants';
import './CUControls.css';
import '../streaming/DarkMode.css';

/** Hakuchipin tarkoitus — StreamOnlyWindow kytkee oikean widgetin / navmesh-asetuksen */
export type CUControlsSearchChipIntent = 'seat' | 'restroom' | 'quiet';

interface CUControlsProps {
    isVisible: boolean;
    isViewer: boolean;
    /** Kun annettu, chip sulkee valikon ja kutsuu intentin mukaan (istuin / WC / hiljaisempi reitti) */
    onSearchChipNavigate?: (intent: CUControlsSearchChipIntent) => void;
    /** Explore quick action: parent can jump camera/player to default explore point */
    onExploreClick?: () => void;
    /** True when the user has an ongoing AI conversation for the search avatar */
    hasActiveConversation?: boolean;
    onOpenAssistantChat?: () => void;
    /** Kun streamin istuin-Play/Pause overlay on — piilota People / Groups */
    hidePeopleGroupsButton?: boolean;
    /** Kun streamin reittipaneelissa on hamburger — piilota oikean yläkulman hamburger */
    hideHamburgerButton?: boolean;
    /** Istuinreitti-overlay: sama kuin .cu-controls mutta kiinnitetty stream-seat-nav-info__route-row -alustaan */
    embeddedInSeatRoute?: boolean;
    /** Send a message to the AI agent from the search input */
    onSendToAI?: (text: string) => void;
    /** Latest AI response text (displayed truncated in the bubble) */
    lastAIResponseText?: string;
    /** True when the latest AI response is an error */
    lastAIResponseIsError?: boolean;
    /** True while the AI agent is generating a response */
    aiTyping?: boolean;
}

type WeatherOption = 'sun' | 'rain' | 'fog';

type ControlsMenuCardId = 'explore';

const MINUTES_PER_DAY = 24 * 60;

/** Default slider position: 12:00 (noon), minutes from midnight */
const DEFAULT_TIME_OF_DAY_MINUTES = 12 * 60;

/** 0 … 1439 → "HH:MM" (24 h) */
function formatClockFromMinutes(totalMinutes: number): string {
    const m = Math.max(0, Math.min(MINUTES_PER_DAY - 1, Math.round(totalMinutes)));
    const h = Math.floor(m / 60);
    const min = m % 60;
    return `${String(h).padStart(2, '0')}:${String(min).padStart(2, '0')}`;
}

/** Hakuehdotusnapit — täyttävät hakukentän ja voivat avata navigoinnin (onSearchChipNavigate) */
const SEARCH_CHIP_FIND_SEAT = 'Find my seat';
const SEARCH_CHIP_FIND_TOILET = 'Find closest toilet';
const SEARCH_CHIP_FIND_QUIET = 'Find nearest quiet area';

const SEARCH_SUGGESTION_CHIPS: {
    label: string;
    intent: CUControlsSearchChipIntent;
    icon: string;
    comingSoon?: boolean;
}[] = [
    { label: SEARCH_CHIP_FIND_SEAT, intent: 'seat', icon: searchChipSeatPng },
    { label: SEARCH_CHIP_FIND_TOILET, intent: 'restroom', icon: searchChipToiletPng, comingSoon: true },
    { label: SEARCH_CHIP_FIND_QUIET, intent: 'quiet', icon: searchChipQuietPng, comingSoon: true },
];

const THEME_STORAGE_KEY = 'cuThemeMode';

const getInitialLightMode = (): boolean => {
    if (typeof window === 'undefined') return true;
    try {
        const saved = window.localStorage.getItem(THEME_STORAGE_KEY);
        if (saved === 'light') return true;
        if (saved === 'dark') return false;
    } catch {
        // ignore storage read failures
    }
    // Default: light (not OS preference)
    return true;
};

type SettingsSwitchProps = {
    id: string;
    label: string;
    checked: boolean;
    onChange: (next: boolean) => void;
    /** Vasen segmentti (oletus: OFF) */
    leftContent?: React.ReactNode;
    /** Oikea segmentti (oletus: ON) */
    rightContent?: React.ReactNode;
};

/** Figma — OFF/ON segmented toggle (node 5512-6057) */
const SettingsSwitch: React.FC<SettingsSwitchProps> = ({
    id,
    label,
    checked,
    onChange,
    leftContent,
    rightContent,
}) => {
    const rich = Boolean(leftContent ?? rightContent);
    const segClass = rich
        ? 'cu-settings-switch-seg cu-settings-switch-seg--rich'
        : 'cu-settings-switch-seg';
    return (
        <button
            type="button"
            id={id}
            role="switch"
            aria-checked={checked}
            aria-label={label}
            className={`cu-settings-switch ${checked ? 'cu-settings-switch--on' : ''}`}
            onClick={() => onChange(!checked)}
        >
            <span className="cu-settings-switch-highlight" aria-hidden="true" />
            <span className={segClass} aria-hidden="true">
                {leftContent ?? 'OFF'}
            </span>
            <span className={segClass} aria-hidden="true">
                {rightContent ?? 'ON'}
            </span>
        </button>
    );
};

/** Figma Dropdown_Language_LIGHT — kielivalinnat (node 5706-7163) */
export type SettingsLanguageId = 'english' | 'french' | 'castellano' | 'svenska';

const SETTINGS_LANGUAGES: ReadonlyArray<{
    id: SettingsLanguageId;
    label: string;
    /** ISO-tyylinen lyhenne, näytetään pienessä laatikossa */
    code: string;
}> = [
    { id: 'english', label: 'English', code: 'EN' },
    { id: 'french', label: 'French', code: 'FR' },
    { id: 'castellano', label: 'Espanol - Castellano', code: 'ES' },
    { id: 'svenska', label: 'Svenska', code: 'SV' },
];

function settingsLanguageLabel(id: SettingsLanguageId): string {
    return SETTINGS_LANGUAGES.find((o) => o.id === id)?.label ?? SETTINGS_LANGUAGES[0].label;
}

function settingsLanguageCode(id: SettingsLanguageId): string {
    return SETTINGS_LANGUAGES.find((o) => o.id === id)?.code ?? SETTINGS_LANGUAGES[0].code;
}

/** Globe.svg — valitun kielen nimen vasemmalla */
const LanguageGlobeIcon: React.FC = () => (
    <svg
        className="cu-lang-dropdown-globe"
        width={24}
        height={24}
        viewBox="0 0 24 24"
        fill="none"
        xmlns="http://www.w3.org/2000/svg"
        aria-hidden
    >
        <path
            d="M12 2.25C10.0716 2.25 8.18657 2.82183 6.58319 3.89317C4.97982 4.96451 3.73013 6.48726 2.99218 8.26884C2.25422 10.0504 2.06114 12.0108 2.43735 13.9021C2.81355 15.7934 3.74215 17.5307 5.10571 18.8943C6.46928 20.2579 8.20656 21.1865 10.0979 21.5627C11.9892 21.9389 13.9496 21.7458 15.7312 21.0078C17.5127 20.2699 19.0355 19.0202 20.1068 17.4168C21.1782 15.8134 21.75 13.9284 21.75 12C21.747 9.41505 20.7188 6.93683 18.891 5.109C17.0632 3.28116 14.585 2.25298 12 2.25ZM20.25 12C20.2507 12.7608 20.1456 13.5181 19.9378 14.25H16.3275C16.5575 12.7588 16.5575 11.2412 16.3275 9.75H19.9378C20.1456 10.4819 20.2507 11.2392 20.25 12ZM9.5625 15.75H14.4375C13.9572 17.3237 13.1235 18.7667 12 19.9688C10.877 18.7664 10.0433 17.3235 9.5625 15.75ZM9.19688 14.25C8.93939 12.7611 8.93939 11.2389 9.19688 9.75H14.8106C15.0681 11.2389 15.0681 12.7611 14.8106 14.25H9.19688ZM3.75 12C3.74935 11.2392 3.85442 10.4819 4.06219 9.75H7.6725C7.4425 11.2412 7.4425 12.7588 7.6725 14.25H4.06219C3.85442 13.5181 3.74935 12.7608 3.75 12ZM14.4375 8.25H9.5625C10.0428 6.67632 10.8765 5.2333 12 4.03125C13.1231 5.23361 13.9567 6.67653 14.4375 8.25ZM19.3434 8.25H16.0041C15.5832 6.70585 14.8738 5.25532 13.9134 3.975C15.0738 4.25375 16.1602 4.7801 17.098 5.51799C18.0359 6.25588 18.8032 7.18784 19.3472 8.25H19.3434ZM10.0866 3.975C9.12619 5.25532 8.41683 6.70585 7.99594 8.25H4.65282C5.19682 7.18784 5.96407 6.25588 6.90196 5.51799C7.83985 4.7801 8.92621 4.25375 10.0866 3.975ZM4.65282 15.75H7.99594C8.41683 17.2941 9.12619 18.7447 10.0866 20.025C8.92621 19.7463 7.83985 19.2199 6.90196 18.482C5.96407 17.7441 5.19682 16.8122 4.65282 15.75ZM13.9134 20.025C14.8738 18.7447 15.5832 17.2941 16.0041 15.75H19.3472C18.8032 16.8122 18.0359 17.7441 17.098 18.482C16.1602 19.2199 15.0738 19.7463 13.9134 20.025Z"
            fill="currentColor"
        />
    </svg>
);

/** CaretUp.svg — oikealla, avautuu kielilistaan */
const LanguageCaretUpIcon: React.FC<{ open: boolean }> = ({ open }) => (
    <svg
        className={`cu-lang-dropdown-caret${open ? ' cu-lang-dropdown-caret--open' : ''}`}
        width={24}
        height={16}
        viewBox="0 0 24 16"
        fill="none"
        xmlns="http://www.w3.org/2000/svg"
        aria-hidden
    >
        <path
            d="M20.2969 11.796C20.1924 11.9009 20.0682 11.9841 19.9314 12.0409C19.7947 12.0976 19.6481 12.1269 19.5 12.1269C19.3519 12.1269 19.2053 12.0976 19.0686 12.0409C18.9318 11.9841 18.8076 11.9009 18.7031 11.796L12.0009 5.09379L5.29687 11.796C5.08553 12.0073 4.79888 12.1261 4.5 12.1261C4.20111 12.1261 3.91447 12.0073 3.70312 11.796C3.49178 11.5846 3.37305 11.298 3.37305 10.9991C3.37305 10.7002 3.49178 10.4136 3.70312 10.2022L11.2031 2.70222C11.3076 2.59734 11.4318 2.51413 11.5686 2.45735C11.7053 2.40057 11.8519 2.37134 12 2.37134C12.1481 2.37134 12.2947 2.40057 12.4314 2.45735C12.5682 2.51413 12.6924 2.59734 12.7969 2.70222L20.2969 10.2022C20.4018 10.3067 20.485 10.4309 20.5418 10.5677C20.5985 10.7044 20.6278 10.851 20.6278 10.9991C20.6278 11.1472 20.5985 11.2938 20.5418 11.4305C20.485 11.5673 20.4018 11.6915 20.2969 11.796Z"
            fill="currentColor"
        />
    </svg>
);

const SettingsLanguageDropdownLight: React.FC<{
    value: SettingsLanguageId;
    onChange: (id: SettingsLanguageId) => void;
}> = ({ value, onChange }) => {
    const [open, setOpen] = useState(false);
    const rootRef = useRef<HTMLDivElement>(null);

    useEffect(() => {
        if (!open) return;
        const onDocMouseDown = (e: MouseEvent) => {
            if (rootRef.current && !rootRef.current.contains(e.target as Node)) {
                setOpen(false);
            }
        };
        const onKeyDown = (e: KeyboardEvent) => {
            if (e.key === 'Escape') setOpen(false);
        };
        document.addEventListener('mousedown', onDocMouseDown);
        document.addEventListener('keydown', onKeyDown);
        return () => {
            document.removeEventListener('mousedown', onDocMouseDown);
            document.removeEventListener('keydown', onKeyDown);
        };
    }, [open]);

    const listId = 'cu-settings-lang-listbox';
    const triggerId = 'cu-settings-lang-trigger';

    return (
        <div className="Dropdown_Language_LIGHT" ref={rootRef}>
            <div
                className={`cu-lang-dropdown-anchor${open ? ' cu-lang-dropdown-anchor--open' : ''}`}
            >
                <button
                    type="button"
                    id={triggerId}
                    className="cu-lang-dropdown-trigger"
                    aria-label={`Language, ${settingsLanguageLabel(value)} (${settingsLanguageCode(value)})`}
                    aria-haspopup="listbox"
                    aria-expanded={open}
                    aria-controls={listId}
                    onClick={() => setOpen((v) => !v)}
                >
                    <span className="cu-lang-dropdown-trigger-main">
                        <LanguageGlobeIcon />
                        <span className="cu-lang-dropdown-value-row">
                            <span className="cu-lang-dropdown-value">{settingsLanguageLabel(value)}</span>
                            <span className="cu-lang-dropdown-code" aria-hidden>
                                {settingsLanguageCode(value)}
                            </span>
                        </span>
                    </span>
                    <LanguageCaretUpIcon open={open} />
                </button>
                {open ? (
                    <div
                        id={listId}
                        role="listbox"
                        className="cu-lang-dropdown-list"
                        aria-label="Language"
                    >
                        {SETTINGS_LANGUAGES.map((opt) => (
                            <button
                                key={opt.id}
                                type="button"
                                role="option"
                                aria-selected={value === opt.id}
                                className={`cu-lang-dropdown-option${value === opt.id ? ' cu-lang-dropdown-option--selected' : ''}`}
                                onClick={() => {
                                    onChange(opt.id);
                                    setOpen(false);
                                }}
                            >
                                <span className="cu-lang-dropdown-option-name">{opt.label}</span>
                                <span className="cu-lang-dropdown-code">{opt.code}</span>
                            </button>
                        ))}
                    </div>
                ) : null}
            </div>
        </div>
    );
};

const CUControls: React.FC<CUControlsProps> = ({
    isVisible,
    isViewer,
    onSearchChipNavigate,
    onExploreClick,
    hasActiveConversation = false,
    onOpenAssistantChat,
    hidePeopleGroupsButton = false,
    hideHamburgerButton = false,
    embeddedInSeatRoute = false,
    onSendToAI,
    lastAIResponseText,
    lastAIResponseIsError = false,
    aiTyping = false,
}) => {
    const [isMenuOpen, setIsMenuOpen] = useState(false);
    const [isPeopleOpen, setIsPeopleOpen] = useState(false);
    const [selectedWeather, setSelectedWeather] = useState<WeatherOption>('sun');
    /** Minutes from midnight (0 = 00:00); default 12:00 */
    const [timeOfDayMinutes, setTimeOfDayMinutes] = useState(DEFAULT_TIME_OF_DAY_MINUTES);
    const [controlsMenuSearch, setControlsMenuSearch] = useState('');
    /** Figma 5743-5909 — full search surface when user taps the dock search control */
    const [isControlsSearchOverlayOpen, setIsControlsSearchOverlayOpen] = useState(false);
    const controlsSearchExpandedInputRef = useRef<HTMLInputElement>(null);
    const [controlsMenuPressedCard, setControlsMenuPressedCard] = useState<ControlsMenuCardId | null>(
        null
    );
    const [explorePressedFlash, setExplorePressedFlash] = useState(false);
    const explorePressedFlashTimerRef = useRef<number | null>(null);
    const [isSettingsPanelOpen, setIsSettingsPanelOpen] = useState(false);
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
    /** Hakudockin Web Speech API -tunnistus (mikrofoni) */
    const dockSpeechRecognitionRef = useRef<{ stop: () => void } | null>(null);
    const { setMode } = useAppMode();

    useEffect(() => {
        if (!isSettingsPanelOpen) return;
        const onKeyDown = (e: KeyboardEvent) => {
            if (e.key === 'Escape') setIsSettingsPanelOpen(false);
        };
        window.addEventListener('keydown', onKeyDown);
        return () => window.removeEventListener('keydown', onKeyDown);
    }, [isSettingsPanelOpen]);

    useEffect(() => {
        if (!isMenuOpen) setIsControlsSearchOverlayOpen(false);
    }, [isMenuOpen]);

    useEffect(() => {
        if (typeof document === 'undefined') return;
        const mode = settingsLightMode ? 'light' : 'dark';
        const root = document.documentElement;
        root.setAttribute('data-theme', mode);
        try {
            window.localStorage.setItem(THEME_STORAGE_KEY, mode);
        } catch {
            // ignore storage write failures
        }
    }, [settingsLightMode]);

    // Clear filter text whenever user leaves the search view.
    useEffect(() => {
        if (!isControlsSearchOverlayOpen) {
            setControlsMenuSearch('');
        }
    }, [isControlsSearchOverlayOpen]);

    useEffect(() => {
        if (!isMenuOpen || !isControlsSearchOverlayOpen) return;
        const onKeyDown = (e: KeyboardEvent) => {
            if (e.key === 'Escape') {
                e.stopPropagation();
                setIsControlsSearchOverlayOpen(false);
            }
        };
        window.addEventListener('keydown', onKeyDown);
        return () => window.removeEventListener('keydown', onKeyDown);
    }, [isMenuOpen, isControlsSearchOverlayOpen]);

    useEffect(() => {
        if (isControlsSearchOverlayOpen) return;
        try {
            dockSpeechRecognitionRef.current?.stop();
        } catch {
            /* ignore */
        }
        dockSpeechRecognitionRef.current = null;
    }, [isControlsSearchOverlayOpen]);

    useEffect(() => {
        return () => {
            if (explorePressedFlashTimerRef.current != null) {
                window.clearTimeout(explorePressedFlashTimerRef.current);
            }
        };
    }, []);

    /** Streamin reittipaneelin hamburger — sama kuin toggleMenu */
    useEffect(() => {
        if (typeof window === 'undefined') return;
        const onToggle = () => {
            setIsMenuOpen((prev) => !prev);
            setIsPeopleOpen(false);
            setIsSettingsPanelOpen(false);
        };
        window.addEventListener('cu-controls-toggle-menu', onToggle);
        return () => window.removeEventListener('cu-controls-toggle-menu', onToggle);
    }, []);

    const filteredSearchSuggestionChips = useMemo(() => {
        const q = controlsMenuSearch.trim().toLowerCase();
        if (!q) return SEARCH_SUGGESTION_CHIPS;
        return SEARCH_SUGGESTION_CHIPS.filter((c) => c.label.toLowerCase().includes(q));
    }, [controlsMenuSearch]);

    if (!isVisible || isViewer) {
        return null;
    }

    const toggleMenu = () => {
        setIsMenuOpen((prev) => !prev);
        if (isPeopleOpen) setIsPeopleOpen(false);
        setIsSettingsPanelOpen(false);
    };

    const togglePeople = () => {
        setIsPeopleOpen((prev) => !prev);
        if (isMenuOpen) setIsMenuOpen(false);
        setIsSettingsPanelOpen(false);
    };

    const switchToDevMode = () => {
        setIsMenuOpen(false);
        setIsPeopleOpen(false);
        setIsSettingsPanelOpen(false);
        setMode('dev');
    };

    const closeControlsMenu = () => {
        setIsMenuOpen(false);
        setControlsMenuSearch('');
        setIsControlsSearchOverlayOpen(false);
        setControlsMenuPressedCard(null);
    };

    /** Hakuchippi: täytä kenttä; jos parent antaa callbackin, sulje overlay + valikko ja avaa widget / asetus */
    const handleSearchChipClick = (chipLabel: string, intent: CUControlsSearchChipIntent) => {
        setControlsMenuSearch(chipLabel);
        if (!onSearchChipNavigate) return;
        setIsControlsSearchOverlayOpen(false);
        setIsMenuOpen(false);
        setControlsMenuPressedCard(null);
        onSearchChipNavigate(intent);
    };

    const toggleControlsMenuCard = (id: ControlsMenuCardId) => {
        setControlsMenuPressedCard((prev) => (prev === id ? null : id));
    };

    const handleExploreClick = () => {
        if (explorePressedFlashTimerRef.current != null) {
            window.clearTimeout(explorePressedFlashTimerRef.current);
        }
        setExplorePressedFlash(true);
        explorePressedFlashTimerRef.current = window.setTimeout(() => {
            setExplorePressedFlash(false);
            explorePressedFlashTimerRef.current = null;
        }, 220);

        if (!onExploreClick) {
            toggleControlsMenuCard('explore');
            return;
        }
        setControlsMenuPressedCard('explore');
        setIsControlsSearchOverlayOpen(false);
        setIsMenuOpen(false);
        onExploreClick();
    };

    const closeSettingsPanel = () => {
        setIsSettingsPanelOpen(false);
    };

    /** Sulje Settings ja avaa controls-valikko (Explore / Settings / Dev) */
    const closeSettingsAndOpenControlsMenu = () => {
        setIsSettingsPanelOpen(false);
        setIsPeopleOpen(false);
        setIsMenuOpen(true);
        setControlsMenuSearch('');
        setIsControlsSearchOverlayOpen(false);
        setControlsMenuPressedCard(null);
    };

    /** Avaa Settings-näkymän (Figma 2026 APRIL DEMO — node 4002-10775) */
    const openSettingsPanel = () => {
        setIsPeopleOpen(false);
        setIsSettingsPanelOpen(true);
        closeControlsMenu();
    };

    /** Figma search bar — mikrofoni (äänihaku), jos selain tukee SpeechRecognition */
    const startDockVoiceSearch = () => {
        if (typeof window === 'undefined') return;
        type RecInstance = {
            lang: string;
            interimResults: boolean;
            maxAlternatives: number;
            onresult: ((ev: { results: ArrayLike<{ 0: { transcript: string } }> }) => void) | null;
            onerror: (() => void) | null;
            onend: (() => void) | null;
            start: () => void;
            stop: () => void;
        };
        type RecCtor = new () => RecInstance;
        const w = window as typeof window & {
            SpeechRecognition?: RecCtor;
            webkitSpeechRecognition?: RecCtor;
        };
        const Ctor = w.SpeechRecognition ?? w.webkitSpeechRecognition;
        if (!Ctor) return;
        try {
            dockSpeechRecognitionRef.current?.stop();
        } catch {
            /* ignore */
        }
        try {
            const rec = new Ctor();
            rec.lang = /^fi/i.test(navigator.language || '') ? 'fi-FI' : 'en-US';
            rec.interimResults = true;
            rec.maxAlternatives = 1;
            rec.onresult = (event: any) => {
                const results = event?.results;
                if (!results) return;
                let text = '';
                for (let i = 0; i < results.length; i++) {
                    const alt = results[i]?.[0];
                    if (!alt?.transcript) continue;
                    text += `${alt.transcript} `;
                }
                const normalized = text.trim();
                if (normalized) setControlsMenuSearch(normalized);
            };
            rec.onerror = () => {
                dockSpeechRecognitionRef.current = null;
            };
            rec.onend = () => {
                dockSpeechRecognitionRef.current = null;
            };
            dockSpeechRecognitionRef.current = rec;
            rec.start();
        } catch {
            dockSpeechRecognitionRef.current = null;
        }
    };

    const stopDockVoiceSearch = () => {
        try {
            dockSpeechRecognitionRef.current?.stop();
        } catch {
            /* ignore */
        }
    };

    const handleDockSearchInputFocus = () => {
        if (isControlsSearchOverlayOpen) return;
        flushSync(() => setIsControlsSearchOverlayOpen(true));
        queueMicrotask(() => controlsSearchExpandedInputRef.current?.focus({ preventScroll: true }));
    };

    const submitDockSearch = () => {
        const q = controlsMenuSearch.trim();
        if (!q) return;
        if (!isControlsSearchOverlayOpen) {
            flushSync(() => setIsControlsSearchOverlayOpen(true));
        }
        onSendToAI?.(q);
        setControlsMenuSearch('');
        queueMicrotask(() => controlsSearchExpandedInputRef.current?.blur());
    };

    const handleDockSendClick = (e: React.MouseEvent) => {
        e.stopPropagation();
        submitDockSearch();
    };

    const dockSearchHasText = controlsMenuSearch.trim().length > 0;

    const PeopleIcon = () => (
        <svg xmlns="http://www.w3.org/2000/svg" width="23" height="23" viewBox="0 0 23 23" fill="none" className="cu-icon-btn-svg" aria-hidden>
            <path d="M2.875 7.18769C2.875 6.99706 2.95073 6.81424 3.08552 6.67944C3.22032 6.54465 3.40314 6.46892 3.59377 6.46892H6.93334C7.08826 5.94995 7.40654 5.49483 7.84085 5.17124C8.27515 4.84764 8.8023 4.67285 9.3439 4.67285C9.8855 4.67285 10.4126 4.84764 10.847 5.17124C11.2813 5.49483 11.5995 5.94995 11.7545 6.46892H19.4066C19.5973 6.46892 19.7801 6.54465 19.9149 6.67944C20.0497 6.81424 20.1254 6.99706 20.1254 7.18769C20.1254 7.37832 20.0497 7.56114 19.9149 7.69593C19.7801 7.83073 19.5973 7.90645 19.4066 7.90645H11.7545C11.5995 8.42543 11.2813 8.88054 10.847 9.20414C10.4126 9.52773 9.8855 9.70252 9.3439 9.70252C8.8023 9.70252 8.27515 9.52773 7.84085 9.20414C7.40654 8.88054 7.08826 8.42543 6.93334 7.90645H3.59377C3.40314 7.90645 3.22032 7.83073 3.08552 7.69593C2.95073 7.56114 2.875 7.37832 2.875 7.18769ZM19.4066 15.0941H17.5046C17.3497 14.5751 17.0314 14.12 16.5971 13.7964C16.1628 13.4728 15.6356 13.2981 15.094 13.2981C14.5524 13.2981 14.0253 13.4728 13.591 13.7964C13.1567 14.12 12.8384 14.5751 12.6835 15.0941H3.59377C3.40314 15.0941 3.22032 15.1698 3.08552 15.3046C2.95073 15.4394 2.875 15.6223 2.875 15.8129C2.875 16.0035 2.95073 16.1863 3.08552 16.3211C3.22032 16.4559 3.40314 16.5317 3.59377 16.5317H12.6835C12.8384 17.0506 13.1567 17.5057 13.591 17.8293C14.0253 18.1529 14.5524 18.3277 15.094 18.3277C15.6356 18.3277 16.1628 18.1529 16.5971 17.8293C17.0314 17.5057 17.3497 17.0506 17.5046 16.5317H19.4066C19.5973 16.5317 19.7801 16.4559 19.9149 16.3211C20.0497 16.1863 20.1254 16.0035 20.1254 15.8129C20.1254 15.6223 20.0497 15.4394 19.9149 15.3046C19.7801 15.1698 19.5973 15.0941 19.4066 15.0941Z" fill="#351A84"/>
        </svg>
    );

    return (
        <div
            className={`cu-controls${embeddedInSeatRoute ? ' cu-controls--seat-route-embed' : ''}`}
        >
            {!hideHamburgerButton && (
                <button
                    className={`cu-hamburger ${isMenuOpen ? 'open' : ''}`}
                    onClick={toggleMenu}
                    title="Open controls"
                    type="button"
                    aria-expanded={isMenuOpen}
                    aria-controls="cu-controls-menu-dialog"
                >
                    <img src={listSvg} alt="" className="cu-hamburger-icon" />
                </button>
            )}

            {!hidePeopleGroupsButton && (
                <button
                    type="button"
                    className={`cu-icon-btn ${isPeopleOpen ? 'active' : ''}`}
                    onClick={togglePeople}
                    title="People / Groups"
                >
                    <PeopleIcon />
                </button>
            )}

            {!hidePeopleGroupsButton && isPeopleOpen && (
                <div
                    className="cu-people-panel cu-people-card"
                    role="dialog"
                    aria-modal="true"
                    aria-labelledby="cu-weather-panel-title"
                >
                    <div className="cu-weather-inner">
                        <div className="cu-weather-container">
                            <div className="cu-weather-header-row">
                                {/* Weather buttons hidden until connected to real functionality */}
                                <div
                                    className="cu-weather-box"
                                    role="group"
                                    aria-labelledby="cu-weather-panel-title"
                                    style={{ display: 'none' }}
                                >
                                    <span className="cu-weather-label" id="cu-weather-panel-title">
                                        Weather
                                    </span>
                                    <button
                                        type="button"
                                        className={`cu-weather-btn ${selectedWeather === 'sun' ? 'active' : ''}`}
                                        title="Sun"
                                        aria-label="Weather: Sun"
                                        aria-pressed={selectedWeather === 'sun'}
                                        onClick={() => setSelectedWeather('sun')}
                                    >
                                        <CloudSunIcon />
                                    </button>
                                    <button
                                        type="button"
                                        className={`cu-weather-btn ${selectedWeather === 'rain' ? 'active' : ''}`}
                                        title="Rain"
                                        aria-label="Weather: Rain"
                                        aria-pressed={selectedWeather === 'rain'}
                                        onClick={() => setSelectedWeather('rain')}
                                    >
                                        <CloudRainIcon />
                                    </button>
                                    <button
                                        type="button"
                                        className={`cu-weather-btn ${selectedWeather === 'fog' ? 'active' : ''}`}
                                        title="Fog"
                                        aria-label="Weather: Fog"
                                        aria-pressed={selectedWeather === 'fog'}
                                        onClick={() => setSelectedWeather('fog')}
                                    >
                                        <CloudFogIcon />
                                    </button>
                                </div>
                                <button
                                    type="button"
                                    className="cu-people-close-btn"
                                    style={{ marginLeft: 'auto' }}
                                    onClick={() => setIsPeopleOpen(false)}
                                    aria-label="Close panel"
                                >
                                    <span className="cu-people-close-x" aria-hidden>
                                        ×
                                    </span>
                                </button>
                            </div>
                            <div className="cu-weather-time-block">
                                <span className="cu-weather-sublabel" id="cu-time-of-day-label">
                                    Time of the day
                                </span>
                                <div
                                    className="cu-time-slider-block"
                                    role="group"
                                    aria-labelledby="cu-time-of-day-label"
                                >
                                    <div className="cu-time-slider-row">
                                        <div className="cu-time-slider-rail">
                                            <img
                                                className="cu-time-slider-end-icon"
                                                src={sunHorizonSvg}
                                                alt=""
                                                width={28}
                                                height={28}
                                                draggable={false}
                                                aria-hidden
                                            />
                                            <div className="cu-time-slider-track-wrap">
                                                <img
                                                    className="cu-time-slider-track-img"
                                                    src={trackSvg}
                                                    alt=""
                                                    width={254}
                                                    height={6}
                                                    draggable={false}
                                                    aria-hidden
                                                />
                                                <input
                                                    id="cu-time-of-day-slider"
                                                    type="range"
                                                    className="cu-time-slider"
                                                    min={0}
                                                    max={MINUTES_PER_DAY - 1}
                                                    step={60}
                                                    value={timeOfDayMinutes}
                                                    onChange={(e) => {
                                                        const mins = Number(e.target.value);
                                                        setTimeOfDayMinutes(mins);
                                                        sendMessage('skyControlRequest', { timeOfDay: mins / 60 });
                                                    }}
                                                    aria-label="Time of day"
                                                    aria-valuemin={0}
                                                    aria-valuemax={MINUTES_PER_DAY - 1}
                                                    aria-valuenow={timeOfDayMinutes}
                                                    aria-valuetext={formatClockFromMinutes(
                                                        timeOfDayMinutes
                                                    )}
                                                />
                                            </div>
                                            <img
                                                className="cu-time-slider-end-icon"
                                                src={moonStarsSvg}
                                                alt=""
                                                width={28}
                                                height={28}
                                                draggable={false}
                                                aria-hidden
                                            />
                                        </div>
                                    </div>
                                    <div className="cu-time-slider-ticks" aria-hidden>
                                        <span>00:00</span>
                                        <span>06:00</span>
                                        <span>12:00</span>
                                        <span>18:00</span>
                                        <span>23:00</span>
                                    </div>
                                </div>
                            </div>
                        </div>
                    </div>
                </div>
            )}

            {isMenuOpen && (
                <div
                    id="cu-controls-menu-dialog"
                    className="cu-controls-menu-frost"
                    role="dialog"
                    aria-modal="true"
                    aria-label={isControlsSearchOverlayOpen ? 'Search' : 'Controls'}
                    onClick={closeControlsMenu}
                >
                    {isControlsSearchOverlayOpen ? (
                        <button
                            type="button"
                            className="cu-hamburger cu-controls-menu-frost-hamburger"
                            title="Back to quick actions"
                            aria-label="Back to quick actions. Close search."
                            onClick={(e) => {
                                e.stopPropagation();
                                setIsControlsSearchOverlayOpen(false);
                            }}
                        >
                            <img src={listSvg} alt="" className="cu-hamburger-icon" />
                        </button>
                    ) : (
                        <button
                            type="button"
                            className="cu-controls-menu-x"
                            onClick={(e) => {
                                e.stopPropagation();
                                closeControlsMenu();
                            }}
                            aria-label="Close"
                        >
                            <span className="cu-controls-menu-x-char" aria-hidden>
                                ×
                            </span>
                        </button>
                    )}

                    {!isControlsSearchOverlayOpen && (
                        <div
                            className="cu-controls-menu-body"
                            onClick={(e) => e.stopPropagation()}
                        >
                            <div
                                className="cu-controls-menu-actions"
                                role="group"
                                aria-label="Quick actions"
                            >
                                <button
                                    type="button"
                                    className={`cu-figma-action-btn cu-figma-action-btn--featured ${
                                        explorePressedFlash
                                            ? 'cu-figma-action-btn--pressed'
                                            : ''
                                    }`}
                                    title="Explore"
                                    aria-label="Explore. Visit virtually."
                                    aria-pressed={explorePressedFlash}
                                    onClick={handleExploreClick}
                                >
                                    <div className="cu-figma-action-btn-row">
                                        <span className="cu-figma-action-btn-icon-wrap cu-figma-action-btn-icon-wrap--featured">
                                            <img
                                                className="cu-figma-action-btn-gif cu-figma-action-btn-gif--featured"
                                                src={overviewMapGif}
                                                alt=""
                                                width={96}
                                                height={96}
                                                draggable={false}
                                            />
                                        </span>
                                        <span className="cu-figma-action-btn-text-stack">
                                            <span className="cu-figma-action-btn-title">Explore</span>
                                            <span className="cu-figma-action-btn-sub">Visit virtually</span>
                                        </span>
                                    </div>
                                </button>
                                <button
                                    type="button"
                                    className="cu-figma-action-btn cu-figma-action-btn--featured"
                                    title="Settings"
                                    aria-label="Settings. Find the setup that works best for you."
                                    onClick={openSettingsPanel}
                                >
                                    <div className="cu-figma-action-btn-row">
                                        <span className="cu-figma-action-btn-icon-wrap cu-figma-action-btn-icon-wrap--featured">
                                            <img
                                                className="cu-figma-action-btn-gif cu-figma-action-btn-gif--featured"
                                                src={settingsMenuGif}
                                                alt=""
                                                width={96}
                                                height={96}
                                                draggable={false}
                                            />
                                        </span>
                                        <span className="cu-figma-action-btn-text-stack">
                                            <span className="cu-figma-action-btn-title">Settings</span>
                                            <span className="cu-figma-action-btn-sub">
                                                Find the setup that works best for you.
                                            </span>
                                        </span>
                                    </div>
                                </button>
                                <button
                                    type="button"
                                    className="cu-figma-action-btn cu-figma-action-btn--dev-chip"
                                    title="Dev Mode"
                                    aria-label="Dev Mode. Tools and debug."
                                    onClick={switchToDevMode}
                                >
                                    <span className="cu-figma-action-btn-text-stack cu-figma-action-btn-text-stack--dev-chip">
                                        <span className="cu-figma-action-btn-title">Dev Mode</span>
                                        <span className="cu-figma-action-btn-sub">Tools &amp; debug</span>
                                    </span>
                                </button>
                            </div>
                        </div>
                    )}

                    {isControlsSearchOverlayOpen && (
                        <div
                            className="cu-controls-search-panel"
                            role="region"
                            aria-labelledby="cu-controls-search-panel-heading"
                            onClick={(e) => e.stopPropagation()}
                        >
                            <div className="cu-controls-search-panel-inner">
                                <h2
                                    className="cu-controls-search-panel-title"
                                    id="cu-controls-search-panel-heading"
                                >
                                    Search
                                </h2>
                            </div>

                            {/* Assistant bubble — only visible when there's chat history or AI is typing */}
                            {(hasActiveConversation || aiTyping) && (
                            <div className="cu-controls-search-assistant-strip">
                                <div className="cu-controls-search-assistant" aria-label="Assistant">
                                    <blockquote className="cu-controls-search-assistant-bubble">
                                        <div
                                            className="cu-controls-search-assistant-avatar cu-controls-search-assistant-avatar--in-bubble"
                                            aria-hidden="true"
                                        >
                                            <img
                                                src={searchAssistantAvatarUrl}
                                                alt=""
                                                width={56}
                                                height={56}
                                                decoding="async"
                                                draggable={false}
                                                className="cu-controls-search-assistant-avatar-img"
                                            />
                                        </div>
                                        <div className="cu-controls-search-assistant-bubble-main">
                                            {aiTyping ? (
                                                <div className="cu-controls-search-typing-indicator">
                                                    <span className="cu-controls-search-typing-dot" />
                                                    <span className="cu-controls-search-typing-dot" />
                                                    <span className="cu-controls-search-typing-dot" />
                                                </div>
                                            ) : (
                                                <p className={`cu-controls-search-assistant-bubble-text${lastAIResponseText && lastAIResponseIsError ? ' cu-controls-search-assistant-bubble-text--error' : ''}`}>
                                                    {lastAIResponseText || 'Should we continue our conversation?'}
                                                </p>
                                            )}
                                            {onOpenAssistantChat && !aiTyping ? (
                                                <button
                                                    type="button"
                                                    className="cu-controls-search-assistant-open-chat"
                                                    title="Open chat with assistant"
                                                    aria-label="Open chat"
                                                    onClick={(e) => {
                                                        e.stopPropagation();
                                                        onOpenAssistantChat();
                                                    }}
                                                >
                                                    <span
                                                        className="cu-controls-search-assistant-open-chat-icon"
                                                        aria-hidden="true"
                                                    >
                                                        <img
                                                            src={chatsSvg}
                                                            alt=""
                                                            width={16}
                                                            height={16}
                                                            draggable={false}
                                                            className="cu-controls-search-assistant-open-chat-img"
                                                        />
                                                    </span>
                                                    <span className="cu-controls-search-assistant-open-chat-label">
                                                        Open Chat
                                                    </span>
                                                </button>
                                            ) : null}
                                        </div>
                                    </blockquote>
                                </div>
                            </div>
                            )}

                            <div className="cu-controls-search-panel-inner">
                                <section
                                    className="cu-controls-search-section"
                                    aria-label="Search suggestions"
                                >
                                    <div className="cu-controls-search-chips" role="group">
                                        {filteredSearchSuggestionChips.length === 0 ? (
                                            <p className="cu-controls-search-chips-empty" role="status">
                                                No matching suggestions
                                            </p>
                                        ) : (
                                            filteredSearchSuggestionChips.map((chip) => (
                                                <button
                                                    key={chip.label}
                                                    type="button"
                                                    className={`cu-controls-search-chip${
                                                        chip.label === SEARCH_CHIP_FIND_SEAT
                                                            ? ' cu-controls-search-chip--find-seat'
                                                            : chip.label === SEARCH_CHIP_FIND_TOILET
                                                                ? ' cu-controls-search-chip--toilet'
                                                                : chip.label === SEARCH_CHIP_FIND_QUIET
                                                                    ? ' cu-controls-search-chip--quiet'
                                                            : ''
                                                    }${
                                                        controlsMenuSearch.trim().toLowerCase() ===
                                                        chip.label.trim().toLowerCase()
                                                            ? ' cu-controls-search-chip--pressed'
                                                            : ''
                                                    }${chip.comingSoon ? ' cu-controls-search-chip--coming-soon' : ''}`}
                                                    disabled={chip.comingSoon}
                                                    onClick={() => handleSearchChipClick(chip.label, chip.intent)}
                                                >
                                                    <span
                                                        className="cu-controls-search-chip-icon"
                                                        style={{
                                                            backgroundImage: `url(${chip.icon})`,
                                                        }}
                                                        aria-hidden
                                                    />
                                                    <span className="cu-controls-search-chip-label">{chip.label}</span>
                                                </button>
                                            ))
                                        )}
                                    </div>
                                </section>
                            </div>
                        </div>
                    )}

                    <div
                        className="cu-controls-menu-search-dock"
                        onClick={(e) => e.stopPropagation()}
                    >
                        <div className="cu-controls-menu-search-shell">
                            <div className="cu-controls-menu-search-inner cu-controls-menu-search-inner--collapsed">
                                <div
                                    className="cu-controls-menu-search-field-row"
                                    onClick={(e) => e.stopPropagation()}
                                >
                                    <img
                                        src={searchBarSearchSvg}
                                        alt=""
                                        width={20}
                                        height={20}
                                        draggable={false}
                                        className="cu-controls-menu-search-edge-img"
                                        aria-hidden
                                    />
                                    <input
                                        ref={controlsSearchExpandedInputRef}
                                        id="cu-controls-search-filter-input"
                                        name="cu-controls-search"
                                        type="search"
                                        className="cu-controls-menu-search-filter-input"
                                        placeholder="Search or ask a question"
                                        aria-label="Search"
                                        autoComplete="off"
                                        autoCorrect="off"
                                        autoCapitalize="none"
                                        spellCheck={false}
                                        value={controlsMenuSearch}
                                        onChange={(e) => setControlsMenuSearch(e.target.value)}
                                        onFocus={handleDockSearchInputFocus}
                                        onClick={(e) => e.stopPropagation()}
                                        onKeyDown={(e) => {
                                            if (e.key === 'Enter') {
                                                e.preventDefault();
                                                if (controlsMenuSearch.trim()) submitDockSearch();
                                            }
                                        }}
                                    />
                                </div>
                            </div>
                            <button
                                type="button"
                                className={`cu-controls-menu-search-edge-btn ${
                                    dockSearchHasText
                                        ? 'cu-controls-menu-search-send-btn'
                                        : 'cu-controls-menu-search-mic-btn'
                                }`}
                                title={dockSearchHasText ? 'Send' : 'Voice search'}
                                aria-label={dockSearchHasText ? 'Send search' : 'Voice search'}
                                onMouseDown={(e) => {
                                    if (dockSearchHasText) e.preventDefault();
                                }}
                                onPointerDown={(e) => {
                                    if (dockSearchHasText) return;
                                    e.preventDefault();
                                    e.stopPropagation();
                                    if (!isControlsSearchOverlayOpen) {
                                        flushSync(() => setIsControlsSearchOverlayOpen(true));
                                        queueMicrotask(() => startDockVoiceSearch());
                                    } else {
                                        startDockVoiceSearch();
                                    }
                                }}
                                onPointerUp={(e) => {
                                    if (dockSearchHasText) return;
                                    e.preventDefault();
                                    e.stopPropagation();
                                    stopDockVoiceSearch();
                                }}
                                onPointerCancel={(e) => {
                                    if (dockSearchHasText) return;
                                    e.preventDefault();
                                    e.stopPropagation();
                                    stopDockVoiceSearch();
                                }}
                                onClick={dockSearchHasText ? handleDockSendClick : (e) => {
                                    e.preventDefault();
                                    e.stopPropagation();
                                }}
                            >
                                {dockSearchHasText ? (
                                    <svg
                                        className="cu-controls-menu-search-send-icon"
                                        viewBox="0 0 23 23"
                                        fill="none"
                                        xmlns="http://www.w3.org/2000/svg"
                                        aria-hidden
                                    >
                                        <path
                                            d="M21.563 11.4905C21.5636 11.7466 21.4958 11.9983 21.3666 12.2194C21.2374 12.4406 21.0515 12.6232 20.828 12.7483L5.74112 21.3744C5.52462 21.4972 5.2802 21.5621 5.03134 21.5631C4.80204 21.5619 4.57637 21.5058 4.37316 21.3996C4.16994 21.2934 3.99509 21.1401 3.86319 20.9525C3.73128 20.765 3.64616 20.5486 3.61493 20.3214C3.5837 20.0942 3.60726 19.8629 3.68365 19.6467L6.10949 12.4635C6.1332 12.3933 6.17804 12.3321 6.23787 12.2884C6.29771 12.2446 6.3696 12.2204 6.44371 12.2191H12.9378C13.0363 12.2194 13.1338 12.1993 13.2243 12.1603C13.3148 12.1212 13.3962 12.0639 13.4636 11.9921C13.531 11.9202 13.5829 11.8352 13.6161 11.7425C13.6493 11.6497 13.6631 11.5511 13.6565 11.4528C13.6402 11.2679 13.5547 11.0961 13.4171 10.9716C13.2795 10.8472 13.0999 10.7793 12.9144 10.7816H6.44551C6.37032 10.7816 6.29703 10.758 6.23594 10.7142C6.17485 10.6704 6.12906 10.6085 6.105 10.5372L3.67916 3.35495C3.5826 3.07966 3.5721 2.7815 3.64903 2.5001C3.72596 2.21869 3.88669 1.96735 4.10987 1.77946C4.33305 1.59158 4.60812 1.47604 4.89852 1.44821C5.18892 1.42037 5.48092 1.48156 5.73573 1.62363L20.8298 10.2389C21.052 10.3638 21.237 10.5455 21.3658 10.7655C21.4946 10.9854 21.5627 11.2356 21.563 11.4905Z"
                                            fill="currentColor"
                                        />
                                    </svg>
                                ) : (
                                    <img
                                        src={searchBarMicSvg}
                                        alt=""
                                        width={20}
                                        height={20}
                                        draggable={false}
                                        className="cu-controls-menu-search-edge-img"
                                    />
                                )}
                            </button>
                        </div>
                    </div>
                </div>
            )}

            {isSettingsPanelOpen && (
                <div
                    id="cu-settings-dialog"
                    className={`cu-settings-frost${isSettingsLightMode ? '' : ' cu-settings-frost--dark'}`}
                    role="dialog"
                    aria-modal="true"
                    aria-labelledby="cu-settings-panel-title"
                    aria-label="Settings"
                    onClick={closeSettingsPanel}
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
                                    closeSettingsAndOpenControlsMenu();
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
                                    <SettingsLanguageDropdownLight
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
            )}
        </div>
    );
};

export default CUControls;
