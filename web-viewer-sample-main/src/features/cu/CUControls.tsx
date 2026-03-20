import React, { startTransition, useEffect, useRef, useState } from 'react';
import { flushSync } from 'react-dom';
import { useAppMode } from '../../context/AppModeContext';
import { CloudSunIcon, CloudRainIcon, CloudFogIcon } from './WeatherIcons';
import trackSvg from './figma-export-icons/Track.svg';
import sunHorizonSvg from './figma-export-icons/SunHorizon.svg';
import moonStarsSvg from './figma-export-icons/MoonStars.svg';
import speakerSimpleHighSvg from './figma-export-icons/SpeakerSimpleHigh.svg';
import overviewMapGif from './menu-icons/OverviewMap.gif';
import settingsMenuGif from './menu-icons/Settings.gif';
import searchAssistantAvatarUrl from './search-assistant-avatar.svg';
import searchChipSeatPng from './search-suggestion-icons/search-chip-seat.png';
import searchChipToiletPng from './search-suggestion-icons/search-chip-toilet.png';
import searchChipQuietPng from './search-suggestion-icons/search-chip-quiet.png';
import searchBarMicSvg from './search-bar-icons/Microphone.svg';
import searchBarSearchSvg from './search-bar-icons/Search.svg';
import './CUControls.css';

/** Hakuchipin tarkoitus — StreamOnlyWindow kytkee oikean widgetin / navmesh-asetuksen */
export type CUControlsSearchChipIntent = 'seat' | 'restroom' | 'quiet';

