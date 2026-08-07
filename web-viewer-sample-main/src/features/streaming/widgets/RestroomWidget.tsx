import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import type { PoiResult } from '../types';
import { useNavigation, useAppUI, useEnvironment } from '../contexts';
import { sendMessage } from '../messaging';
import { PanelCloseIcon } from '../../cu/controls/settings-icons/SettingsIcons';
import { FigmaCheckbox } from '../../../components/FigmaCheckbox';
import { FunnelIcon } from '@icons/FigmaIcons';
import { GetDirectionsButtonIcon } from './NavigationIcons';
import QuickLoadingOverlay from '../components/loading/QuickLoadingOverlay';
import { resolvePoiLocalizedTitle } from '../utils/poiLocalizedTitle';
import PoiMetadataRows from '../../cu/widgets/PoiMetadataRows';
import {
    RESTROOM_FILTER_ICON,
    RestroomCardAccessibleIcon,
    RestroomCardUnisexIcon,
    RestroomMetaClockIcon,
    RestroomMetaDistanceIcon,
    type RestroomFilterKey,
} from './RestroomIcons';
import {
    comparePoiListResults,
    poiListDistanceMeters,
    poiListEstimateIsApproximate,
    poiListRowSelectable,
    poiListTimeSeconds,
} from '../utils/poiListEstimate';
import { useModalAccessibility } from '../hooks/useModalAccessibility';
import { useSheetDismissSwipe } from '../hooks/useSheetDismissSwipe';
import '../hooks/sheetDismissSwipe.css';
import RouteErrorAlert from './RouteErrorAlert';
import PoiSheetHeaderActions from '../../cu/bookmarks/PoiSheetHeaderActions';
import type { BookmarkSaveInput } from '../../cu/bookmarks/bookmarkTypes';
import './RestroomWidget.css';

/** Unfiltered list shows only the nearest N; filters search the full Kit result set. */
const RESTROOM_DEFAULT_LIST_LIMIT = 10;

const RESTROOM_FILTER_KEYS = ['unisex', 'men', 'accessible', 'women', 'baby'] as const;

const RESTROOM_FILTER_I18N: Record<RestroomFilterKey, string> = {
    unisex: 'search.toiletFilterUnisex',
    men: 'search.toiletFilterMen',
    accessible: 'search.toiletFilterAccessible',
    women: 'search.toiletFilterWomen',
    baby: 'search.toiletFilterBaby',
};

function cardGlyphIcon(r: PoiResult): React.FC {
    return r.metadata?.is_accessible ? RestroomCardAccessibleIcon : RestroomCardUnisexIcon;
}

function poiMatchesFilter(r: PoiResult, key: RestroomFilterKey): boolean {
    const m = r.metadata;
    if (!m) return false;
    switch (key) {
        case 'men':
            return m.for_men === true && m.for_women !== true && m.is_unisex !== true;
        case 'women':
            return m.for_women === true && m.for_men !== true && m.is_unisex !== true;
        case 'unisex':
            return m.is_unisex === true;
        case 'accessible':
            return m.is_accessible === true;
        case 'baby':
            return m.has_changing_table === true;
        default:
            return false;
    }
}

function formatDistanceMeters(d: number): string {
    if (!Number.isFinite(d)) return '\u2014';
    if (d >= 1000) return `${(d / 1000).toFixed(1).replace('.', ',')} km`;
    return `${Math.round(d)} m`;
}

