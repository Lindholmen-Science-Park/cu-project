import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import type { PoiResult } from '../types';
import { useNavigation, useAppUI } from '../contexts';
import closeXUrl from './restroom-icons/close-x.svg';
import filterBarCloseUrl from './restroom-icons/filter-bar-close.svg';
import filterTypeUnisexUrl from './restroom-icons/filter-type-unisex.svg';
import filterTypeMenUrl from './restroom-icons/filter-type-men.svg';
import filterTypeWomenUrl from './restroom-icons/filter-type-women.svg';
import filterTypeWheelchairUrl from './restroom-icons/filter-type-wheelchair.svg';
import filterTypeBabyChangingUrl from './restroom-icons/filter-type-baby-changing.svg';
import toiletsPublicUrl from './restroom-icons/toilets-public.svg';
import wheelchairGlyphUrl from './restroom-icons/wheelchair-glyph.svg';
import mapPinUrl from './restroom-icons/map-pin.svg';
import clockUrl from './restroom-icons/clock.svg';
import sheetSignpostUrl from './restroom-icons/sheet-signpost.svg';
import sheetFeeUrl from './restroom-icons/sheet-fee.svg';
import sheetWheelchairDetailUrl from './restroom-icons/sheet-wheelchair-detail.svg';
import sheetSprayUrl from './restroom-icons/sheet-spray.svg';
import funnelUrl from './restroom-icons/funnel.svg';
import './RestroomWidget.css';

