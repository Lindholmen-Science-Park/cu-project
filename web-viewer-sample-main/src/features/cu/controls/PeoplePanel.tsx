import React, { useEffect } from 'react';
import { useTranslation } from 'react-i18next';
import {
    CU_SLIDER_MIN_MINUTES,
    CU_SLIDER_MAX_MINUTES,
    formatTimeOfDayLabelHh,
} from '../constants';
import WeatherSeasonPicker from './WeatherSeasonPicker';
import PanelCloseButton from './PanelCloseButton';
import PanelSettingsButton from './PanelSettingsButton';
import trackSvg from '../figma-export-icons/Track.svg';
import sunHorizonSvg from '../figma-export-icons/SunHorizon.svg';
import moonStarsSvg from '../figma-export-icons/MoonStars.svg';
import { useControl, useEnvironment, useNavigation } from '../../streaming/contexts';
import './PeoplePanel.css';

/** Quick settings: Weather + Seasons rows. Set `true` to show again. */
const SHOW_WEATHER_SEASON_PICKER = false;

/** PersonSimpleWalk + Wheelchair accessible from 2026-DEMO_Designs_icon (also in figma-export-icons/*.svg). */
const WalkingModeIcon: React.FC = () => (
    <svg
        className="cu-exploring-mode-icon"
        width={28}
        height={28}
        viewBox="0 0 23 23"
        fill="none"
        xmlns="http://www.w3.org/2000/svg"
        aria-hidden
    >
        <path
            fill="currentColor"
            d="M10.7816 4.31257C10.7816 3.74393 10.9502 3.18807 11.2661 2.71527C11.582 2.24246 12.031 1.87396 12.5564 1.65635C13.0817 1.43875 13.6598 1.38181 14.2175 1.49274C14.7752 1.60368 15.2875 1.8775 15.6896 2.27959C16.0917 2.68167 16.3655 3.19396 16.4765 3.75167C16.5874 4.30938 16.5305 4.88746 16.3129 5.41281C16.0952 5.93816 15.7267 6.38718 15.2539 6.7031C14.7811 7.01901 14.2253 7.18763 13.6566 7.18763C12.8941 7.18763 12.1628 6.88473 11.6237 6.34555C11.0845 5.80637 10.7816 5.07508 10.7816 4.31257ZM18.688 12.219C16.1148 12.219 14.9316 11.0241 13.6791 9.75992C13.3619 9.43917 13.034 9.10764 12.6908 8.80935C9.3665 5.92171 4.04583 10.8515 3.82121 11.0627C3.68745 11.1944 3.61051 11.3731 3.60683 11.5608C3.60315 11.7485 3.67302 11.9301 3.80151 12.0669C3.93 12.2038 4.10692 12.2849 4.29444 12.293C4.48196 12.3011 4.66522 12.2355 4.80503 12.1103C5.64114 11.3549 6.56119 10.6981 7.54712 10.1525C8.7852 9.48948 9.82831 9.23342 10.6648 9.38167L5.8095 20.5576C5.73369 20.7324 5.73038 20.9301 5.8003 21.1074C5.87021 21.2846 6.00763 21.4268 6.18236 21.5028C6.27263 21.5427 6.37027 21.5632 6.46897 21.563C6.60905 21.563 6.74609 21.5222 6.86325 21.4454C6.98041 21.3686 7.07258 21.2593 7.12844 21.1308L10.1464 14.1884L12.9379 16.183V20.8442C12.9379 21.0348 13.0136 21.2177 13.1484 21.3524C13.2832 21.4872 13.466 21.563 13.6566 21.563C13.8473 21.563 14.0301 21.4872 14.1649 21.3524C14.2997 21.2177 14.3754 21.0348 14.3754 20.8442V15.8128C14.3754 15.6984 14.3481 15.5857 14.2957 15.4839C14.2434 15.3822 14.1675 15.2944 14.0744 15.2279L10.7322 12.8407L11.9388 10.0627C12.176 10.2819 12.4114 10.5182 12.6576 10.7671C13.9307 12.0564 15.5155 13.6565 18.688 13.6565C18.8786 13.6565 19.0615 13.5808 19.1962 13.446C19.331 13.3112 19.4068 13.1284 19.4068 12.9378C19.4068 12.7471 19.331 12.5643 19.1962 12.4295C19.0615 12.2947 18.8786 12.219 18.688 12.219Z"
        />
    </svg>
);