interface CUControlsProps {
    isVisible: boolean;
    isViewer: boolean;
    /** Kun annettu, chip sulkee valikon ja kutsuu intentin mukaan (istuin / WC / hiljaisempi reitti) */
    onSearchChipNavigate?: (intent: CUControlsSearchChipIntent) => void;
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

/** Figma 5743-5909 — search assistant copy */
const SEARCH_ASSISTANT_MESSAGE = 'Let me know if you have a question';

/** Hakuehdotusnapit — täyttävät hakukentän ja voivat avata navigoinnin (onSearchChipNavigate) */
const SEARCH_CHIP_FIND_SEAT = 'Find my seat';
const SEARCH_CHIP_FIND_TOILET = 'Find closest toilet';
const SEARCH_CHIP_FIND_QUIET = 'Find nearest quiet area';

/** Prefer a female-presenting system voice for TTS (browser-dependent). */
function pickFemaleSpeechVoice(): SpeechSynthesisVoice | null {
    if (typeof window === 'undefined' || !window.speechSynthesis) return null;
    const voices = window.speechSynthesis.getVoices();
    if (!voices.length) return null;

    const nameHints =
        /female|woman|zira|samantha|karen|moira|fiona|serena|martha|victoria|amy|joanna|ivy|kimberly|linda|susan|hazel|sonia|mathilde|ines|celine/i;

    const byName = voices.find((v) => nameHints.test(v.name));
    if (byName) return byName;

    const enFemale = voices.find(
        (v) =>
            v.lang.toLowerCase().startsWith('en') &&
            (/female/i.test(v.name) || /woman/i.test(v.name))
    );
    if (enFemale) return enFemale;

    return (
        voices.find((v) => v.lang.toLowerCase().startsWith('en')) ??
        voices.find((v) => v.default) ??
        voices[0]
    );
}

type SettingsSwitchProps = {
    id: string;
    label: string;
    checked: boolean;
    onChange: (next: boolean) => void;
};

/** Figma — OFF/ON segmented toggle (node 5512-6057) */
const SettingsSwitch: React.FC<SettingsSwitchProps> = ({ id, label, checked, onChange }) => (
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
        <span className="cu-settings-switch-seg" aria-hidden="true">
            OFF
        </span>
        <span className="cu-settings-switch-seg" aria-hidden="true">
            ON
        </span>
    </button>
);

const CUControls: React.FC<CUControlsProps> = ({ isVisible, isViewer, onSearchChipNavigate }) => {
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
    const [isSettingsPanelOpen, setIsSettingsPanelOpen] = useState(false);
    const [settingsHighPerformance, setSettingsHighPerformance] = useState(false);
    const [isSearchAssistantSpeaking, setIsSearchAssistantSpeaking] = useState(false);
    /** Estää tuplaklikin ennen kuin React ehtii asettaa disabled-tilan */
    const searchAssistantTtsBusyRef = useRef(false);
    /** Valittu TTS-ääni välimuistissa — getVoices + pick ei joka klikillä */
    const searchAssistantVoiceRef = useRef<SpeechSynthesisVoice | null>(null);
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
        if (typeof window === 'undefined' || !window.speechSynthesis) return;
        const synth = window.speechSynthesis;
        const warm = () => {
            const list = synth.getVoices();
            if (list.length) {
                searchAssistantVoiceRef.current = pickFemaleSpeechVoice();
            }
        };
        warm();
        synth.addEventListener('voiceschanged', warm);
        return () => synth.removeEventListener('voiceschanged', warm);
    }, []);

    /** Herätä TTS ja päivitä ääni kun haku avautuu → ensimmäinen klikki nopeampi */
    useEffect(() => {
        if (!isControlsSearchOverlayOpen || typeof window === 'undefined' || !window.speechSynthesis) {
            return;
        }
        const synth = window.speechSynthesis;
        synth.resume();
        const list = synth.getVoices();
        if (list.length) {
            searchAssistantVoiceRef.current = pickFemaleSpeechVoice();
        }
    }, [isControlsSearchOverlayOpen]);

    useEffect(() => {
        if (!isControlsSearchOverlayOpen && typeof window !== 'undefined' && window.speechSynthesis) {
            try {
                dockSpeechRecognitionRef.current?.stop();
            } catch {
                /* ignore */
            }
            dockSpeechRecognitionRef.current = null;
            window.speechSynthesis.cancel();
            searchAssistantTtsBusyRef.current = false;
            searchAssistantVoiceRef.current = null;
            setIsSearchAssistantSpeaking(false);
        }
    }, [isControlsSearchOverlayOpen]);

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

    const playSearchAssistantMessage = () => {
        if (typeof window === 'undefined' || !window.speechSynthesis) return;
        const synth = window.speechSynthesis;
        /* Ei uutta painallusta toiston aikana (myös ennen onstart-kutsua) */
        if (
            searchAssistantTtsBusyRef.current ||
            synth.speaking ||
            synth.pending ||
            isSearchAssistantSpeaking
        ) {
            return;
        }

        searchAssistantTtsBusyRef.current = true;
        /*
         * Chrome: resume + getVoices() täytyy tapahtua samassa käyttäjäklikissä kuin speak(),
         * jotta moottori ei odota ja ääni lähtee heti.
         */
        synth.resume();
        const voices = synth.getVoices();
        const cachedVoice = searchAssistantVoiceRef.current;
        const voiceStillValid =
            cachedVoice !== null &&
            voices.some((v) => v.voiceURI === cachedVoice.voiceURI);
        let voice: SpeechSynthesisVoice | null = voiceStillValid ? cachedVoice : null;
        if (!voiceStillValid) {
            voice = pickFemaleSpeechVoice();
            searchAssistantVoiceRef.current = voice;
        }

        const utter = new SpeechSynthesisUtterance(SEARCH_ASSISTANT_MESSAGE);
        utter.rate = 0.92;
        utter.pitch = 1.06;
        if (voice) utter.voice = voice;

        utter.onend = () => {
            searchAssistantTtsBusyRef.current = false;
            setIsSearchAssistantSpeaking(false);
        };
        utter.onerror = () => {
            searchAssistantTtsBusyRef.current = false;
            setIsSearchAssistantSpeaking(false);
        };

        try {
            /* speak ensin — Reactin tilapäivitys ei saa mennä äänen edelle */
            synth.speak(utter);
        } catch {
            searchAssistantTtsBusyRef.current = false;
            setIsSearchAssistantSpeaking(false);
            return;
        }
        startTransition(() => setIsSearchAssistantSpeaking(true));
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
            rec.interimResults = false;
            rec.maxAlternatives = 1;
            rec.onresult = (event: { results: ArrayLike<{ 0: { transcript: string } }> }) => {
                const text = event.results[0]?.[0]?.transcript?.trim() ?? '';
                if (text) setControlsMenuSearch(text);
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

    /**
     * Mobiili: näppäimistö aukeaa vain jos focus() tulee samassa käyttäjäeleessä kuin klikki.
     * flushSync varmistaa että <input> on DOMissa ennen focus()a (ei rAF/useEffect).
     */
    const openSearchOverlayAndFocusInput = (e?: React.MouseEvent) => {
        e?.stopPropagation();
        if (!isMenuOpen) return;
        flushSync(() => setIsControlsSearchOverlayOpen(true));
        const el = controlsSearchExpandedInputRef.current;
        if (el) {
            el.focus({ preventScroll: true });
        } else {
            /* Harvinainen: ref ei vielä kiinni — microtask säilyttää usein mobiili-näppäimistön */
            queueMicrotask(() => controlsSearchExpandedInputRef.current?.focus({ preventScroll: true }));
        }
    };

    const handleDockMicButtonClick = (e: React.MouseEvent) => {
        e.stopPropagation();
        if (!isControlsSearchOverlayOpen) {
            flushSync(() => setIsControlsSearchOverlayOpen(true));
            queueMicrotask(() => startDockVoiceSearch());
        } else {
            startDockVoiceSearch();
        }
    };

    const handleDockSearchButtonClick = (e: React.MouseEvent) => {
        e.stopPropagation();
        if (!isControlsSearchOverlayOpen) {
            openSearchOverlayAndFocusInput();
            return;
        }
        controlsSearchExpandedInputRef.current?.focus({ preventScroll: true });
    };

    const PeopleIcon = () => (
        <svg xmlns="http://www.w3.org/2000/svg" width="23" height="23" viewBox="0 0 23 23" fill="none" className="cu-icon-btn-svg" aria-hidden>
            <path d="M2.875 7.18769C2.875 6.99706 2.95073 6.81424 3.08552 6.67944C3.22032 6.54465 3.40314 6.46892 3.59377 6.46892H6.93334C7.08826 5.94995 7.40654 5.49483 7.84085 5.17124C8.27515 4.84764 8.8023 4.67285 9.3439 4.67285C9.8855 4.67285 10.4126 4.84764 10.847 5.17124C11.2813 5.49483 11.5995 5.94995 11.7545 6.46892H19.4066C19.5973 6.46892 19.7801 6.54465 19.9149 6.67944C20.0497 6.81424 20.1254 6.99706 20.1254 7.18769C20.1254 7.37832 20.0497 7.56114 19.9149 7.69593C19.7801 7.83073 19.5973 7.90645 19.4066 7.90645H11.7545C11.5995 8.42543 11.2813 8.88054 10.847 9.20414C10.4126 9.52773 9.8855 9.70252 9.3439 9.70252C8.8023 9.70252 8.27515 9.52773 7.84085 9.20414C7.40654 8.88054 7.08826 8.42543 6.93334 7.90645H3.59377C3.40314 7.90645 3.22032 7.83073 3.08552 7.69593C2.95073 7.56114 2.875 7.37832 2.875 7.18769ZM19.4066 15.0941H17.5046C17.3497 14.5751 17.0314 14.12 16.5971 13.7964C16.1628 13.4728 15.6356 13.2981 15.094 13.2981C14.5524 13.2981 14.0253 13.4728 13.591 13.7964C13.1567 14.12 12.8384 14.5751 12.6835 15.0941H3.59377C3.40314 15.0941 3.22032 15.1698 3.08552 15.3046C2.95073 15.4394 2.875 15.6223 2.875 15.8129C2.875 16.0035 2.95073 16.1863 3.08552 16.3211C3.22032 16.4559 3.40314 16.5317 3.59377 16.5317H12.6835C12.8384 17.0506 13.1567 17.5057 13.591 17.8293C14.0253 18.1529 14.5524 18.3277 15.094 18.3277C15.6356 18.3277 16.1628 18.1529 16.5971 17.8293C17.0314 17.5057 17.3497 17.0506 17.5046 16.5317H19.4066C19.5973 16.5317 19.7801 16.4559 19.9149 16.3211C20.0497 16.1863 20.1254 16.0035 20.1254 15.8129C20.1254 15.6223 20.0497 15.4394 19.9149 15.3046C19.7801 15.1698 19.5973 15.0941 19.4066 15.0941Z" fill="#351A84"/>
        </svg>
    );

    return (
        <div className="cu-controls">
            <button
                className={`cu-hamburger ${isMenuOpen ? 'open' : ''}`}
                onClick={toggleMenu}
                title="Open controls"
                type="button"
                aria-expanded={isMenuOpen}
                aria-controls="cu-controls-menu-dialog"
            >
                <span></span>
                <span></span>
                <span></span>
            </button>

            <button
                type="button"
                className={`cu-icon-btn ${isPeopleOpen ? 'active' : ''}`}
                onClick={togglePeople}
                title="People / Groups"
            >
                <PeopleIcon />
            </button>

            {isPeopleOpen && (
                <div
                    className="cu-people-panel cu-people-card"
                    role="dialog"
                    aria-modal="true"
                    aria-labelledby="cu-weather-panel-title"
                >
                    <div className="cu-weather-inner">
                        <div className="cu-weather-container">
                            <div className="cu-weather-header-row">
                                <div
                                    className="cu-weather-box"
                                    role="group"
                                    aria-labelledby="cu-weather-panel-title"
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
                                                    draggable={false}
                                                    aria-hidden
                                                />
                                                <input
                                                    id="cu-time-of-day-slider"
                                                    type="range"
                                                    className="cu-time-slider"
                                                    min={0}
                                                    max={MINUTES_PER_DAY - 1}
                                                    step={1}
                                                    value={timeOfDayMinutes}
                                                    onChange={(e) =>
                                                        setTimeOfDayMinutes(Number(e.target.value))
                                                    }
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
                                        <span>23:59</span>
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
                            <span></span>
                            <span></span>
                            <span></span>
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

                    <div
                        className={`cu-controls-menu-body${isControlsSearchOverlayOpen ? ' cu-controls-menu-body--search-open' : ''}`}
                        onClick={(e) => e.stopPropagation()}
                        hidden={isControlsSearchOverlayOpen}
                    >
                        <div
                            className="cu-controls-menu-actions"
                            role="group"
                            aria-label="Quick actions"
                        >
                            <button
                                type="button"
                                className={`cu-figma-action-btn cu-figma-action-btn--featured ${
                                    controlsMenuPressedCard === 'explore'
                                        ? 'cu-figma-action-btn--pressed'
                                        : ''
                                }`}
                                title="Explore"
                                aria-label="Explore. Visit virtually."
                                aria-pressed={controlsMenuPressedCard === 'explore'}
                                onClick={() => toggleControlsMenuCard('explore')}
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

                            {/* Täysi leveys paneelin paddingin sisällä → kupla oikeaan reunaan */}
                            <div className="cu-controls-search-assistant-strip">
                                <div className="cu-controls-search-assistant" aria-label="Assistant">
                                    <div className="cu-controls-search-assistant-avatar" aria-hidden="true">
                                        <img
                                            src={searchAssistantAvatarUrl}
                                            alt=""
                                            width={32}
                                            height={32}
                                            decoding="async"
                                            draggable={false}
                                            className="cu-controls-search-assistant-avatar-img"
                                        />
                                    </div>
                                    <div className="cu-controls-search-assistant-row">
                                        <blockquote className="cu-controls-search-assistant-bubble">
                                            <p className="cu-controls-search-assistant-bubble-text">
                                                {SEARCH_ASSISTANT_MESSAGE}
                                            </p>
                                            <button
                                                type="button"
                                                className={`cu-controls-search-assistant-voice${
                                                    isSearchAssistantSpeaking
                                                        ? ' cu-controls-search-assistant-voice--playing'
                                                        : ''
                                                }`}
                                                title={
                                                    isSearchAssistantSpeaking
                                                        ? 'Playing message'
                                                        : 'Play message'
                                                }
                                                aria-label={
                                                    isSearchAssistantSpeaking
                                                        ? 'Message is playing'
                                                        : `Play message: ${SEARCH_ASSISTANT_MESSAGE}`
                                                }
                                                aria-busy={isSearchAssistantSpeaking}
                                                disabled={isSearchAssistantSpeaking}
                                                onClick={(e) => {
                                                    e.stopPropagation();
                                                    playSearchAssistantMessage();
                                                }}
                                            >
                                                <span className="cu-controls-search-assistant-voice-icon" aria-hidden>
                                                    <img
                                                        src={speakerSimpleHighSvg}
                                                        alt=""
                                                        width={17}
                                                        height={17}
                                                        draggable={false}
                                                        className="cu-controls-search-assistant-voice-img"
                                                    />
                                                </span>
                                            </button>
                                        </blockquote>
                                    </div>
                                </div>
                            </div>

                            <div className="cu-controls-search-panel-inner">
                                <section
                                    className="cu-controls-search-section"
                                    aria-label="Search suggestions"
                                >
                                    <div className="cu-controls-search-chips" role="group">
                                        <button
                                            type="button"
                                            className="cu-controls-search-chip"
                                            onClick={() => handleSearchChipClick(SEARCH_CHIP_FIND_SEAT, 'seat')}
                                        >
                                            <span className="cu-controls-search-chip-label">
                                                {SEARCH_CHIP_FIND_SEAT}
                                            </span>
                                            <span
                                                className="cu-controls-search-chip-icon"
                                                style={{
                                                    backgroundImage: `url(${searchChipSeatPng})`,
                                                }}
                                                aria-hidden
                                            />
                                        </button>
                                        <button
                                            type="button"
                                            className="cu-controls-search-chip"
                                            onClick={() => handleSearchChipClick(SEARCH_CHIP_FIND_TOILET, 'restroom')}
                                        >
                                            <span className="cu-controls-search-chip-label">
                                                {SEARCH_CHIP_FIND_TOILET}
                                            </span>
                                            <span
                                                className="cu-controls-search-chip-icon"
                                                style={{
                                                    backgroundImage: `url(${searchChipToiletPng})`,
                                                }}
                                                aria-hidden
                                            />
                                        </button>
                                        <button
                                            type="button"
                                            className="cu-controls-search-chip"
                                            onClick={() => handleSearchChipClick(SEARCH_CHIP_FIND_QUIET, 'quiet')}
                                        >
                                            <span className="cu-controls-search-chip-label">
                                                {SEARCH_CHIP_FIND_QUIET}
                                            </span>
                                            <span
                                                className="cu-controls-search-chip-icon"
                                                style={{
                                                    backgroundImage: `url(${searchChipQuietPng})`,
                                                }}
                                                aria-hidden
                                            />
                                        </button>
                                    </div>
                                </section>
                            </div>
                        </div>
                    )}

                    <div
                        className="cu-controls-menu-search-dock"
                        onClick={(e) => e.stopPropagation()}
                    >
                        {!isControlsSearchOverlayOpen ? (
                            <div className="cu-controls-menu-search-inner cu-controls-menu-search-inner--collapsed">
                                <button
                                    type="button"
                                    className="cu-controls-menu-search-edge-btn"
                                    title="Voice search"
                                    aria-label="Voice search"
                                    onClick={handleDockMicButtonClick}
                                >
                                    <img
                                        src={searchBarMicSvg}
                                        alt=""
                                        width={20}
                                        height={20}
                                        draggable={false}
                                        className="cu-controls-menu-search-edge-img"
                                    />
                                </button>
                                <button
                                    type="button"
                                    className="cu-controls-menu-search-open"
                                    aria-label="Open search"
                                    aria-expanded={false}
                                    onClick={openSearchOverlayAndFocusInput}
                                >
                                    <span className="cu-controls-menu-search-placeholder">Search</span>
                                </button>
                                <button
                                    type="button"
                                    className="cu-controls-menu-search-edge-btn"
                                    title="Search"
                                    aria-label="Open search"
                                    onClick={handleDockSearchButtonClick}
                                >
                                    <img
                                        src={searchBarSearchSvg}
                                        alt=""
                                        width={20}
                                        height={20}
                                        draggable={false}
                                        className="cu-controls-menu-search-edge-img"
                                    />
                                </button>
                            </div>
                        ) : (
                            <div className="cu-controls-menu-search-inner cu-controls-menu-search-inner--expanded">
                                <button
                                    type="button"
                                    className="cu-controls-search-back"
                                    title="Back"
                                    aria-label="Close search"
                                    onClick={() => setIsControlsSearchOverlayOpen(false)}
                                >
                                    <svg
                                        xmlns="http://www.w3.org/2000/svg"
                                        width="22"
                                        height="22"
                                        viewBox="0 0 24 24"
                                        fill="none"
                                        aria-hidden
                                    >
                                        <path
                                            d="M15 18l-6-6 6-6"
                                            stroke="currentColor"
                                            strokeWidth="2"
                                            strokeLinecap="round"
                                            strokeLinejoin="round"
                                        />
                                    </svg>
                                </button>
                                <button
                                    type="button"
                                    className="cu-controls-menu-search-edge-btn"
                                    title="Voice search"
                                    aria-label="Voice search"
                                    onClick={handleDockMicButtonClick}
                                >
                                    <img
                                        src={searchBarMicSvg}
                                        alt=""
                                        width={20}
                                        height={20}
                                        draggable={false}
                                        className="cu-controls-menu-search-edge-img"
                                    />
                                </button>
                                <input
                                    ref={controlsSearchExpandedInputRef}
                                    id="cu-controls-menu-search"
                                    type="search"
                                    className="cu-controls-menu-search-input"
                                    placeholder="Search"
                                    value={controlsMenuSearch}
                                    onChange={(e) => setControlsMenuSearch(e.target.value)}
                                    autoComplete="off"
                                    autoCorrect="off"
                                    autoCapitalize="none"
                                    spellCheck={false}
                                    inputMode="search"
                                    enterKeyHint="search"
                                    aria-label="Search query"
                                />
                                <button
                                    type="button"
                                    className="cu-controls-menu-search-edge-btn"
                                    title="Search"
                                    aria-label="Focus search field"
                                    onClick={handleDockSearchButtonClick}
                                >
                                    <img
                                        src={searchBarSearchSvg}
                                        alt=""
                                        width={20}
                                        height={20}
                                        draggable={false}
                                        className="cu-controls-menu-search-edge-img"
                                    />
                                </button>
                            </div>
                        )}
                    </div>
                </div>
            )}

            {isSettingsPanelOpen && (
                <div
                    id="cu-settings-dialog"
                    className="cu-settings-frost"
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
                                <span></span>
                                <span></span>
                                <span></span>
                            </button>
                        </div>
                    </header>

                    <div
                        className="cu-settings-frost-body"
                        onClick={(e) => e.stopPropagation()}
                    >
                        <p className="cu-settings-page-lead">
                            Find the setup that works best for you.
                        </p>

                        <div className="cu-settings-stack">
                            <section
                                className="cu-settings-card"
                                aria-labelledby="cu-settings-grp-global"
                            >
                                <h2 className="cu-settings-card-title" id="cu-settings-grp-global">
                                    Global
                                </h2>
                                <div className="cu-settings-card-rows">
                                    <div className="cu-settings-item">
                                        <div className="cu-settings-item-text">
                                            <span className="cu-settings-item-label">High performance</span>
                                            <span className="cu-settings-item-desc">
                                                Sharper visuals, more GPU use
                                            </span>
                                        </div>
                                        <div className="cu-settings-item-trail">
                                            <SettingsSwitch
                                                id="cu-settings-high-perf"
                                                label="High performance graphics"
                                                checked={settingsHighPerformance}
                                                onChange={setSettingsHighPerformance}
                                            />
                                        </div>
                                    </div>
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
