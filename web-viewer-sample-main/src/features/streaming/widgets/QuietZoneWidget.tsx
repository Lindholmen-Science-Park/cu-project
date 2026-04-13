import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { useTranslation } from 'react-i18next';
import type { PoiResult } from '../types';
import { useNavigation, useAppUI } from '../contexts';
import demoCloseXUrl from './quiet-demo-icons/X.svg';
import demoBellSlashUrl from './quiet-demo-icons/BellSlash.svg';
import demoMapPinUrl from './quiet-demo-icons/MapPinSimpleArea.svg';
import demoClockUrl from './quiet-demo-icons/Clock.svg';
import sheetSignpostUrl from './restroom-icons/sheet-signpost.svg';
import sheetFeeUrl from './restroom-icons/sheet-fee.svg';
import sheetWheelchairDetailUrl from './restroom-icons/sheet-wheelchair-detail.svg';
import sheetSprayUrl from './restroom-icons/sheet-spray.svg';
import './QuietZoneWidget.css';

function formatDistanceMeters(d: number): string {
    if (!Number.isFinite(d)) return '\u2014';
    if (d >= 1000) return `${(d / 1000).toFixed(1).replace('.', ',')} km`;
    return `${Math.round(d)} m`;
}

function displayNameForQuietPoi(r: PoiResult, i: number): string {
    const ref = typeof r.poiRef === 'string' ? r.poiRef : '';
    const raw = ref ? ref.replace(/^.*\//, '') : (r.poiId || '');
    if (!raw) return `Quiet area ${i + 1}`;
    const spaced = raw.replace(/_/g, ' ').trim();
    if (/^quiet zone/i.test(spaced) || /^quiet_zone/i.test(raw)) {
        return spaced.replace(/^quiet[_ ]?zone[_ ]?/i, '').trim() || spaced;
    }
    return spaced;
}

const QuietZoneWidget: React.FC = () => {
    const nav = useNavigation();
    const appUI = useAppUI();
    const { t } = useTranslation();

    const {
        quietZoneResults: results,
        activeQuietZoneRouteId: activeRouteId,
        movingToQuietZoneId: movingToId,
        quietZoneTrackingScreen,
        enterQuietZoneTrackingScreen,
        handleQuietZoneWidgetClose: onClose,
        handleQuietZoneClick: onItemClick,
        handleQuietZoneMoveStart: onMoveStart,
        handleQuietZoneMoveStop: onMoveStop,
        handlePoiTeleport: onTeleport,
    } = nav;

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
        activeListIndex >= 0 ? displayNameForQuietPoi(sortedResults[activeListIndex], activeListIndex) : t('search.findQuietArea');

    const dismissSheet = useCallback(() => {
        if (activePrimPath && activeRouteId) onItemClick(activePrimPath, activeRouteId);
    }, [activePrimPath, activeRouteId, onItemClick]);

    const showSkeleton = sortedResults.length === 0 && !emptyResolved;

    if (appUI.seatArrivalCelebrationVisible) return null;
    if (!nav.quietZoneWidgetOpen) return null;
    if (quietZoneTrackingScreen) return null;

    return (
        <div
            className={`cu-quiet-widget${activeRouteId ? ' cu-quiet-widget--sheet-open' : ''}`}
            role="dialog"
            aria-modal="true"
            aria-labelledby="cu-quiet-widget-title"
        >
            <header className="cu-quiet-widget__header">
                <h1 id="cu-quiet-widget-title" className="cu-quiet-widget__title">
                    {t('search.findQuietArea')}
                </h1>
                <button type="button" className="cu-quiet-widget__close" onClick={onClose} aria-label={t('people.closePanel')}>
                    <img src={demoCloseXUrl} alt="" className="cu-quiet-widget__close-img" width={23} height={23} />
                </button>
            </header>

            <div className="cu-quiet-widget__scroll">
                {showSkeleton && (
                    <p className="cu-quiet-widget__status" aria-live="polite">
                        {t('search.quietFinding')}
                    </p>
                )}

                {sortedResults.length === 0 && emptyResolved ? (
                    <p className="cu-quiet-widget__empty">{t('search.quietEmpty')}</p>
                ) : showSkeleton ? (
                    <ul className="cu-quiet-widget__list">
                        {[0, 1, 2].map((i) => (
                            <li key={`skel-${i}`}>
                                <div className="cu-quiet-card cu-quiet-card--skeleton" aria-hidden>
                                    <div className="cu-quiet-card__icon-wrap">
                                        <div className="cu-quiet-card__icon-circle">
                                            <img src={demoBellSlashUrl} alt="" width={32} height={32} />
                                        </div>
                                    </div>
                                    <div className="cu-quiet-card__body">
                                        <div className="cu-quiet-card__title">{t('search.quietAreaPlaceholder', { n: i + 1 })}</div>
                                        <div className="cu-quiet-card__meta">
                                            <span className="cu-quiet-card__meta-item">
                                                <img src={demoMapPinUrl} alt="" className="cu-quiet-card__meta-icon" width={16} height={16} />
                                                {'\u2014'}
                                            </span>
                                            <span className="cu-quiet-card__meta-item">
                                                <img src={demoClockUrl} alt="" className="cu-quiet-card__meta-icon" width={16} height={16} />
                                                {'\u2014'}
                                            </span>
                                        </div>
                                    </div>
                                </div>
                            </li>
                        ))}
                    </ul>
                ) : (
                    <ul className="cu-quiet-widget__list">
                        {sortedResults.map((r, i) => {
                            const primPath = typeof r.poiRef === 'string' ? r.poiRef : '';
                            const key = itemKey(r, i);
                            const isActive = activeRouteId === key;
                            const dist = r.distanceMetersActual ?? r.distanceMetersBase;
                            const sec = r.estimatedTimeSecondsActual ?? r.estimatedTimeSecondsBase;
                            const minWalk = Math.max(1, Math.round(sec / 60));
                            const title = displayNameForQuietPoi(r, i);
                            const hideUnreachable = nav.navmeshMode === 'wheelchair';
                            if (hideUnreachable && !r.success) return null;
                            return (
                                <li key={key}>
                                    <button
                                        type="button"
                                        className={`cu-quiet-card${isActive ? ' cu-quiet-card--active' : ''}`}
                                        disabled={!r.success || !primPath}
                                        onClick={() => {
                                            if (r.success && primPath) onItemClick(primPath, key);
                                        }}
                                    >
                                        <div className="cu-quiet-card__icon-wrap">
                                            <div className="cu-quiet-card__icon-circle">
                                                <img src={demoBellSlashUrl} alt="" width={32} height={32} />
                                            </div>
                                        </div>
                                        <div className="cu-quiet-card__body">
                                            <div className="cu-quiet-card__title">{title}</div>
                                            {r.success ? (
                                                <div className="cu-quiet-card__meta">
                                                    <span className="cu-quiet-card__meta-item">
                                                        <img src={demoMapPinUrl} alt="" className="cu-quiet-card__meta-icon" width={16} height={16} />
                                                        {formatDistanceMeters(dist)}
                                                    </span>
                                                    <span className="cu-quiet-card__meta-item">
                                                        <img src={demoClockUrl} alt="" className="cu-quiet-card__meta-icon" width={16} height={16} />
                                                        {t('search.toiletMinAway', { count: minWalk })}
                                                    </span>
                                                </div>
                                            ) : (
                                                <div className="cu-quiet-card__error">{r.error || t('search.toiletUnreachable')}</div>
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
                        className="cu-quiet-widget__sheet-backdrop"
                        aria-label={t('search.quietDismissSheet')}
                        onClick={dismissSheet}
                    />
                    <div className="cu-quiet-widget__sheet" role="region" aria-labelledby="cu-quiet-sheet-title">
                        <div className="cu-quiet-widget__sheet-handle" aria-hidden />
                        <div className="cu-quiet-widget__sheet-head">
                            <h2 id="cu-quiet-sheet-title" className="cu-quiet-widget__sheet-title">
                                {sheetTitle}
                            </h2>
                            <button
                                type="button"
                                className="cu-quiet-widget__sheet-close"
                                onClick={dismissSheet}
                                aria-label={t('people.closePanel')}
                            >
                                <img src={demoCloseXUrl} alt="" className="cu-quiet-widget__sheet-close-img" width={23} height={23} />
                            </button>
                        </div>
                        <div className="cu-quiet-widget__sheet-actions">
                            <button
                                type="button"
                                className={`cu-quiet-widget__btn ${isMoving ? 'cu-quiet-widget__btn--stop' : 'cu-quiet-widget__btn--go'}`}
                                onClick={() => {
                                    if (isMoving) onMoveStop();
                                    else {
                                        enterQuietZoneTrackingScreen();
                                        onMoveStart();
                                    }
                                }}
                            >
                                {!isMoving && (
                                    <img
                                        src={sheetSignpostUrl}
                                        alt=""
                                        className="cu-quiet-widget__btn-lead-icon"
                                        width={20}
                                        height={20}
                                    />
                                )}
                                {isMoving ? t('common.stop') : t('search.toiletGetDirections')}
                            </button>
                            {activePrimPath ? (
                                <button
                                    type="button"
                                    className="cu-quiet-widget__btn cu-quiet-widget__btn--tele"
                                    onClick={() => {
                                        enterQuietZoneTrackingScreen();
                                        onTeleport(activePrimPath);
                                    }}
                                >
                                    {t('search.toiletTeleportThere')}
                                </button>
                            ) : null}
                        </div>
                        <div className="cu-quiet-widget__sheet-info">
                            <div className="cu-quiet-widget__sheet-info-row">
                                <img src={sheetFeeUrl} alt="" className="cu-quiet-widget__sheet-info-icon" width={16} height={16} />
                                <span className="cu-quiet-widget__sheet-info-label">{t('search.toiletInfoFee')}</span>
                                <span className="cu-quiet-widget__sheet-info-value">{t('search.quietInfoFeeValue')}</span>
                            </div>
                            <div className="cu-quiet-widget__sheet-info-row">
                                <img src={sheetWheelchairDetailUrl} alt="" className="cu-quiet-widget__sheet-info-icon" width={16} height={16} />
                                <span className="cu-quiet-widget__sheet-info-label">{t('search.toiletInfoAccessible')}</span>
                                <span className="cu-quiet-widget__sheet-info-value">{t('search.toiletInfoAccessibleYes')}</span>
                            </div>
                            <div className="cu-quiet-widget__sheet-info-row">
                                <img src={sheetSprayUrl} alt="" className="cu-quiet-widget__sheet-info-icon" width={16} height={16} />
                                <span className="cu-quiet-widget__sheet-info-label">{t('search.toiletInfoCleaning')}</span>
                                <span className="cu-quiet-widget__sheet-info-value">{t('search.toiletInfoCleaningValue')}</span>
                            </div>
                        </div>
                    </div>
                </>
            )}
        </div>
    );
};

export default QuietZoneWidget;