function isAccessiblePoi(poiRef: string): boolean {
    const name = typeof poiRef === 'string' ? poiRef.replace(/^.*\//, '') : '';
    return name.startsWith('toilet_accessible_');
}

function cardGlyphUrl(wheelchairTabActive: boolean, poiRef: string): string {
    if (wheelchairTabActive || isAccessiblePoi(poiRef)) return wheelchairGlyphUrl;
    return toiletsPublicUrl;
}

/** Order matches design: Unisex, Men, Accessible, Women, Changing */
const RESTROOM_FILTER_KEYS = ['unisex', 'men', 'accessible', 'women', 'baby'] as const;
type RestroomFilterKey = (typeof RESTROOM_FILTER_KEYS)[number];

const RESTROOM_FILTER_I18N: Record<RestroomFilterKey, string> = {
    unisex: 'search.toiletFilterUnisex',
    men: 'search.toiletFilterMen',
    accessible: 'search.toiletFilterAccessible',
    women: 'search.toiletFilterWomen',
    baby: 'search.toiletFilterBaby',
};

const RESTROOM_FILTER_TYPE_ICON_SRC: Record<RestroomFilterKey, string> = {
    unisex: filterTypeUnisexUrl,
    men: filterTypeMenUrl,
    women: filterTypeWomenUrl,
    accessible: filterTypeWheelchairUrl,
    baby: filterTypeBabyChangingUrl,
};

function poiMatchesRestroomFilter(poiRef: string | number[], key: RestroomFilterKey): boolean {
    if (typeof poiRef !== 'string') return false;
    const name = poiRef.replace(/^.*\//, '');
    switch (key) {
        case 'unisex':
            return name.startsWith('toilet_unisex_');
        case 'accessible':
            return name.startsWith('toilet_accessible_');
        case 'men':
            return name.startsWith('toilet_men_');
        case 'women':
            return name.startsWith('toilet_women_');
        case 'baby':
            return name.startsWith('toilet_baby_');
        default:
            return false;
    }
}

function RestroomFilterTypeIcon({ filterKey }: { filterKey: RestroomFilterKey }) {
    const cls = 'cu-restroom-widget__filter-type-icon';
    const src = RESTROOM_FILTER_TYPE_ICON_SRC[filterKey];
    return <img src={src} alt="" className={cls} width={24} height={24} />;
}

function formatDistanceMeters(d: number): string {
    if (!Number.isFinite(d)) return '\u2014';
    if (d >= 1000) return `${(d / 1000).toFixed(1).replace('.', ',')} km`;
    return `${Math.round(d)} m`;
}

const RestroomWidget: React.FC = () => {
    const nav = useNavigation();
    const appUI = useAppUI();
    const { t } = useTranslation();

    const {
        restroomResults: results,
        activeRestroomRouteId: activeRouteId,
        movingToRestroomId: movingToId,
        restroomTrackingScreen,
        enterRestroomTrackingScreen,
        handleRestroomWidgetClose: onClose,
        handleRestroomClick: onItemClick,
        handleRestroomMoveStart: onMoveStart,
        handleRestroomMoveStop: onMoveStop,
        handlePoiTeleport: onTeleport,
        handleRestroomFilterChange: onFilterChange,
    } = nav;
    const [activeFilterKeys, setActiveFilterKeys] = useState<RestroomFilterKey[]>([]);
    const [filterPanelOpen, setFilterPanelOpen] = useState(false);
    const restroomWidgetWasOpenRef = useRef(false);

    const tabIsWheelchair = activeFilterKeys.length === 1 && activeFilterKeys[0] === 'accessible';

    const [emptyResolved, setEmptyResolved] = useState(false);
    useEffect(() => {
        if (results.length > 0) {
            setEmptyResolved(false);
            return;
        }
        const id = window.setTimeout(() => setEmptyResolved(true), 5000);
        return () => window.clearTimeout(id);
    }, [results.length]);

    useEffect(() => {
        if (nav.restroomWidgetOpen && !restroomWidgetWasOpenRef.current) {
            setActiveFilterKeys([]);
            setFilterPanelOpen(false);
        }
        restroomWidgetWasOpenRef.current = nav.restroomWidgetOpen;
    }, [nav.restroomWidgetOpen]);

    useEffect(() => {
        if (!nav.restroomWidgetOpen) return;
        const onlyAccessible = activeFilterKeys.length === 1 && activeFilterKeys[0] === 'accessible';
        if (onlyAccessible) {
            onFilterChange(['accessible']);
        } else {
            onFilterChange([]);
        }
        // Do not list onFilterChange: it is useCallback([..., activeRestroomRouteId]) and would re-run this
        // effect after every toilet card selection, calling onFilterChange([]) and clearing the active route.
    }, [activeFilterKeys, nav.restroomWidgetOpen]);

    useEffect(() => {
        if (!filterPanelOpen) return;
        const onKey = (e: KeyboardEvent) => {
            if (e.key === 'Escape') setFilterPanelOpen(false);
        };
        window.addEventListener('keydown', onKey);
        return () => window.removeEventListener('keydown', onKey);
    }, [filterPanelOpen]);

    const sortedResults = useMemo(() => {
        const copy = [...results];
        copy.sort((a, b) => {
            const da = a.success ? (a.distanceMetersActual ?? a.distanceMetersBase) : Number.POSITIVE_INFINITY;
            const db = b.success ? (b.distanceMetersActual ?? b.distanceMetersBase) : Number.POSITIVE_INFINITY;
            return da - db;
        });
        return copy;
    }, [results]);

    const displayResults = useMemo(() => {
        const onlyAccessible = activeFilterKeys.length === 1 && activeFilterKeys[0] === 'accessible';
        if (onlyAccessible || activeFilterKeys.length === 0) {
            return sortedResults;
        }
        return sortedResults.filter((r) => {
            const p = r.poiRef;
            return activeFilterKeys.some((k) => poiMatchesRestroomFilter(p, k));
        });
    }, [sortedResults, activeFilterKeys]);

    const toggleFilterKey = useCallback((key: RestroomFilterKey) => {
        setActiveFilterKeys((prev) => (prev.includes(key) ? prev.filter((k) => k !== key) : [...prev, key]));
    }, []);

    const selectAllFilters = useCallback(() => {
        setActiveFilterKeys([...RESTROOM_FILTER_KEYS]);
    }, []);

    const resetFilters = useCallback(() => {
        setActiveFilterKeys([]);
    }, []);

    const itemKey = (r: PoiResult, i: number) => {
        const primPath = typeof r.poiRef === 'string' ? r.poiRef : '';
        return (r.poiId || primPath || `poi_${i}`) as string;
    };

    const isMoving = !!movingToId;

    const activePrimPath = useMemo(() => {
        if (!activeRouteId) return '';
        for (let i = 0; i < displayResults.length; i++) {
            const r = displayResults[i];
            const primPath = typeof r.poiRef === 'string' ? r.poiRef : '';
            const key = r.poiId || primPath || `poi_${i}`;
            if (key === activeRouteId) return primPath;
        }
        return '';
    }, [activeRouteId, displayResults]);

    const activeListIndex = useMemo(() => {
        if (!activeRouteId) return -1;
        for (let i = 0; i < displayResults.length; i++) {
            const r = displayResults[i];
            const primPath = typeof r.poiRef === 'string' ? r.poiRef : '';
            const key = (r.poiId || primPath || `poi_${i}`) as string;
            if (key === activeRouteId) return i;
        }
        return -1;
    }, [activeRouteId, displayResults]);

    const sheetTitle =
        activeListIndex >= 0 ? t('search.toiletSection', { n: activeListIndex + 1 }) : t('search.findToilet');

    const dismissSheet = useCallback(() => {
        if (activePrimPath && activeRouteId) onItemClick(activePrimPath, activeRouteId);
    }, [activePrimPath, activeRouteId, onItemClick]);

    const showSkeleton = sortedResults.length === 0 && !emptyResolved;
    const skeletonGlyph = tabIsWheelchair ? wheelchairGlyphUrl : toiletsPublicUrl;
    const filterNoMatch =
        !showSkeleton && sortedResults.length > 0 && displayResults.length === 0 && activeFilterKeys.length > 0;

    const filterSummaryText = useMemo(
        () => activeFilterKeys.map((k) => t(RESTROOM_FILTER_I18N[k])).join(', '),
        [activeFilterKeys, t],
    );

    const filterAnchorRef = useRef<HTMLDivElement>(null);

    useEffect(() => {
        if (!filterPanelOpen) return;
        const onDoc = (e: MouseEvent) => {
            if (filterAnchorRef.current && !filterAnchorRef.current.contains(e.target as Node)) {
                setFilterPanelOpen(false);
            }
        };
        document.addEventListener('mousedown', onDoc);
        return () => document.removeEventListener('mousedown', onDoc);
    }, [filterPanelOpen]);

    if (appUI.seatArrivalCelebrationVisible) return null;
    if (!nav.restroomWidgetOpen) return null;
    if (restroomTrackingScreen) return null;

    return (
        <div
            className={`cu-restroom-widget${activeRouteId ? ' cu-restroom-widget--sheet-open' : ''}`}
            role="dialog"
            aria-modal="true"
            aria-labelledby="cu-restroom-widget-title"
        >
            <header className="cu-restroom-widget__header">
                <h1 id="cu-restroom-widget-title" className="cu-restroom-widget__title">
                    {t('search.findToilet')}
                </h1>
                <button type="button" className="cu-restroom-widget__close" onClick={onClose} aria-label={t('people.closePanel')}>
                    <img src={closeXUrl} alt="" className="cu-restroom-widget__close-img" width={23} height={23} />
                </button>
            </header>

            <div className="cu-restroom-widget__filter-slot">
                <div
                    ref={filterAnchorRef}
                    className={`cu-restroom-widget__filter-wrap${filterPanelOpen ? ' cu-restroom-widget__filter-wrap--open' : ''}`}
                >
                    <button
                        type="button"
                        id="cu-restroom-filter-trigger"
                        className="cu-restroom-widget__filter-bar"
                        aria-expanded={filterPanelOpen}
                        aria-haspopup="dialog"
                        aria-controls="cu-restroom-filter-popover"
                        onClick={() => setFilterPanelOpen((o) => !o)}
                    >
                        <span className="cu-restroom-widget__filter-bar-main">
                            <span
                                id={filterPanelOpen ? 'cu-restroom-filter-popover-title' : undefined}
                                className={`cu-restroom-widget__filter-bar-text${
                                    filterPanelOpen || activeFilterKeys.length === 0
                                        ? ' cu-restroom-widget__filter-bar-text--title'
                                        : ''
                                }`}
                            >
                                {filterPanelOpen || activeFilterKeys.length === 0
                                    ? t('search.toiletFilterBy')
                                    : filterSummaryText}
                            </span>
                        </span>
                        <span className="cu-restroom-widget__filter-bar-trail">
                            {filterPanelOpen ? (
                                <img
                                    src={filterBarCloseUrl}
                                    alt=""
                                    className="cu-restroom-widget__filter-bar-icon cu-restroom-widget__filter-bar-icon--close"
                                    width={23}
                                    height={23}
                                />
                            ) : (
                                <img src={funnelUrl} alt="" className="cu-restroom-widget__filter-bar-icon" width={24} height={24} />
                            )}
                        </span>
                    </button>
                    {filterPanelOpen ? (
                        <div
                            id="cu-restroom-filter-popover"
                            className="cu-restroom-widget__filter-popover"
                            role="dialog"
                            aria-modal="false"
                            aria-labelledby="cu-restroom-filter-popover-title"
                        >
                            <ul className="cu-restroom-widget__filter-row-list">
                                {RESTROOM_FILTER_KEYS.map((key) => {
                                    const checked = activeFilterKeys.includes(key);
                                    return (
                                        <li
                                            key={key}
                                            className={`cu-restroom-widget__filter-row-item${checked ? ' cu-restroom-widget__filter-row-item--checked' : ''}`}
                                        >
                                            <label className="cu-restroom-widget__filter-row">
                                                <input
                                                    type="checkbox"
                                                    className="cu-restroom-widget__filter-check"
                                                    checked={checked}
                                                    onChange={() => toggleFilterKey(key)}
                                                />
                                                <span className="cu-restroom-widget__filter-row-label">{t(RESTROOM_FILTER_I18N[key])}</span>
                                                <span className="cu-restroom-widget__filter-row-icon" aria-hidden>
                                                    <RestroomFilterTypeIcon filterKey={key} />
                                                </span>
                                            </label>
                                        </li>
                                    );
                                })}
                            </ul>
                            <div className="cu-restroom-widget__filter-popover-actions">
                                <button type="button" className="cu-restroom-widget__filter-footer-btn" onClick={selectAllFilters}>
                                    {t('search.toiletFilterSelectAll')}
                                </button>
                                <button type="button" className="cu-restroom-widget__filter-footer-btn" onClick={resetFilters}>
                                    {t('search.toiletFilterReset')}
                                </button>
                            </div>
                        </div>
                    ) : null}
                </div>
            </div>

            <div className="cu-restroom-widget__scroll">
                {showSkeleton && (
                    <p className="cu-restroom-widget__status" aria-live="polite">
                        {t('search.toiletFinding')}
                    </p>
                )}

                {filterNoMatch ? (
                    <p className="cu-restroom-widget__empty">{t('search.toiletFilterNoMatch')}</p>
                ) : sortedResults.length === 0 && emptyResolved ? (
                    <p className="cu-restroom-widget__empty">{t('search.toiletEmpty')}</p>
                ) : showSkeleton ? (
                    <ul className="cu-restroom-widget__list">
                        {[0, 1, 2].map((i) => (
                            <li key={`skel-${i}`}>
                                <div className="cu-restroom-card cu-restroom-card--skeleton" aria-hidden>
                                    <div className="cu-restroom-card__icon-wrap">
                                        <div className="cu-restroom-card__icon-circle">
                                            <img src={skeletonGlyph} alt="" width={32} height={32} />
                                        </div>
                                    </div>
                                    <div className="cu-restroom-card__body">
                                        <div className="cu-restroom-card__title">{t('search.toiletSection', { n: i + 1 })}</div>
                                        <div className="cu-restroom-card__meta">
                                            <span className="cu-restroom-card__meta-item">
                                                <img src={mapPinUrl} alt="" className="cu-restroom-card__meta-icon" width={16} height={16} />
                                                {'\u2014'}
                                            </span>
                                            <span className="cu-restroom-card__dot" />
                                            <span className="cu-restroom-card__meta-item">
                                                <img src={clockUrl} alt="" className="cu-restroom-card__meta-icon" width={16} height={16} />
                                                {'\u2014'}
                                            </span>
                                        </div>
                                    </div>
                                </div>
                            </li>
                        ))}
                    </ul>
                ) : (
                    <ul className="cu-restroom-widget__list">
                        {displayResults.map((r, i) => {
                            const primPath = typeof r.poiRef === 'string' ? r.poiRef : '';
                            const key = itemKey(r, i);
                            const isActive = activeRouteId === key;
                            const dist = r.distanceMetersActual ?? r.distanceMetersBase;
                            const sec = r.estimatedTimeSecondsActual ?? r.estimatedTimeSecondsBase;
                            const minWalk = Math.max(1, Math.round(sec / 60));
                            const glyphSrc = cardGlyphUrl(tabIsWheelchair, primPath);
                            return (
                                <li key={key}>
                                    <button
                                        type="button"
                                        className={`cu-restroom-card${isActive ? ' cu-restroom-card--active' : ''}`}
                                        disabled={!r.success || !primPath}
                                        onClick={() => {
                                            if (r.success && primPath) onItemClick(primPath, key);
                                        }}
                                    >
                                        <div className="cu-restroom-card__icon-wrap">
                                            <div className="cu-restroom-card__icon-circle">
                                                <img src={glyphSrc} alt="" width={32} height={32} />
                                            </div>
                                        </div>
                                        <div className="cu-restroom-card__body">
                                            <div className="cu-restroom-card__title">{t('search.toiletSection', { n: i + 1 })}</div>
                                            {r.success ? (
                                                <div className="cu-restroom-card__meta">
                                                    <span className="cu-restroom-card__meta-item">
                                                        <img src={mapPinUrl} alt="" className="cu-restroom-card__meta-icon" width={16} height={16} />
                                                        {formatDistanceMeters(dist)}
                                                    </span>
                                                    <span className="cu-restroom-card__dot" aria-hidden />
                                                    <span className="cu-restroom-card__meta-item">
                                                        <img src={clockUrl} alt="" className="cu-restroom-card__meta-icon" width={16} height={16} />
                                                        {t('search.toiletMinAway', { count: minWalk })}
                                                    </span>
                                                </div>
                                            ) : (
                                                <div className="cu-restroom-card__error">{r.error || t('search.toiletUnreachable')}</div>
                                            )}
                                        </div>
                                    </button>
                                </li>
                            );
                        })}
                    </ul>
                )}
            </div>

            {activeRouteId && (
                <>
                    <button
                        type="button"
                        className="cu-restroom-widget__sheet-backdrop"
                        aria-label={t('search.toiletDismissSheet')}
                        onClick={dismissSheet}
                    />
                    <div
                        className="cu-restroom-widget__sheet"
                        role="region"
                        aria-labelledby="cu-restroom-sheet-title"
                    >
                        <div className="cu-restroom-widget__sheet-handle" aria-hidden />
                        <div className="cu-restroom-widget__sheet-head">
                            <h2 id="cu-restroom-sheet-title" className="cu-restroom-widget__sheet-title">
                                {sheetTitle}
                            </h2>
                            <button
                                type="button"
                                className="cu-restroom-widget__sheet-close"
                                onClick={dismissSheet}
                                aria-label={t('people.closePanel')}
                            >
                                <img src={closeXUrl} alt="" className="cu-restroom-widget__sheet-close-img" width={23} height={23} />
                            </button>
                        </div>
                        <div className="cu-restroom-widget__sheet-actions">
                            <button
                                type="button"
                                className={`cu-restroom-widget__btn ${isMoving ? 'cu-restroom-widget__btn--stop' : 'cu-restroom-widget__btn--go'}`}
                                onClick={() => {
                                    if (isMoving) onMoveStop();
                                    else {
                                        enterRestroomTrackingScreen();
                                        onMoveStart();
                                    }
                                }}
                            >
                                {!isMoving && (
                                    <img
                                        src={sheetSignpostUrl}
                                        alt=""
                                        className="cu-restroom-widget__btn-lead-icon"
                                        width={20}
                                        height={20}
                                    />
                                )}
                                {isMoving ? t('common.stop') : t('search.toiletGetDirections')}
                            </button>
                            {activePrimPath ? (
                                <button
                                    type="button"
                                    className="cu-restroom-widget__btn cu-restroom-widget__btn--tele"
                                    onClick={() => {
                                        enterRestroomTrackingScreen();
                                        onTeleport(activePrimPath);
                                    }}
                                >
                                    {t('search.toiletTeleportThere')}
                                </button>
                            ) : null}
                        </div>
                        <div className="cu-restroom-widget__sheet-info">
                            <div className="cu-restroom-widget__sheet-info-row">
                                <img src={sheetFeeUrl} alt="" className="cu-restroom-widget__sheet-info-icon" width={16} height={16} />
                                <span className="cu-restroom-widget__sheet-info-label">{t('search.toiletInfoFee')}</span>
                                <span className="cu-restroom-widget__sheet-info-value">{t('search.toiletInfoFeeValue')}</span>
                            </div>
                            <div className="cu-restroom-widget__sheet-info-row">
                                <img src={sheetWheelchairDetailUrl} alt="" className="cu-restroom-widget__sheet-info-icon" width={16} height={16} />
                                <span className="cu-restroom-widget__sheet-info-label">{t('search.toiletInfoAccessible')}</span>
                                <span className="cu-restroom-widget__sheet-info-value">
                                    {tabIsWheelchair ? t('search.toiletInfoAccessibleYes') : t('search.toiletInfoAccessibleNo')}
                                </span>
                            </div>
                            <div className="cu-restroom-widget__sheet-info-row">
                                <img src={sheetSprayUrl} alt="" className="cu-restroom-widget__sheet-info-icon" width={16} height={16} />
                                <span className="cu-restroom-widget__sheet-info-label">{t('search.toiletInfoCleaning')}</span>
                                <span className="cu-restroom-widget__sheet-info-value">{t('search.toiletInfoCleaningValue')}</span>
                            </div>
                            <div className="cu-restroom-widget__sheet-info-row">
                                <img src={sheetSprayUrl} alt="" className="cu-restroom-widget__sheet-info-icon" width={16} height={16} />
                                <span className="cu-restroom-widget__sheet-info-label">{t('search.toiletInfoSeats')}</span>
                                <span className="cu-restroom-widget__sheet-info-value">{t('search.toiletInfoSeatsValue')}</span>
                            </div>
                        </div>
                    </div>
                </>
            )}
        </div>
    );
};

export default RestroomWidget;
