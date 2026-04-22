import React, { useCallback, useEffect, useRef } from 'react';
import { useTranslation } from 'react-i18next';
import { useControl, useEnvironment, useNavigation } from '../contexts';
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

    const env = useEnvironment();
    const sheet = nav.mapMarkerSheet;
    const close = nav.closeMapMarkerSheet;

    // Bird-eye cinematic tilt while the small POI sheet is open — same
    // contract as the Directions panel. Restored on close.
    const sheetVisible = !!sheet;
    useEffect(() => {
        if (!sheetVisible) return;
        if (env.currentCamera !== 'bird_eye') return;
        try { sendMessage('birdEyeFrameTarget', {}); } catch { /* ignore */ }
        return () => {
            try { sendMessage('birdEyeFrameRestore', {}); } catch { /* ignore */ }
        };
    }, [sheetVisible, env.currentCamera]);

    // Bird-eye pin marker lifetime is tied to this sheet. Kit holds the
    // solo pin marker + (for outside pins) an OSM preview that gets
    // populated when `birdEyeRouteRequest` fires on "Get directions".
    // We want to clear both whenever the sheet closes WITHOUT committing
    // to directions (X button, external close, teleport path), but NOT
    // when we're transitioning into the directions panel — that path
    // fires `birdEyeRouteRequest` which must own the OSM segment Kit
    // just set. The ref lets us skip the dismiss in that single case.
    const transitioningToDirectionsRef = useRef(false);
    const sheetIsAdHocPin = !!sheet?.isAdHocPin;
    useEffect(() => {
        if (!sheetIsAdHocPin) return;
        return () => {
            if (transitioningToDirectionsRef.current) {
                transitioningToDirectionsRef.current = false;
                return;
            }
            try { sendMessage('birdEyePinDismiss', {}); } catch { /* ignore */ }
        };
    }, [sheetIsAdHocPin]);

    const handleTeleport = useCallback(() => {
        if (!sheet) return;
        const { spawnPoint, isAdHocPin, worldPos, isInsideNavmesh } = sheet;
        // Outside-navmesh pins cannot teleport — the player would land in
        // dead geometry with no navmesh to move on. Auto-move via OSM is the
        // only supported flow there (Phase 3c).
        if (isAdHocPin && !isInsideNavmesh) return;
        if (!spawnPoint && !(isAdHocPin && worldPos)) return;
        // Teleport path short-circuits the directions route — the sheet
        // unmount cleanup fires `birdEyePinDismiss` automatically, which
        // drops the pin marker + OSM preview before the view transition.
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
                    if (isAdHocPin && worldPos) {
                        sendMessage('pinTeleport', {
                            x: worldPos.x,
                            y: worldPos.y,
                            z: worldPos.z,
                            viewType: 'firstPerson',
                        });
                    } else if (spawnPoint) {
                        sendMessage('teleportToSpawnpoint', {
                            spawnpointName: spawnPoint,
                            viewType: 'firstPerson',
                        });
                    }
                } catch {
                    /* ignore */
                }
            },
        });
    }, [sheet, close, nav, ctrl, t]);

    /** Draw route on the map and open the Directions panel (no auto-move until user starts navigation). */
    const handleGetDirections = useCallback(() => {
        if (!sheet) return;
        const { primPath, id, title, spawnPoint, isAdHocPin, worldPos, isInsideNavmesh, osmCoords, entranceName } = sheet;
        if (isAdHocPin) {
            if (!worldPos) return;
            // Signal the unmount cleanup to skip `birdEyePinDismiss` —
            // the `forceActivatePinRoute` below owns the transition and
            // the `birdEyeRouteRequest` it dispatches must not race
            // with a pin-dismiss clearing the OSM segment Kit just set.
            transitioningToDirectionsRef.current = true;
            close();
            nav.forceActivatePinRoute({
                id,
                title,
                worldPos,
                isInsideNavmesh: !!isInsideNavmesh,
                osmCoords: osmCoords ?? null,
                entranceName: entranceName ?? null,
            });
            return;
        }
        if (!primPath) return;
        close();
        nav.forceActivatePoiRoute(primPath, id, {
            source: 'mapMarker',
            displayLabel: title,
            birdEyeEndSpawnPoint: spawnPoint || null,
        });
    }, [sheet, close, nav]);

    if (!sheet) return null;

    const { title, spawnPoint, primPath, isAccessible, isAdHocPin, worldPos, isInsideNavmesh } = sheet;
    // Teleport only makes sense for "real" POIs (spawnPoint) or for pins
    // that landed inside the navmesh. Outside-navmesh pins rely on
    // OSM-bridged auto-move, so the button is hidden in that case.
    const canTeleport = isAdHocPin
        ? !!(isInsideNavmesh && worldPos)
        : Boolean(spawnPoint);
    // Outside-navmesh pins route through OSM auto-move (Phase 3c) — the
    // directions panel Start button dispatches `mapMarkerDirectionsStart`
    // with `osmCoords` + `startSpawnPoint` (entranceName), and Kit drives
    // the player on the OSM polyline via the existing PointClickAutoMover.
    const canDirections = isAdHocPin
        ? !!worldPos
        : Boolean(primPath);
    const showWheelchairRow = !isAdHocPin && typeof isAccessible === 'boolean';

    return (
        <div
            className="cu-restroom-widget cu-restroom-widget--sheet-open"
            role="dialog"
            aria-modal="true"
            aria-labelledby="cu-map-marker-sheet-title"
            // The shared `.cu-restroom-widget` rule covers the whole viewport
            // (position: fixed; inset: 0) which is correct for the full
            // restroom panel but blocks bird-eye drag-pan above the bottom
            // sheet here. Make the root inert and re-enable pointer events on
            // just the sheet below so taps on the X button still work.
            style={{ background: 'transparent', zIndex: 1200, pointerEvents: 'none' }}
        >
            {/* No backdrop — tap-outside-to-close would block bird-eye drag-pan on the area
                above the sheet. User dismisses via the visible X button in the sheet header. */}
            <div
                className="cu-restroom-widget__sheet"
                role="region"
                aria-labelledby="cu-map-marker-sheet-title"
                style={{ pointerEvents: 'auto' }}
            >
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