const WheelchairModeIcon: React.FC = () => (
    <svg
        className="cu-exploring-mode-icon"
        width={28}
        height={28}
        viewBox="0 0 24 24"
        fill="none"
        xmlns="http://www.w3.org/2000/svg"
        aria-hidden
    >
        <path
            fill="currentColor"
            d="M13.5 4.5C13.5 3.90666 13.676 3.32664 14.0056 2.83329C14.3353 2.33994 14.8038 1.95543 15.352 1.72836C15.9002 1.5013 16.5034 1.44189 17.0853 1.55765C17.6673 1.6734 18.2018 1.95912 18.6214 2.37868C19.0409 2.79824 19.3266 3.33279 19.4424 3.91473C19.5582 4.49667 19.4987 5.09987 19.2717 5.64805C19.0446 6.19623 18.6601 6.66477 18.1668 6.99441C17.6734 7.32405 17.0934 7.5 16.5 7.5C15.7044 7.5 14.9413 7.18393 14.3787 6.62132C13.8161 6.05871 13.5 5.29565 13.5 4.5ZM15 15C14.8011 15 14.6104 15.079 14.4697 15.2197C14.3291 15.3603 14.25 15.5511 14.25 15.75C14.25 16.64 13.9861 17.51 13.4917 18.2501C12.9972 18.9901 12.2944 19.5669 11.4721 19.9075C10.6498 20.2481 9.74505 20.3372 8.87213 20.1635C7.99922 19.9899 7.1974 19.5613 6.56806 18.932C5.93872 18.3026 5.51014 17.5008 5.33651 16.6279C5.16287 15.755 5.25199 14.8502 5.59258 14.0279C5.93318 13.2057 6.50995 12.5029 7.24997 12.0084C7.99 11.5139 8.86002 11.25 9.75004 11.25C9.94895 11.25 10.1397 11.171 10.2804 11.0303C10.421 10.8897 10.5 10.6989 10.5 10.5C10.5 10.3011 10.421 10.1103 10.2804 9.96967C10.1397 9.82902 9.94895 9.75 9.75004 9.75C8.56335 9.75 7.40331 10.1019 6.41662 10.7612C5.42992 11.4205 4.66089 12.3575 4.20676 13.4539C3.75264 14.5503 3.63382 15.7567 3.86533 16.9205C4.09684 18.0844 4.66829 19.1535 5.5074 19.9926C6.34652 20.8318 7.41561 21.4032 8.5795 21.6347C9.74338 21.8662 10.9498 21.7474 12.0461 21.2933C13.1425 20.8392 14.0796 20.0701 14.7389 19.0834C15.3981 18.0967 15.75 16.9367 15.75 15.75C15.75 15.5511 15.671 15.3603 15.5304 15.2197C15.3897 15.079 15.199 15 15 15ZM18.75 12H13.2957L14.9007 9.20813C14.9962 9.04193 15.0244 8.84547 14.9796 8.65909C14.9348 8.4727 14.8204 8.31055 14.6597 8.20594C13.0531 7.16147 11.1551 6.65707 9.24189 6.76617C7.32873 6.87527 5.50032 7.59217 4.02285 8.8125C3.94285 8.8738 3.87602 8.9506 3.82636 9.0383C3.7767 9.12601 3.74523 9.22282 3.73382 9.32296C3.72242 9.4231 3.73131 9.52451 3.75997 9.62114C3.78864 9.71776 3.83648 9.80762 3.90065 9.88534C3.96482 9.96306 4.044 10.0271 4.13345 10.0735C4.2229 10.1199 4.3208 10.1479 4.42129 10.1556C4.52178 10.1634 4.6228 10.1508 4.71832 10.1186C4.81384 10.0865 4.90189 10.0354 4.97723 9.96844C6.11586 9.03056 7.50553 8.44887 8.97274 8.29598C10.44 8.14309 11.9197 8.42578 13.2272 9.10875L11.3494 12.375C11.2835 12.4891 11.2489 12.6185 11.2489 12.7503C11.249 12.882 11.2837 13.0114 11.3497 13.1255C11.4156 13.2395 11.5105 13.3342 11.6247 13.3999C11.7388 13.4657 11.8683 13.5002 12 13.5H17.835L16.515 20.1028C16.4761 20.2977 16.5162 20.5001 16.6264 20.6656C16.7366 20.831 16.908 20.9459 17.1029 20.985C17.1513 20.995 17.2006 21 17.25 21C17.4232 20.9997 17.5909 20.9395 17.7247 20.8296C17.8585 20.7197 17.9501 20.567 17.9841 20.3972L19.4841 12.8972C19.5059 12.7885 19.5032 12.6763 19.4765 12.5687C19.4497 12.4612 19.3994 12.3609 19.3292 12.2751C19.259 12.1893 19.1706 12.1201 19.0705 12.0725C18.9703 12.025 18.8609 12.0002 18.75 12Z"
        />
    </svg>
);

