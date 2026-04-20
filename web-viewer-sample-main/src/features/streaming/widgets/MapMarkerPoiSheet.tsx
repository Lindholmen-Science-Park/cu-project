import React, { useCallback } from 'react';
import { useTranslation } from 'react-i18next';
import { useControl, useNavigation } from '../contexts';
import { sendMessage } from '../messaging';
import { beginViewTransition } from '../viewTransition';
import closeXUrl from './restroom-icons/close-x.svg';
import sheetSignpostUrl from './restroom-icons/sheet-signpost.svg';
import sheetWheelchairDetailUrl from './restroom-icons/sheet-wheelchair-detail.svg';
import './RestroomWidget.css';

/**
 * Bird's-eye map marker detail — same bottom sheet structure and styles as RestroomWidget POI sheet.
 */
const MapMarkerPoiSheet: React.FC = () => {
    const { t } = useTranslation();
    const ctrl = useControl();
    const nav = useNavigation();

    const sheet = nav.mapMarkerSheet;
    const close = nav.closeMapMarkerSheet;

    const handleTeleport = useCallback(() => {
        if (!sheet?.spawnPoint) return;
        const { spawnPoint } = sheet;
        close();
        nav.clearPoiRouteState();
        ctrl.setBirdEyeRoutePoints(null);
        try { sendMessage('navmeshRouteStop', { routeId: 'poi_nav' }); } catch {}
        try { sendMessage('birdEyeRouteClear', {}); } catch {}
        beginViewTransition({
            target: 'firstPerson',
            message: t('streaming.switchingFirstPerson'),
            onFadeOutComplete: () => {
                try {
                    sendMessage('teleportToSpawnpoint', {
                        spawnpointName: spawnPoint,
                        viewType: 'firstPerson',
                    });
                } catch {
                    /* ignore */
                }
            },
        });
    }, [sheet, close, nav, ctrl, t]);

    /** Draw route on the map and open the Directions panel (no auto-move until user starts navigation). */
    const handleGetDirections = useCallback(() => {
        if (!sheet?.primPath) return;
        const { primPath, id, title, spawnPoint } = sheet;
        close();
        nav.forceActivatePoiRoute(primPath, id, {
            source: 'mapMarker',
            displayLabel: title,
            birdEyeEndSpawnPoint: spawnPoint || null,
        });
    }, [sheet, close, nav]);

    if (!sheet) return null;

    const { title, spawnPoint, primPath, isAccessible } = sheet;
    const canTeleport = Boolean(spawnPoint);
    const canDirections = Boolean(primPath);
    const showWheelchairRow = typeof isAccessible === 'boolean';

    return (
        <div
            className="cu-restroom-widget cu-restroom-widget--sheet-open"
            role="dialog"
            aria-modal="true"
            aria-labelledby="cu-map-marker-sheet-title"
            style={{ background: 'transparent', zIndex: 1200 }}
        >
            <button type="button" className="cu-restroom-widget__sheet-backdrop" aria-label={t('people.closePanel')} onClick={close} />
            <div className="cu-restroom-widget__sheet" role="region" aria-labelledby="cu-map-marker-sheet-title">
                <div className="cu-restroom-widget__sheet-handle" aria-hidden />
                <div className="cu-restroom-widget__sheet-head">
                    <h2 id="cu-map-marker-sheet-title" className="cu-restroom-widget__sheet-title">
                        {title}
                    </h2>
                    <button type="button" className="cu-restroom-widget__sheet-close" onClick={close} aria-label={t('people.closePanel')}>
                        <img src={closeXUrl} alt="" className="cu-restroom-widget__sheet-close-img" width={23} height={23} />
                    </button>
                </div>
                <div className="cu-restroom-widget__sheet-actions">
                    <button
                        type="button"
                        className="cu-restroom-widget__btn cu-restroom-widget__btn--go"
                        disabled={!canDirections}
                        onClick={handleGetDirections}
                    >
                        <img src={sheetSignpostUrl} alt="" className="cu-restroom-widget__btn-lead-icon" width={20} height={20} />
                        {t('search.toiletGetDirections')}
                    </button>
                    {canTeleport ? (
                        <button type="button" className="cu-restroom-widget__btn cu-restroom-widget__btn--tele" onClick={handleTeleport}>
                            {t('search.toiletTeleportThere')}
                        </button>
                    ) : null}
                </div>
                {showWheelchairRow ? (
                    <div className="cu-restroom-widget__sheet-info">
                        <div className="cu-restroom-widget__sheet-info-row">
                            <img src={sheetWheelchairDetailUrl} alt="" className="cu-restroom-widget__sheet-info-icon" width={16} height={16} />
                            <span className="cu-restroom-widget__sheet-info-label">{t('search.toiletInfoAccessible')}</span>
                            <span className="cu-restroom-widget__sheet-info-value">
                                {isAccessible ? t('search.toiletInfoAccessibleYes') : t('search.toiletInfoAccessibleNo')}
                            </span>
                        </div>
                    </div>
                ) : null}
            </div>
        </div>
    );
};

export default MapMarkerPoiSheet;
