import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { useTranslation } from 'react-i18next';
import type { PoiResult } from '../types';
import { useNavigation, useAppUI } from '../contexts';
import closeXUrl from './restroom-icons/close-x.svg';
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

function cardGlyphUrl(tab: 'standard' | 'wheelchair', poiRef: string): string {
    if (tab === 'wheelchair' || isAccessiblePoi(poiRef)) return wheelchairGlyphUrl;
    return toiletsPublicUrl;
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
    const [tab, setTab] = useState<'standard' | 'wheelchair'>('standard');
    const [emptyResolved, setEmptyResolved] = useState(false);
    useEffect(() => {
        if (results.length > 0) {
            setEmptyResolved(false);
            return;
        }
        const id = window.setTimeout(() => setEmptyResolved(true), 5000);
        return () => window.clearTimeout(id);
    }, [results.length]);

    const sortedResults = useMemo(() => {
        const copy = [...results];
        copy.sort((a, b) => {
            const da = a.success ? (a.distanceMetersActual ?? a.distanceMetersBase) : Number.POSITIVE_INFINITY;
            const db = b.success ? (b.distanceMetersActual ?? b.distanceMetersBase) : Number.POSITIVE_INFINITY;
            return da - db;
        });
        return copy;
    }, [results]);

    const applyTab = useCallback(
        (next: 'standard' | 'wheelchair') => {
            if (next === tab) return;
            setTab(next);
            onFilterChange(next === 'wheelchair' ? ['accessible'] : []);
        },
        [tab, onFilterChange],
    );

    const itemKey = (r: PoiResult, i: number) => {
        const primPath = typeof r.poiRef === 'string' ? r.poiRef : '';
        return (r.poiId || primPath || `poi_${i}`) as string;
    };

    const isMoving = !!movingToId;

    const activePrimPath = useMemo(() => {
        if (!activeRouteId) return '';
        for (let i = 0; i < sortedResults.length; i++) {
            const r = sortedResults[i];
            const primPath = typeof r.poiRef === 'string' ? r.poiRef : '';
            const key = r.poiId || primPath || `poi_${i}`;
            if (key === activeRouteId) return primPath;
        }
        return '';
    }, [activeRouteId, sortedResults]);

    const activeListIndex = useMemo(() => {
        if (!activeRouteId) return -1;
        for (let i = 0; i < sortedResults.length; i++) {
            const r = sortedResults[i];
            const primPath = typeof r.poiRef === 'string' ? r.poiRef : '';
            const key = (r.poiId || primPath || `poi_${i}`) as string;
            if (key === activeRouteId) return i;
        }
        return -1;
    }, [activeRouteId, sortedResults]);

    const sheetTitle =
        activeListIndex >= 0 ? t('search.toiletSection', { n: activeListIndex + 1 }) : t('search.findToilet');

    const dismissSheet = useCallback(() => {
        if (activePrimPath && activeRouteId) onItemClick(activePrimPath, activeRouteId);
    }, [activePrimPath, activeRouteId, onItemClick]);

    const showSkeleton = sortedResults.length === 0 && !emptyResolved;
    const skeletonGlyph = tab === 'wheelchair' ? wheelchairGlyphUrl : toiletsPublicUrl;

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

            <div className="cu-restroom-widget__tabs" role="tablist">
                <button
                    type="button"
                    role="tab"
                    aria-selected={tab === 'standard'}
                    className={`cu-restroom-widget__tab${tab === 'standard' ? ' cu-restroom-widget__tab--active' : ''}`}
                    onClick={() => applyTab('standard')}
                >
                    {/* PersonSimpleWalk — Figma asset, fill follows tab color */}
                    <svg className="cu-restroom-widget__tab-icon" width={20} height={20} viewBox="0 0 20 20" fill="none" aria-hidden>
                        <path
                            fill="currentColor"
                            d="M9.37511 3.75C9.37511 3.25555 9.52174 2.7722 9.79644 2.36108C10.0711 1.94995 10.4616 1.62952 10.9184 1.4403C11.3752 1.25108 11.8779 1.20157 12.3628 1.29804C12.8478 1.3945 13.2932 1.6326 13.6429 1.98223C13.9925 2.33187 14.2306 2.77732 14.3271 3.26228C14.4235 3.74723 14.374 4.24989 14.1848 4.70671C13.9956 5.16353 13.6752 5.55397 13.264 5.82868C12.8529 6.10338 12.3696 6.25 11.8751 6.25C11.2121 6.25 10.5762 5.98661 10.1073 5.51777C9.63851 5.04893 9.37511 4.41304 9.37511 3.75ZM16.2501 10.625C14.0126 10.625 12.9837 9.58594 11.8946 8.48672C11.6189 8.20781 11.3337 7.91953 11.0353 7.66016C8.14464 5.14922 3.51808 9.43594 3.32277 9.61953C3.20646 9.73403 3.13955 9.88949 3.13635 10.0527C3.13315 10.2158 3.19391 10.3738 3.30564 10.4928C3.41736 10.6118 3.5712 10.6823 3.73426 10.6893C3.89732 10.6964 4.05667 10.6394 4.17824 10.5305C4.90527 9.87366 5.7053 9.30247 6.56261 8.82813C7.63918 8.25156 8.54621 8.02891 9.27355 8.15781L5.05168 17.8758C4.98575 18.0278 4.98288 18.1997 5.04367 18.3538C5.10447 18.5079 5.22396 18.6316 5.37589 18.6977C5.45438 18.7324 5.53929 18.7502 5.62511 18.75C5.74692 18.7501 5.86608 18.7145 5.96796 18.6478C6.06983 18.581 6.14998 18.4859 6.19855 18.3742L8.82277 12.3375L11.2501 14.0719V18.125C11.2501 18.2908 11.316 18.4497 11.4332 18.5669C11.5504 18.6842 11.7094 18.75 11.8751 18.75C12.0409 18.75 12.1998 18.6842 12.3171 18.5669C12.4343 18.4497 12.5001 18.2908 12.5001 18.125V13.75C12.5001 13.6505 12.4764 13.5525 12.4308 13.464C12.3853 13.3756 12.3193 13.2992 12.2384 13.2414L9.33214 11.1656L10.3814 8.75C10.5876 8.94063 10.7923 9.1461 11.0064 9.3625C12.1134 10.4836 13.4915 11.875 16.2501 11.875C16.4159 11.875 16.5748 11.8092 16.6921 11.6919C16.8093 11.5747 16.8751 11.4158 16.8751 11.25C16.8751 11.0842 16.8093 10.9253 16.6921 10.8081C16.5748 10.6908 16.4159 10.625 16.2501 10.625Z"
                        />
                    </svg>
                    <span>{t('search.toiletTabStandard')}</span>
                </button>
                <button
                    type="button"
                    role="tab"
                    aria-selected={tab === 'wheelchair'}
                    className={`cu-restroom-widget__tab${tab === 'wheelchair' ? ' cu-restroom-widget__tab--active' : ''}`}
                    onClick={() => applyTab('wheelchair')}
                >
                    {/* Wheelchair — Figma asset */}
                    <svg className="cu-restroom-widget__tab-icon" width={20} height={20} viewBox="0 0 20 20" fill="none" aria-hidden>
                        <g clipPath="url(#cu-restroom-tab-clip-wh)">
                            <path
                                fill="currentColor"
                                d="M19.5728 15.593L17.6978 16.218C17.5551 16.2658 17.4 16.2605 17.2609 16.2031C17.1219 16.1457 17.0082 16.04 16.9407 15.9055L14.6134 11.2501H8.12511C7.95935 11.2501 7.80038 11.1842 7.68317 11.067C7.56596 10.9498 7.50011 10.7908 7.50011 10.6251V8.30789C6.49338 8.60842 5.62843 9.2612 5.06333 10.1469C4.49823 11.0326 4.27074 12.0921 4.42242 13.1317C4.57411 14.1713 5.09485 15.1217 5.88946 15.809C6.68407 16.4963 7.69948 16.8747 8.75011 16.8751C10.7743 16.8751 12.6634 15.4649 13.1446 13.5938C13.1652 13.5143 13.2011 13.4396 13.2505 13.374C13.2999 13.3084 13.3617 13.2532 13.4325 13.2115C13.5032 13.1697 13.5815 13.1424 13.6628 13.1309C13.7441 13.1194 13.8268 13.1241 13.9064 13.1446C13.9859 13.1651 14.0606 13.2011 14.1262 13.2505C14.1918 13.2999 14.247 13.3617 14.2887 13.4324C14.3304 13.5032 14.3578 13.5814 14.3693 13.6627C14.3808 13.744 14.3761 13.8268 14.3556 13.9063C13.7259 16.3516 11.3689 18.1251 8.75011 18.1251C7.36775 18.1243 6.03409 17.6144 5.00369 16.6929C3.97328 15.7714 3.31828 14.5028 3.16371 13.1291C3.00913 11.7554 3.36581 10.3729 4.16565 9.2454C4.9655 8.11794 6.1525 7.32449 7.50011 7.01648V5.5321C6.99657 5.38198 6.56389 5.05562 6.28119 4.61271C5.9985 4.16979 5.88467 3.63992 5.96053 3.11998C6.03638 2.60004 6.29686 2.12478 6.69432 1.7811C7.09178 1.43742 7.59967 1.24829 8.12511 1.24829C8.65055 1.24829 9.15844 1.43742 9.5559 1.7811C9.95336 2.12478 10.2138 2.60004 10.2897 3.11998C10.3656 3.63992 10.2517 4.16979 9.96903 4.61271C9.68633 5.05562 9.25365 5.38198 8.75011 5.5321V6.87507H13.1251C13.2909 6.87507 13.4498 6.94092 13.5671 7.05813C13.6843 7.17534 13.7501 7.33431 13.7501 7.50007C13.7501 7.66583 13.6843 7.82481 13.5671 7.94202C13.4498 8.05923 13.2909 8.12507 13.1251 8.12507H8.75011V10.0001H15.0001C15.1161 10.0001 15.2298 10.0325 15.3284 10.0935C15.4271 10.1544 15.5068 10.2417 15.5587 10.3454L17.8165 14.861L19.1775 14.4071C19.3347 14.3547 19.5064 14.3669 19.6546 14.441C19.8029 14.5152 19.9157 14.6452 19.9681 14.8024C20.0205 14.9597 20.0083 15.1313 19.9342 15.2796C19.86 15.4279 19.73 15.5406 19.5728 15.593Z"
                            />
                        </g>
                        <defs>
                            <clipPath id="cu-restroom-tab-clip-wh">
                                <rect width="20" height="20" fill="white" />
                            </clipPath>
                        </defs>
                    </svg>
                    <span>{t('search.toiletTabWheelchair')}</span>
                </button>
            </div>

            <div className="cu-restroom-widget__filter-slot">
                <button type="button" className="cu-restroom-widget__filter" disabled>
                    <span className="cu-restroom-widget__filter-label">{t('search.toiletFilterBy')}</span>
                    <img src={funnelUrl} alt="" className="cu-restroom-widget__filter-icon" width={24} height={24} />
                </button>
            </div>

            <div className="cu-restroom-widget__scroll">
                {showSkeleton && (
                    <p className="cu-restroom-widget__status" aria-live="polite">
                        {t('search.toiletFinding')}
                    </p>
                )}

                {sortedResults.length === 0 && emptyResolved ? (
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
                        {sortedResults.map((r, i) => {
                            const primPath = typeof r.poiRef === 'string' ? r.poiRef : '';
                            const key = itemKey(r, i);
                            const isActive = activeRouteId === key;
                            const dist = r.distanceMetersActual ?? r.distanceMetersBase;
                            const sec = r.estimatedTimeSecondsActual ?? r.estimatedTimeSecondsBase;
                            const minWalk = Math.max(1, Math.round(sec / 60));
                            const glyphSrc = cardGlyphUrl(tab, primPath);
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
                                    {tab === 'wheelchair' ? t('search.toiletInfoAccessibleYes') : t('search.toiletInfoAccessibleNo')}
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
