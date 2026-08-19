import React, { useCallback, useEffect, useId, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { FigmaCheckbox } from '../../../components/FigmaCheckbox';
import { BackReverseIcon, FunnelIcon, caretDownUrl, caretUpUrl, type FigmaIconProps } from '@icons/FigmaIcons';
import PanelCloseButton from '../controls/PanelCloseButton';
import { MainViewSearchIcon } from '../controls/main-icons/MainViewIcons';
import {
    VenueMapFilterAccessibleIcon,
    VenueMapFilterChangingTableIcon,
    VenueMapFilterEmergencyExitIcon,
    VenueMapFilterKioskIcon,
    VenueMapFilterFemaleIcon,
    VenueMapFilterMaleIcon,
    VenueMapFilterQuietAreaIcon,
    VenueMapFilterTicketOfficeIcon,
    VenueMapFilterUnisexIcon,
} from './VenueMapIcons';
import { MicButton } from '../../../components/mic/MicButton';
import { useVoiceSearch } from '../hooks/useVoiceSearch';
import { useModalAccessibility } from '../../streaming/hooks/useModalAccessibility';
import { useSheetDismissSwipe } from '../../streaming/hooks/useSheetDismissSwipe';
import '../../streaming/hooks/sheetDismissSwipe.css';
import {
    EMPTY_VENUE_MAP_FIND_FILTER,
    VENUE_MAP_ENTRANCE_EXIT_FILTER_KEYS,
    VENUE_MAP_FOOD_DRINKS_FILTER_KEYS,
    VENUE_MAP_TOILET_FILTER_KEYS,
} from './venueMapFilter';
import type {
    VenueMapEntranceExitFilterKey,
    VenueMapFindFilterState,
    VenueMapFoodDrinksFilterKey,
    VenueMapToiletFilterKey,
} from './venueMapTypes';
import './VenueMapFindOnMapPanel.css';

const TOILET_FILTER_I18N: Record<VenueMapToiletFilterKey, string> = {
    unisex: 'search.toiletFilterUnisex',
    men: 'search.toiletFilterMen',
    accessible: 'search.toiletFilterAccessible',
    women: 'search.toiletFilterWomen',
    baby: 'search.toiletFilterBaby',
};

const TOILET_FILTER_ICON: Record<VenueMapToiletFilterKey, React.FC<FigmaIconProps>> = {
    unisex: VenueMapFilterUnisexIcon,
    men: VenueMapFilterMaleIcon,
    women: VenueMapFilterFemaleIcon,
    accessible: VenueMapFilterAccessibleIcon,
    baby: VenueMapFilterChangingTableIcon,
};

const ENTRANCE_EXIT_FILTER_I18N: Record<VenueMapEntranceExitFilterKey, string> = {
    emergencyExit: 'venueMap.filterEmergencyExits',
};

const ENTRANCE_EXIT_FILTER_ICON: Record<VenueMapEntranceExitFilterKey, React.FC<FigmaIconProps>> = {
    emergencyExit: VenueMapFilterEmergencyExitIcon,
};

const FOOD_DRINKS_FILTER_I18N: Record<VenueMapFoodDrinksFilterKey, string> = {
    kiosk: 'search.poiNameKiosk',
};

const FOOD_DRINKS_FILTER_ICON: Record<VenueMapFoodDrinksFilterKey, React.FC<FigmaIconProps>> = {
    kiosk: VenueMapFilterKioskIcon,
};

interface VenueMapFindOnMapPanelProps {
    filter: VenueMapFindFilterState;
    onFilterChange: (next: VenueMapFindFilterState) => void;
    onClose: () => void;
}

const VenueMapFindOnMapPanel: React.FC<VenueMapFindOnMapPanelProps> = ({
    filter,
    onFilterChange,
    onClose,
}) => {
    const { t } = useTranslation();
    const titleId = useId();
    const [toiletsExpanded, setToiletsExpanded] = useState(true);
    const [entranceExitsExpanded, setEntranceExitsExpanded] = useState(true);
    const [foodDrinksExpanded, setFoodDrinksExpanded] = useState(true);
    const [searchText, setSearchText] = useState('');

    const {
        sheetRef,
        sheetStyle,
        sheetExiting,
        requestClose,
        onSheetAnimationEnd,
        dragBind,
    } = useSheetDismissSwipe({ onClose, enabled: true });

    useModalAccessibility(sheetRef, { enabled: !sheetExiting });

    const voiceSearch = useVoiceSearch(setSearchText);
    const micListeningLabel = voiceSearch.isListening
        ? t('controls.voiceSearchListening')
        : t('controls.voiceSearchHold');

    useEffect(() => {
        const onKey = (e: KeyboardEvent) => {
            if (e.key !== 'Escape') return;
            requestClose();
            e.stopPropagation();
        };
        window.addEventListener('keydown', onKey);
        return () => window.removeEventListener('keydown', onKey);
    }, [requestClose]);

    const setFilter = useCallback(
        (patch: Partial<VenueMapFindFilterState>) => {
            onFilterChange({ ...filter, ...patch });
        },
        [filter, onFilterChange],
    );

    const toiletsChecked = filter.toilets || filter.toiletTypes.length > 0;
    const entranceExitsChecked = filter.entranceExits || filter.entranceExitTypes.length > 0;
    const foodDrinksChecked = filter.foodDrinks || filter.foodDrinksTypes.length > 0;

    const toggleToiletsParent = () => {
        if (toiletsChecked) {
            setFilter({ toilets: false, toiletTypes: [] });
        } else {
            setFilter({ toilets: true, toiletTypes: [] });
        }
    };

    const toggleToiletType = (key: VenueMapToiletFilterKey) => {
        const has = filter.toiletTypes.includes(key);
        const nextTypes = has
            ? filter.toiletTypes.filter((k) => k !== key)
            : [...filter.toiletTypes, key];
        setFilter({
            toiletTypes: nextTypes,
            toilets: nextTypes.length > 0 ? true : filter.toilets,
        });
    };

    const toggleEntranceExitsParent = () => {
        if (entranceExitsChecked) {
            setFilter({ entranceExits: false, entranceExitTypes: [] });
        } else {
            setFilter({ entranceExits: true, entranceExitTypes: [] });
        }
    };

    const toggleEntranceExitType = (key: VenueMapEntranceExitFilterKey) => {
        const has = filter.entranceExitTypes.includes(key);
        const nextTypes = has
            ? filter.entranceExitTypes.filter((k) => k !== key)
            : [...filter.entranceExitTypes, key];
        setFilter({
            entranceExitTypes: nextTypes,
            entranceExits: nextTypes.length > 0 ? true : filter.entranceExits,
        });
    };

    const toggleFoodDrinksParent = () => {
        if (foodDrinksChecked) {
            setFilter({ foodDrinks: false, foodDrinksTypes: [] });
        } else {
            setFilter({ foodDrinks: true, foodDrinksTypes: [] });
        }
    };

    const toggleFoodDrinksType = (key: VenueMapFoodDrinksFilterKey) => {
        const has = filter.foodDrinksTypes.includes(key);
        const nextTypes = has
            ? filter.foodDrinksTypes.filter((k) => k !== key)
            : [...filter.foodDrinksTypes, key];
        setFilter({
            foodDrinksTypes: nextTypes,
            foodDrinks: nextTypes.length > 0 ? true : filter.foodDrinks,
        });
    };

    const clearFilter = () => {
        onFilterChange({ ...EMPTY_VENUE_MAP_FIND_FILTER });
        setSearchText('');
    };

    return (
        <div className="vm-find-host" onClick={(e) => e.stopPropagation()}>
            <button
                type="button"
                className="vm-find-backdrop"
                aria-label={t('venueMap.findOnMapClose')}
                onClick={requestClose}
            />
            <div
                ref={sheetRef}
                className={`vm-find-sheet${sheetExiting ? ' cu-sheet-dismiss-swipe--exiting' : ''}`}
                role="dialog"
                aria-modal="true"
                aria-labelledby={titleId}
                style={sheetStyle}
                onAnimationEnd={onSheetAnimationEnd}
            >
                <div className="cu-sheet-dismiss-drag vm-find-drag-chrome" {...dragBind}>
                    <div className="vm-find-handle" aria-hidden />
                    <div className="vm-find-header">
                        <div className="vm-find-title-row">
                            <FunnelIcon className="vm-find-funnel-icon" width={20} height={20} aria-hidden />
                            <h2 id={titleId} className="vm-find-title">
                                {t('venueMap.findOnMap')}
                            </h2>
                        </div>
                        <PanelCloseButton
                            onClick={requestClose}
                            ariaLabel={t('venueMap.findOnMapClose')}
                        />
                    </div>
                </div>

                <div className="vm-find-body">
                    <ul className="vm-find-category-list">
                        <li
                            className={`vm-find-category${toiletsChecked ? ' vm-find-category--selected' : ''}`}
                        >
                            <div className="vm-find-category-row">
                                <label className="vm-find-category-label">
                                    <FigmaCheckbox
                                        size="compact"
                                        checked={toiletsChecked}
                                        onChange={toggleToiletsParent}
                                    />
                                    <span>{t('venueMap.categoryToilets')}</span>
                                </label>
                                <button
                                    type="button"
                                    className="vm-find-expand"
                                    aria-expanded={toiletsExpanded}
                                    aria-label={t('venueMap.expandToilets')}
                                    onClick={() => setToiletsExpanded((v) => !v)}
                                >
                                    <img
                                        src={toiletsExpanded ? caretUpUrl : caretDownUrl}
                                        alt=""
                                        width={16}
                                        height={12}
                                        aria-hidden
                                    />
                                </button>
                            </div>
                            {toiletsExpanded && (
                                <ul className="vm-find-subtype-list">
                                    {VENUE_MAP_TOILET_FILTER_KEYS.map((key) => {
                                        const checked = filter.toiletTypes.includes(key);
                                        const FilterIcon = TOILET_FILTER_ICON[key];
                                        return (
                                            <li
                                                key={key}
                                                className={`vm-find-subtype${checked ? ' vm-find-subtype--selected' : ''}`}
                                            >
                                                <label className="vm-find-subtype-label">
                                                    <FigmaCheckbox
                                                        size="compact"
                                                        checked={checked}
                                                        onChange={() => toggleToiletType(key)}
                                                    />
                                                    <span className="vm-find-subtype-text">{t(TOILET_FILTER_I18N[key])}</span>
                                                    <FilterIcon
                                                        className="vm-find-subtype-icon"
                                                        width={24}
                                                        height={24}
                                                        aria-hidden
                                                    />
                                                </label>
                                            </li>
                                        );
                                    })}
                                </ul>
                            )}
                        </li>

                        <li
                            className={`vm-find-category${entranceExitsChecked ? ' vm-find-category--selected' : ''}`}
                        >
                            <div className="vm-find-category-row">
                                <label className="vm-find-category-label">
                                    <FigmaCheckbox
                                        size="compact"
                                        checked={entranceExitsChecked}
                                        onChange={toggleEntranceExitsParent}
                                    />
                                    <span>{t('venueMap.categoryEntranceExits')}</span>
                                </label>
                                <button
                                    type="button"
                                    className="vm-find-expand"
                                    aria-expanded={entranceExitsExpanded}
                                    aria-label={t('venueMap.expandEntranceExits')}
                                    onClick={() => setEntranceExitsExpanded((v) => !v)}
                                >
                                    <img
                                        src={entranceExitsExpanded ? caretUpUrl : caretDownUrl}
                                        alt=""
                                        width={16}
                                        height={12}
                                        aria-hidden
                                    />
                                </button>
                            </div>
                            {entranceExitsExpanded && (
                                <ul className="vm-find-subtype-list">
                                    {VENUE_MAP_ENTRANCE_EXIT_FILTER_KEYS.map((key) => {
                                        const checked = filter.entranceExitTypes.includes(key);
                                        const FilterIcon = ENTRANCE_EXIT_FILTER_ICON[key];
                                        return (
                                            <li
                                                key={key}
                                                className={`vm-find-subtype${checked ? ' vm-find-subtype--selected' : ''}`}
                                            >
                                                <label className="vm-find-subtype-label">
                                                    <FigmaCheckbox
                                                        size="compact"
                                                        checked={checked}
                                                        onChange={() => toggleEntranceExitType(key)}
                                                    />
                                                    <span className="vm-find-subtype-text">
                                                        {t(ENTRANCE_EXIT_FILTER_I18N[key])}
                                                    </span>
                                                    <FilterIcon
                                                        className="vm-find-subtype-icon"
                                                        width={24}
                                                        height={24}
                                                        aria-hidden
                                                    />
                                                </label>
                                            </li>
                                        );
                                    })}
                                </ul>
                            )}
                        </li>

                        <li
                            className={`vm-find-category${foodDrinksChecked ? ' vm-find-category--selected' : ''}`}
                        >
                            <div className="vm-find-category-row">
                                <label className="vm-find-category-label">
                                    <FigmaCheckbox
                                        size="compact"
                                        checked={foodDrinksChecked}
                                        onChange={toggleFoodDrinksParent}
                                    />
                                    <span>{t('venueMap.categoryFoodDrinks')}</span>
                                </label>
                                <button
                                    type="button"
                                    className="vm-find-expand"
                                    aria-expanded={foodDrinksExpanded}
                                    aria-label={t('venueMap.expandFoodDrinks')}
                                    onClick={() => setFoodDrinksExpanded((v) => !v)}
                                >
                                    <img
                                        src={foodDrinksExpanded ? caretUpUrl : caretDownUrl}
                                        alt=""
                                        width={16}
                                        height={12}
                                        aria-hidden
                                    />
                                </button>
                            </div>
                            {foodDrinksExpanded && (
                                <ul className="vm-find-subtype-list">
                                    {VENUE_MAP_FOOD_DRINKS_FILTER_KEYS.map((key) => {
                                        const checked = filter.foodDrinksTypes.includes(key);
                                        const FilterIcon = FOOD_DRINKS_FILTER_ICON[key];
                                        return (
                                            <li
                                                key={key}
                                                className={`vm-find-subtype${checked ? ' vm-find-subtype--selected' : ''}`}
                                            >
                                                <label className="vm-find-subtype-label">
                                                    <FigmaCheckbox
                                                        size="compact"
                                                        checked={checked}
                                                        onChange={() => toggleFoodDrinksType(key)}
                                                    />
                                                    <span className="vm-find-subtype-text">
                                                        {t(FOOD_DRINKS_FILTER_I18N[key])}
                                                    </span>
                                                    <FilterIcon
                                                        className="vm-find-subtype-icon"
                                                        width={24}
                                                        height={24}
                                                        aria-hidden
                                                    />
                                                </label>
                                            </li>
                                        );
                                    })}
                                </ul>
                            )}
                        </li>

                        <li
                            className={`vm-find-category${filter.quietAreas ? ' vm-find-category--selected' : ''}`}
                        >
                            <div className="vm-find-category-row">
                                <label className="vm-find-category-label">
                                    <FigmaCheckbox
                                        size="compact"
                                        checked={filter.quietAreas}
                                        onChange={() => setFilter({ quietAreas: !filter.quietAreas })}
                                    />
                                    <span>{t('venueMap.categoryQuietAreas')}</span>
                                </label>
                                <span className="vm-find-trailing" aria-hidden>
                                    <VenueMapFilterQuietAreaIcon
                                        className="vm-find-trailing-icon"
                                        width={22}
                                        height={24}
                                    />
                                </span>
                            </div>
                        </li>

                        <li
                            className={`vm-find-category${filter.ticketOffice ? ' vm-find-category--selected' : ''}`}
                        >
                            <div className="vm-find-category-row">
                                <label className="vm-find-category-label">
                                    <FigmaCheckbox
                                        size="compact"
                                        checked={filter.ticketOffice}
                                        onChange={() => setFilter({ ticketOffice: !filter.ticketOffice })}
                                    />
                                    <span>{t('venueMap.categoryTicketOffice')}</span>
                                </label>
                                <span className="vm-find-trailing" aria-hidden>
                                    <VenueMapFilterTicketOfficeIcon
                                        className="vm-find-trailing-icon"
                                        width={24}
                                        height={24}
                                    />
                                </span>
                            </div>
                        </li>
                    </ul>

                    <button type="button" className="cu-filter-clear-btn" onClick={clearFilter}>
                        <BackReverseIcon className="cu-filter-clear-btn__icon" width={20} height={20} fit="contain" aria-hidden />
                        <span>{t('venueMap.clearFilter')}</span>
                    </button>
                </div>

                <div className="vm-find-search-dock">
                    <div className="vm-find-search-shell">
                        <form
                            className="vm-find-search-field"
                            role="search"
                            onSubmit={(e) => e.preventDefault()}
                        >
                            <MainViewSearchIcon className="vm-find-search-icon" width={20} height={20} aria-hidden />
                            <input
                                type="search"
                                className="vm-find-search-input"
                                placeholder={t('venueMap.searchAmenityPlaceholder')}
                                aria-label={t('venueMap.searchAmenityPlaceholder')}
                                autoComplete="off"
                                value={searchText}
                                onChange={(e) => setSearchText(e.target.value)}
                            />
                        </form>
                        <MicButton
                            className="vm-find-search-mic"
                            title={micListeningLabel}
                            aria-label={micListeningLabel}
                            pressed={voiceSearch.isListening}
                            onPointerDown={(e) => {
                                if (e.pointerType === '') return;
                                e.preventDefault();
                                voiceSearch.start();
                            }}
                            onPointerUp={(e) => {
                                if (e.pointerType === '') return;
                                e.preventDefault();
                                voiceSearch.stop();
                            }}
                            onPointerCancel={(e) => {
                                e.preventDefault();
                                voiceSearch.stop();
                            }}
                            onClick={(e) => {
                                e.preventDefault();
                                if (e.detail === 0) voiceSearch.toggle();
                            }}
                        />
                    </div>
                </div>
            </div>
        </div>
    );
};

export default VenueMapFindOnMapPanel;