interface PeoplePanelProps {
    onClose: () => void;
    /** Opens full Settings panel (gear in header). */
    onOpenSettings: () => void;
    /** In bird's-eye (overview), show only time-of-day slider and close — no weather/seasons/exploring mode. */
    overviewTimeOnly?: boolean;
}

const PeoplePanel: React.FC<PeoplePanelProps> = ({ onClose, onOpenSettings, overviewTimeOnly = false }) => {
    const { timeOfDayMinutes, applyTimeOfDay } = useEnvironment();
    const { navmeshMode, navmeshBaking, handleNavmeshModeChange } = useNavigation();
    const { peopleVisible, handlePeopleToggle } = useControl();
    const { t } = useTranslation();

    // WCAG 2.1.1 — Escape closes the dialog from anywhere on the page.
    useEffect(() => {
        const onKeyDown = (e: KeyboardEvent) => {
            if (e.key === 'Escape') onClose();
        };
        window.addEventListener('keydown', onKeyDown);
        return () => window.removeEventListener('keydown', onKeyDown);
    }, [onClose]);

    return (
        <div
            className={`cu-people-panel cu-people-card cu-world-settings-panel${overviewTimeOnly ? ' cu-people-card--overview-time-only' : ''}`}
            role="dialog"
            aria-modal="true"
            aria-labelledby="cu-world-settings-title"
        >
            <div className="cu-weather-inner">
                <div className="cu-weather-container">
                    <div className="cu-world-settings-header">
                        <h2 className="cu-world-settings-title" id="cu-world-settings-title">
                            {t('people.quickSettingsTitle')}
                        </h2>
                        <div className="cu-world-settings-header-actions">
                            <PanelSettingsButton onClick={onOpenSettings} />
                            <PanelCloseButton onClick={onClose} />
                        </div>
                    </div>

                    {!overviewTimeOnly && SHOW_WEATHER_SEASON_PICKER && <WeatherSeasonPicker />}

                    <div className="cu-weather-time-block">
                        <span className="cu-weather-sublabel" id="cu-time-of-day-label">
                            {t('people.timeOfDay')}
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
                                        width={24}
                                        height={24}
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
                                            min={CU_SLIDER_MIN_MINUTES}
                                            max={CU_SLIDER_MAX_MINUTES}
                                            step={60}
                                            value={timeOfDayMinutes === 0 ? CU_SLIDER_MAX_MINUTES : Math.max(CU_SLIDER_MIN_MINUTES, Math.min(CU_SLIDER_MAX_MINUTES, timeOfDayMinutes))}
                                            onChange={(e) => {
                                                const raw = Number(e.target.value);
                                                applyTimeOfDay(raw >= CU_SLIDER_MAX_MINUTES ? 0 : raw);
                                            }}
                                            aria-label={t('people.timeOfDayAria')}
                                            aria-valuemin={CU_SLIDER_MIN_MINUTES}
                                            aria-valuemax={CU_SLIDER_MAX_MINUTES}
                                            aria-valuenow={timeOfDayMinutes}
                                            aria-valuetext={formatTimeOfDayLabelHh(timeOfDayMinutes)}
                                        />
                                    </div>
                                    <img
                                        className="cu-time-slider-end-icon"
                                        src={moonStarsSvg}
                                        alt=""
                                        width={24}
                                        height={24}
                                        draggable={false}
                                        aria-hidden
                                    />
                                </div>
                            </div>
                            <div className="cu-time-slider-ticks" aria-hidden>
                                <span>{t('people.timeTick08')}</span>
                                <span>{t('people.timeTick12')}</span>
                                <span>{t('people.timeTick16')}</span>
                                <span>{t('people.timeTick19')}</span>
                                <span>{t('people.timeTick00')}</span>
                            </div>
                        </div>
                    </div>

                    {!overviewTimeOnly && (
                    <div
                        className="cu-display-crowd-box"
                        role="group"
                        aria-labelledby="cu-display-crowd-label"
                    >
                        <span className="cu-weather-sublabel cu-display-crowd-heading" id="cu-display-crowd-label">
                            {t('settings.displayCrowd')}
                        </span>
                        <div className="cu-display-crowd-toggle-wrap">
                            <span className="cu-display-crowd-state" aria-hidden>
                                {peopleVisible ? t('common.on') : t('common.off')}
                            </span>
                            <button
                                type="button"
                                className={`cu-display-crowd-switch${peopleVisible ? ' cu-display-crowd-switch--on' : ''}`}
                                role="switch"
                                aria-checked={peopleVisible}
                                aria-labelledby="cu-display-crowd-label"
                                onClick={handlePeopleToggle}
                            >
                                <span className="cu-display-crowd-thumb" />
                            </button>
                        </div>
                    </div>
                    )}

                    {!overviewTimeOnly && (
                    <div className="cu-exploring-mode-block">
                        <span className="cu-weather-sublabel" id="cu-exploring-mode-label">
                            {t('people.exploringMode')}
                        </span>
                        <div
                            className="cu-exploring-mode-segment"
                            role="group"
                            aria-labelledby="cu-exploring-mode-label"
                        >
                            <button
                                type="button"
                                className={`cu-exploring-mode-btn ${navmeshMode === 'walking' ? 'cu-exploring-mode-btn--active' : ''}`}
                                aria-pressed={navmeshMode === 'walking'}
                                aria-label={t('people.ariaWalkingMode')}
                                disabled={navmeshBaking}
                                title={navmeshBaking ? t('people.navmeshRebakingHint') : undefined}
                                onClick={() => handleNavmeshModeChange('walking')}
                            >
                                <WalkingModeIcon />
                                <span className="cu-exploring-mode-btn-text">{t('people.exploringModeWalkingLabel')}</span>
                            </button>
                            <button
                                type="button"
                                className={`cu-exploring-mode-btn ${navmeshMode === 'wheelchair' ? 'cu-exploring-mode-btn--active' : ''}`}
                                aria-pressed={navmeshMode === 'wheelchair'}
                                aria-label={t('people.ariaWheelchairMode')}
                                disabled={navmeshBaking}
                                title={navmeshBaking ? t('people.navmeshRebakingHint') : undefined}
                                onClick={() => handleNavmeshModeChange('wheelchair')}
                            >
                                <WheelchairModeIcon />
                                <span className="cu-exploring-mode-btn-text">{t('people.exploringModeWheelchairLabel')}</span>
                            </button>
                        </div>
                    </div>
                    )}
                </div>
            </div>
        </div>
    );
};

export default PeoplePanel;
