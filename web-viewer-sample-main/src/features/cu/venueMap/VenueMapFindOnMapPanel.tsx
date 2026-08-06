import React, { useCallback, useEffect, useId, useState } from 'react';
import { useTranslation } from 'react-i18next';
import funnelUrl from '@icons/restrooms/funnel.svg';
import closeXUrl from '@icons/restrooms/close-x.svg';
import filterTypeUnisexUrl from '@icons/restrooms/filter-type-unisex.svg';
import filterTypeMenUrl from '@icons/restrooms/filter-type-men.svg';
import filterTypeWomenUrl from '@icons/restrooms/filter-type-women.svg';
import filterTypeWheelchairUrl from '@icons/restrooms/filter-type-wheelchair.svg';
import filterTypeBabyChangingUrl from '@icons/restrooms/filter-type-baby-changing.svg';
import quietTrailingUrl from '@icons/quiet-zone/quiet_area.svg';
import caretDownUrl from '@icons/settings/caret_down.svg';
import caretUpUrl from '@icons/settings/caret_up.svg';
import searchBarSearchSvg from '@icons/search-bar/Search.svg';
import { MicButton } from '../../../components/mic/MicButton';
import { useVoiceSearch } from '../hooks/useVoiceSearch';
import { useModalAccessibility } from '../../streaming/hooks/useModalAccessibility';
import { useSheetDismissSwipe } from '../../streaming/hooks/useSheetDismissSwipe';
import '../../streaming/hooks/sheetDismissSwipe.css';
import {
    EMPTY_VENUE_MAP_FIND_FILTER,
    VENUE_MAP_TOILET_FILTER_KEYS,
} from './venueMapFilter';
import type { VenueMapFindFilterState, VenueMapToiletFilterKey } from './venueMapTypes';
import './VenueMapFindOnMapPanel.css';

const TOILET_FILTER_I18N: Record<VenueMapToiletFilterKey, string> = {
    unisex: 'search.toiletFilterUnisex',
    men: 'search.toiletFilterMen',
    accessible: 'search.toiletFilterAccessible',
    women: 'search.toiletFilterWomen',
    baby: 'search.toiletFilterBaby',
};

const TOILET_FILTER_ICON: Record<VenueMapToiletFilterKey, string> = {
    unisex: filterTypeUnisexUrl,
    men: filterTypeMenUrl,
    women: filterTypeWomenUrl,
    accessible: filterTypeWheelchairUrl,
    baby: filterTypeBabyChangingUrl,
};

const ClearFilterIcon: React.FC = () => (
    <svg
        className="vm-find-clear-icon"
        width="20"
        height="20"
        viewBox="0 0 20 20"
        fill="none"
        xmlns="http://www.w3.org/2000/svg"
        aria-hidden
    >
        <path
            d="M4.5 7.5A5.5 5.5 0 0 1 15.5 7.5M15.5 7.5V4M15.5 7.5H12M15.5 12.5A5.5 5.5 0 0 1 4.5 12.5M4.5 12.5V16M4.5 12.5H8"
            stroke="currentColor"
            strokeWidth="1.75"
            strokeLinecap="round"
            strokeLinejoin="round"
        />
    </svg>
);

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
                            <img src={funnelUrl} alt="" width={20} height={20} aria-hidden />
                            <h2 id={titleId} className="vm-find-title">
                                {t('venueMap.findOnMap')}
                            </h2>
                        </div>
                        <button
                            type="button"
                            className="vm-find-close"
                            onClick={requestClose}
                            aria-label={t('venueMap.findOnMapClose')}
                        >
                            <img src={closeXUrl} alt="" width={23} height={23} />
                        </button>
                    </div>
                </div>

                <div className="vm-find-body">
                    <ul className="vm-find-category-list">
                        <li
                            className={`vm-find-category${toiletsChecked ? ' vm-find-category--selected' : ''}`}
                        >
                            <div className="vm-find-category-row">
                                <label className="vm-find-category-label">
                                    <input
                                        type="checkbox"
                                        className="vm-find-check"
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
                                        return (
                                            <li
                                                key={key}
                                                className={`vm-find-subtype${checked ? ' vm-find-subtype--selected' : ''}`}
                                            >
                                                <label className="vm-find-subtype-label">
                                                    <input
                                                        type="checkbox"
                                                        className="vm-find-check"
                                                        checked={checked}
                                                        onChange={() => toggleToiletType(key)}
                                                    />
                                                    <span>{t(TOILET_FILTER_I18N[key])}</span>
                                                    <img
                                                        src={TOILET_FILTER_ICON[key]}
                                                        alt=""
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
                                    <input
                                        type="checkbox"
                                        className="vm-find-check"
                                        checked={filter.quietAreas}
                                        onChange={() => setFilter({ quietAreas: !filter.quietAreas })}
                                    />
                                    <span>{t('venueMap.categoryQuietAreas')}</span>
                                </label>
                                <span className="vm-find-trailing" aria-hidden>
                                    <img
                                        src={quietTrailingUrl}
                                        alt=""
                                        className="vm-find-trailing-icon"
                                        width={22}
                                        height={24}
                                    />
                                </span>
                            </div>
                        </li>
                    </ul>

                    <button type="button" className="vm-find-clear" onClick={clearFilter}>
                        <ClearFilterIcon />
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
                            <img
                                src={searchBarSearchSvg}
                                alt=""
                                width={20}
                                height={20}
                                draggable={false}
                                aria-hidden
                            />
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