const RestroomWidget: React.FC = () => {
    const nav = useNavigation();
    const appUI = useAppUI();
    const env = useEnvironment();
    const { t } = useTranslation();
    const isBirdEye = env.currentCamera === 'bird_eye';
    const dialogRef = useRef<HTMLDivElement>(null);

    const {
        restroomResults: results,
        restroomPoiListLoading,
        activePoiRouteId: activeRouteId,
        movingToPoiId: movingToId,
        restroomTrackingScreen,
        enterRestroomTrackingScreen,
        handleRestroomWidgetClose: onClose,
        handlePoiClick: onItemClick,
        handlePoiGetDirections: onGetDirections,
        handlePoiMoveStop: onMoveStop,
        handlePoiTeleport: onTeleport,
        lastPoiDisplayNameRef,
    } = nav;
    const [activeFilterKeys, setActiveFilterKeys] = useState<RestroomFilterKey[]>([]);
    const [filterPanelOpen, setFilterPanelOpen] = useState(false);
    const restroomWidgetWasOpenRef = useRef(false);

    const widgetOpen =
        nav.restroomWidgetOpen &&
        !restroomTrackingScreen &&
        !appUI.seatArrivalCelebrationVisible &&
        !appUI.poiArrivalVisible;
    useModalAccessibility(dialogRef, { enabled: widgetOpen });

    useEffect(() => {
        if (nav.restroomWidgetOpen && !restroomWidgetWasOpenRef.current) {
            setActiveFilterKeys([]);
            setFilterPanelOpen(false);
        }
        restroomWidgetWasOpenRef.current = nav.restroomWidgetOpen;
    }, [nav.restroomWidgetOpen]);

    useEffect(() => {
        if (!filterPanelOpen) return;
        const onKey = (e: KeyboardEvent) => {
            if (e.key === 'Escape') setFilterPanelOpen(false);
        };
        window.addEventListener('keydown', onKey);
        return () => window.removeEventListener('keydown', onKey);
    }, [filterPanelOpen]);

    useEffect(() => {
        const onKey = (e: KeyboardEvent) => {
            if (e.key === 'Escape' && !filterPanelOpen) onClose();
        };
        window.addEventListener('keydown', onKey);
        return () => window.removeEventListener('keydown', onKey);
    }, [onClose, filterPanelOpen]);

    const sortedResults = useMemo(() => {
        const copy = [...results];
        copy.sort(comparePoiListResults);
        return copy;
    }, [results]);

    const displayResults = useMemo(() => {
        const filtered =
            activeFilterKeys.length === 0
                ? sortedResults
                : sortedResults.filter((r) => activeFilterKeys.some((k) => poiMatchesFilter(r, k)));
        if (activeFilterKeys.length === 0) {
            return filtered.slice(0, RESTROOM_DEFAULT_LIST_LIMIT);
        }
        return filtered;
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

    const poiRouteReady = nav.routeReadyByRouteId['poi_nav'] === true;
    const poiRouteError = nav.routeErrorByRouteId['poi_nav'];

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

    const activeResult = useMemo(() => {
        if (!activeRouteId) return null;
        for (let i = 0; i < displayResults.length; i++) {
            const r = displayResults[i];
            const primPath = typeof r.poiRef === 'string' ? r.poiRef : '';
            const key = (r.poiId || primPath || `poi_${i}`) as string;
            if (key === activeRouteId) return r;
        }
        return null;
    }, [activeRouteId, displayResults]);

    const sheetTitle = activeResult?.metadata
        ? resolvePoiLocalizedTitle('restroom', activeResult.metadata as Record<string, unknown>, t)
            || t('search.findToilet')
        : t('search.findToilet');

    const sheetBookmarkInput = useMemo((): BookmarkSaveInput | null => {
        if (!activeResult) return null;
        const primPath = typeof activeResult.poiRef === 'string' ? activeResult.poiRef : '';
        const md = activeResult.metadata as Record<string, unknown> | undefined;
        const xformId =
            typeof md?.xform_id === 'string' ? md.xform_id : activeResult.poiId || undefined;
        return {
            defaultName: sheetTitle,
            poiType: 'restroom',
            primPath: primPath || undefined,
            xformId,
            metadata: md,
            displayName: typeof md?.display_name === 'string' ? md.display_name : undefined,
        };
    }, [activeResult, sheetTitle]);

    const dismissSheet = useCallback(() => {
        if (activePrimPath && activeRouteId) onItemClick(activePrimPath, activeRouteId);
    }, [activePrimPath, activeRouteId, onItemClick]);

    const sheetOpen = Boolean(activeRouteId && activeResult);
    const {
        sheetRef: detailSheetRef,
        sheetStyle: detailSheetStyle,
        sheetExiting: detailSheetExiting,
        requestClose: requestSheetClose,
        onSheetAnimationEnd: onDetailSheetAnimationEnd,
        dragBind: detailSheetDragBind,
    } = useSheetDismissSwipe({ onClose: dismissSheet, enabled: sheetOpen });

    const showListLoadingOverlay = restroomPoiListLoading;
    const showRestroomEmpty = !restroomPoiListLoading && sortedResults.length === 0;
    const filterNoMatch =
        !restroomPoiListLoading &&
        sortedResults.length > 0 &&
        displayResults.length === 0 &&
        activeFilterKeys.length > 0;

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

    if (!widgetOpen) return null;

    return (
        <div
            ref={dialogRef}
            className={`cu-restroom-widget${activeRouteId ? ' cu-restroom-widget--sheet-open' : ''}`}
            role="dialog"
            aria-modal="true"
            aria-labelledby="cu-restroom-widget-title"
        >
            <header className="cu-restroom-widget__header">
                <h1 id="cu-restroom-widget-title" className="cu-panel-h1-title cu-restroom-widget__title">
                    {t('search.findToilet')}
                </h1>
                <button type="button" className="cu-restroom-widget__close" onClick={onClose} aria-label={t('people.closePanel')}>
                    <PanelCloseIcon className="cu-restroom-widget__close-img" width={23} height={23} aria-hidden />
                </button>
            </header>

            {poiRouteError ? (
                <RouteErrorAlert id="cu-restroom-route-error" error={poiRouteError} />
            ) : null}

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
                                <PanelCloseIcon
                                    className="cu-restroom-widget__filter-bar-icon cu-restroom-widget__filter-bar-icon--close"
                                    width={23}
                                    height={23}
                                    aria-hidden
                                />
                            ) : (
                                <FunnelIcon className="cu-restroom-widget__filter-bar-icon" width={24} height={24} aria-hidden />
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
                                                <FigmaCheckbox
                                                    size="compact"
                                                    checked={checked}
                                                    onChange={() => toggleFilterKey(key)}
                                                />
                                                <span className="cu-restroom-widget__filter-row-label">{t(RESTROOM_FILTER_I18N[key])}</span>
                                                <span className="cu-restroom-widget__filter-row-icon" aria-hidden>
                                                    {React.createElement(RESTROOM_FILTER_ICON[key], { 'aria-hidden': true })}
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
                {showListLoadingOverlay ? (
                    <QuickLoadingOverlay
                        layout="embedded"
                        spinnerSize={140}
                        message={t('search.toiletFinding')}
                    />
                ) : null}

                {filterNoMatch ? (
                    <p className="cu-restroom-widget__empty">{t('search.toiletFilterNoMatch')}</p>
                ) : showRestroomEmpty ? (
                    <p className="cu-restroom-widget__empty">{t('search.toiletEmpty')}</p>
                ) : (
                    <ul className="cu-restroom-widget__list">
                        {displayResults.map((r, i) => {
                            const primPath = typeof r.poiRef === 'string' ? r.poiRef : '';
                            const key = itemKey(r, i);
                            const isActive = activeRouteId === key;
                            const dist = poiListDistanceMeters(r);
                            const sec = poiListTimeSeconds(r);
                            const approx = poiListEstimateIsApproximate(r);
                            const rowSelectable = poiListRowSelectable(r, primPath);
                            const CardGlyphIcon = cardGlyphIcon(r);
                            const title =
                                resolvePoiLocalizedTitle('restroom', (r.metadata || {}) as Record<string, unknown>, t)
                                || t('search.toiletSection', { n: i + 1 });
                            return (
                                <li key={key}>
                                    <button
                                        type="button"
                                        className={`cu-restroom-card${isActive ? ' cu-restroom-card--active' : ''}`}
                                        disabled={!rowSelectable}
                                        aria-describedby={!rowSelectable ? `cu-restroom-card-error-${key}` : undefined}
                                        onClick={() => {
                                            if (!rowSelectable) return;
                                            const displayName =
                                                resolvePoiLocalizedTitle('restroom', (r.metadata || {}) as Record<string, unknown>, t)
                                                || t('search.toiletSection', { n: i + 1 });
                                            lastPoiDisplayNameRef.current = displayName;
                                            // Bird-eye: skip the FP route (PlayerCharacter is the
                                            // orbit camera, not on the navmesh) and reuse the same
                                            // bottom sheet flow as the Foyer / arena map markers —
                                            // Get directions draws the dashed bird-eye polyline +
                                            // opens MapMarkerDirectionsPanel; Teleport me there
                                            // fades to first-person and dispatches `poiTeleport`.
                                            if (isBirdEye) {
                                                onClose();
                                                nav.openMapMarkerSheet({
                                                    id: key,
                                                    title: displayName,
                                                    spawnPoint: '',
                                                    primPath,
                                                    isAccessible: r.metadata?.is_accessible === true,
                                                    useNavmeshPoiTeleport: true,
                                                });
                                                // Show the destination flag immediately so the user knows
                                                // where the POI is on the bird-eye map before "Get
                                                // directions". The pin is cleared on sheet dismiss
                                                // (birdEyePinDismiss) or replaced by the route's
                                                // destination bubble on Get directions.
                                                try { sendMessage('birdEyePinShowAtPrim', { primPath }); } catch { /* ignore */ }
                                                return;
                                            }
                                            onItemClick(primPath, key);
                                        }}
                                    >
                                        <div className="cu-restroom-card__icon-wrap">
                                            <div className="cu-restroom-card__icon-circle">
                                                <CardGlyphIcon aria-hidden />
                                            </div>
                                        </div>
                                        <div className="cu-restroom-card__body">
                                            <div className="cu-restroom-card__title">{title}</div>
                                            {rowSelectable ? (
                                                <div className="cu-restroom-card__meta">
                                                    <span className="cu-restroom-card__meta-item">
                                                        <RestroomMetaDistanceIcon aria-hidden />
                                                        {approx ? `~${formatDistanceMeters(dist)}` : formatDistanceMeters(dist)}
                                                    </span>
                                                    <span className="cu-restroom-card__dot" aria-hidden />
                                                    <span className="cu-restroom-card__meta-item">
                                                        <RestroomMetaClockIcon aria-hidden />
                                                        {sec < 60
                                                            ? (approx
                                                                ? `~${t('search.toiletSecAway', { count: Math.max(1, Math.round(sec)) })}`
                                                                : t('search.toiletSecAway', { count: Math.max(1, Math.round(sec)) }))
                                                            : (approx
                                                                ? `~${t('search.toiletMinAway', { count: Math.max(1, Math.round(sec / 60)) })}`
                                                                : t('search.toiletMinAway', { count: Math.round(sec / 60) }))}
                                                    </span>
                                                </div>
                                            ) : (
                                                <span
                                                    id={`cu-restroom-card-error-${key}`}
                                                    className="sr-only"
                                                    role="alert"
                                                    aria-live="assertive"
                                                >
                                                    {r.error || t('search.toiletUnreachable')}
                                                </span>
                                            )}
                                        </div>
                                    </button>
                                </li>
                            );
                        })}
                    </ul>
                )}
            </div>

            {activeRouteId && activeResult && (
                <>
                    <button
                        type="button"
                        className="cu-restroom-widget__sheet-backdrop"
                        aria-label={t('search.toiletDismissSheet')}
                        onClick={requestSheetClose}
                    />
                    <div
                        ref={detailSheetRef}
                        className={`cu-restroom-widget__sheet${detailSheetExiting ? ' cu-sheet-dismiss-swipe--exiting' : ''}`}
                        role="region"
                        aria-labelledby="cu-restroom-sheet-title"
                        style={detailSheetStyle}
                        onAnimationEnd={onDetailSheetAnimationEnd}
                    >
                        <div className="cu-sheet-dismiss-drag cu-restroom-widget__sheet-drag-chrome" {...detailSheetDragBind}>
                            <div className="cu-restroom-widget__sheet-handle" aria-hidden />
                            <div className="cu-restroom-widget__sheet-head">
                                <h2 id="cu-restroom-sheet-title" className="cu-restroom-widget__sheet-title">
                                    {sheetTitle}
                                </h2>
                                {sheetBookmarkInput ? (
                                    <PoiSheetHeaderActions
                                        bookmarkInput={sheetBookmarkInput}
                                        onClose={requestSheetClose}
                                        closeAriaLabel={t('people.closePanel')}
                                    />
                                ) : (
                                    <button
                                        type="button"
                                        className="cu-restroom-widget__sheet-close"
                                        onClick={requestSheetClose}
                                        aria-label={t('people.closePanel')}
                                    >
                                        <PanelCloseIcon className="cu-restroom-widget__sheet-close-img" width={23} height={23} aria-hidden />
                                    </button>
                                )}
                            </div>
                        </div>
                        <div className="cu-restroom-widget__sheet-actions">
                            <button
                                type="button"
                                className={`cu-restroom-widget__btn ${isMoving ? 'cu-restroom-widget__btn--stop' : 'cu-restroom-widget__btn--go'}`}
                                disabled={!isMoving && restroomTrackingScreen && !poiRouteReady}
                                title={
                                    !isMoving && restroomTrackingScreen && !poiRouteReady
                                        ? t('search.poiWaitForRoute')
                                        : undefined
                                }
                                onClick={() => {
                                    if (isMoving) onMoveStop();
                                    else {
                                        if (activePrimPath && activeRouteId) {
                                            onGetDirections(activePrimPath, activeRouteId, sheetTitle);
                                        }
                                        enterRestroomTrackingScreen();
                                    }
                                }}
                            >
                                {!isMoving && <GetDirectionsButtonIcon aria-hidden />}
                                {isMoving ? t('common.stop') : t('search.toiletGetDirections')}
                            </button>
                            {activePrimPath ? (
                                <button
                                    type="button"
                                    className="cu-restroom-widget__btn cu-restroom-widget__btn--tele"
                                    onClick={() => {
                                        try { sendMessage('navmeshRouteStop', { routeId: 'poi_nav' }); } catch { /* ignore */ }
                                        appUI.dismissSearchFlowForTeleport();
                                        onTeleport(activePrimPath);
                                    }}
                                >
                                    {t('search.toiletTeleportThere')}
                                </button>
                            ) : null}
                        </div>
                        <PoiMetadataRows
                            poiType="restroom"
                            metadata={activeResult.metadata as Record<string, unknown>}
                            variant="sheet"
                        />
                    </div>
                </>
            )}
        </div>
    );
};

export default RestroomWidget;
