import React, { useCallback, useEffect, useMemo, useRef } from 'react';
import { useTranslation } from 'react-i18next';
import { useControl, useEnvironment, useNavigation, useAppUI } from '../contexts';
import { useModalAccessibility } from '../hooks/useModalAccessibility';
import { useSheetDismissSwipe } from '../hooks/useSheetDismissSwipe';
import '../hooks/sheetDismissSwipe.css';
import { beginBirdEyeCinematicFraming, endBirdEyeCinematicFraming, holdBirdEyeCinematicFraming } from '../birdEyeOverviewMotionStore';
import { sendMessage } from '../messaging';
import { buildPinTeleportPayload } from '../pinTeleport';
import { resetPoiRouteOverlay } from '../poiRouteOverlayReset';
import { beginViewTransition } from '../viewTransition';
import PoiSheetHeaderActions from '../../cu/bookmarks/PoiSheetHeaderActions';
import { BookmarkLocationPinIcon } from '../../cu/bookmarks/BookmarkIcons';
import { GetDirectionsButtonIcon } from './NavigationIcons';
import {
    adHocBookmarkSaveInput,
    adHocLocationLabel,
    adHocSheetTitle,
} from './mapMarkerAdHocPin';
import { RestroomSheetAccessibleIcon } from './RestroomIcons';
import './RestroomWidget.css';

/**
 * Bird's-eye map marker detail — same bottom sheet structure and styles as RestroomWidget POI sheet.
 */
const MapMarkerPoiSheet: React.FC = () => {
    const { t } = useTranslation();
    const ctrl = useControl();
    const nav = useNavigation();
    const appUI = useAppUI();

    const env = useEnvironment();
    const sheet = nav.mapMarkerSheet;
    const close = nav.closeMapMarkerSheet;

    // Bird-eye: pan to this sheet's subject, then cinematic tilt + pin hide
    // (shared begin/end helper — Strict Mode safe restore).
    const sheetVisible = !!sheet;
    useEffect(() => {
        if (!sheetVisible || !sheet) return;
        if (env.currentCamera !== 'bird_eye') return;
        const session = beginBirdEyeCinematicFraming({
            worldPos: sheet.worldPos,
            primPath: sheet.primPath,
            spawnPoint: sheet.spawnPoint,
        });
        return () => {
            endBirdEyeCinematicFraming(session);
        };
    }, [
        sheetVisible,
        env.currentCamera,
        sheet?.id,
        sheet?.worldPos?.x,
        sheet?.worldPos?.y,
        sheet?.worldPos?.z,
        sheet?.primPath,
        sheet?.spawnPoint,
    ]);

    // Bird-eye pin marker lifetime is tied to this sheet. Kit holds the
    // solo pin marker; we clear it whenever the sheet closes WITHOUT
    // committing to directions (X button, external close, teleport path),
    // but NOT when we're transitioning into the directions panel — that
    // path fires `birdEyeRouteRequest` and the RouteComposer takes over
    // the overlay. The ref lets us skip the dismiss in that single case so
    // we don't race the composer's own marker updates.
    //
    // Same lifetime applies to the destination flag we show for navmesh
    // POIs opened from the search list (`useNavmeshPoiTeleport`) — those
    // also push a `set_pin_marker` on Kit at sheet open, so the dismiss
    // path needs to fire for them too.
    const transitioningToDirectionsRef = useRef(false);
    const {
        sheetRef,
        sheetStyle,
        sheetExiting,
        requestClose,
        onSheetAnimationEnd,
        dragBind,
    } = useSheetDismissSwipe({ onClose: close, enabled: sheetVisible });
    useModalAccessibility(sheetRef, { enabled: sheetVisible && !sheetExiting });
    const sheetIsAdHocPin = !!sheet?.isAdHocPin;
    const sheetUsesPinMarker = sheetIsAdHocPin || !!sheet?.useNavmeshPoiTeleport;
    useEffect(() => {
        if (!sheetUsesPinMarker) return;
        return () => {
            if (transitioningToDirectionsRef.current) {
                transitioningToDirectionsRef.current = false;
                return;
            }
            try { sendMessage('birdEyePinDismiss', {}); } catch { /* ignore */ }
        };
    }, [sheetUsesPinMarker]);

    const locationLabel = adHocLocationLabel(sheet);
    const sheetTitle = useMemo(
        () => (sheet ? adHocSheetTitle(sheet, locationLabel, t) : ''),
        [sheet, locationLabel, t],
    );
    const adHocBookmarkInput = useMemo(
        () => (sheet ? adHocBookmarkSaveInput(sheet, locationLabel, t) : undefined),
        [sheet, locationLabel, t],
    );

    const handleTeleport = useCallback(() => {
        if (!sheet) return;
        const { spawnPoint, isAdHocPin, worldPos, isInsideNavmesh, useNavmeshPoiTeleport, primPath } = sheet;
        // Outside-navmesh pins cannot teleport — the player would land in
        // dead geometry with no navmesh to move on. Auto-move via OSM is the
        // only supported flow there (Phase 3c).
        if (isAdHocPin && !isInsideNavmesh) return;
        const navmeshPoiTeleportable = !isAdHocPin && useNavmeshPoiTeleport && !!primPath;
        if (!spawnPoint && !(isAdHocPin && worldPos) && !navmeshPoiTeleportable) return;
        // Teleport path short-circuits the directions route — dismiss search /
        // map sheets + CU chrome, then fade to first person.
        appUI.dismissSearchFlowForTeleport();
        resetPoiRouteOverlay({
            clearPoiRouteState: nav.clearPoiRouteState,
            setBirdEyeRoutePoints: ctrl.setBirdEyeRoutePoints,
        });
        beginViewTransition({
            target: 'firstPerson',
            message: t('streaming.switchingFirstPerson'),
            onFadeOutComplete: () => {
                try {
                    if (isAdHocPin && worldPos) {
                        sendMessage(
                            'pinTeleport',
                            buildPinTeleportPayload(worldPos, { snapToGround: true }),
                        );
                    } else if (spawnPoint) {
                        sendMessage('teleportToSpawnpoint', {
                            spawnpointName: spawnPoint,
                            viewType: 'firstPerson',
                        });
                    } else if (navmeshPoiTeleportable) {
                        // Same bird-eye contract as seatTeleportFromBirdEye:
                        // Kit enters FP (LOD + navmesh) before poiTeleport runs.
                        sendMessage('poiTeleportFromBirdEye', { primPath });
                        env.setCurrentCamera('first_person');
                    }
                } catch {
                    /* ignore */
                }
            },
        });
    }, [sheet, appUI, nav, ctrl, env, t]);

    /** Draw route on the map and open the Directions panel (no auto-move until user starts navigation). */
    const handleGetDirections = useCallback(() => {
        if (!sheet) return;
        const { primPath, id, title, spawnPoint, isAdHocPin, worldPos } = sheet;
        if (isAdHocPin) {
            if (!worldPos) return;
            // Signal the unmount cleanup to skip `birdEyePinDismiss` —
            // the `forceActivatePinRoute` below owns the transition;
            // the `birdEyeRouteRequest` it dispatches hands the overlay
            // off to the RouteComposer which redraws everything.
            transitioningToDirectionsRef.current = true;
            holdBirdEyeCinematicFraming();
            close();
            nav.forceActivatePinRoute({ id, title, worldPos });
            return;
        }
        if (!primPath) return;
        // Navmesh POIs opened from the search list show a pre-route flag
        // pin via `birdEyePinShowAtPrim` (see RestroomWidget /
        // QuietZoneWidget). Skip the unmount-time `birdEyePinDismiss` so
        // it doesn't race with the `birdEyeRouteRequest` Kit is about to
        // turn into the route's destination bubble.
        const useNavmeshPoiTeleport = !!sheet.useNavmeshPoiTeleport;
        transitioningToDirectionsRef.current = true;
        holdBirdEyeCinematicFraming();
        close();
        nav.forceActivatePoiRoute(primPath, id, {
            source: 'mapMarker',
            displayLabel: title,
            birdEyeEndSpawnPoint: spawnPoint || null,
            useNavmeshPoiTeleport,
            worldPos: sheet.worldPos,
        });
    }, [sheet, close, nav]);

    if (!sheet) return null;

    const { spawnPoint, primPath, isAccessible, isAdHocPin, worldPos, isInsideNavmesh, useNavmeshPoiTeleport } = sheet;
    // Teleport only makes sense for "real" POIs (spawnPoint), navmesh POIs
    // with a known prim path (restrooms / quiet zones reached via
    // `poiTeleport`), or pins that landed inside the navmesh. Outside-
    // navmesh pins rely on OSM-bridged auto-move, so the button is hidden
    // in that case.
    const canTeleport = isAdHocPin
        ? !!(isInsideNavmesh && worldPos)
        : Boolean(spawnPoint) || (Boolean(useNavmeshPoiTeleport) && Boolean(primPath));
    // Directions are always offered when we have a destination — Kit's
    // RouteComposer figures out whether the route needs a NavMesh leg,
    // an OSM leg, or a bridge of both, so the web side doesn't care.
    // Navmesh POIs without a spawnpoint (`useNavmeshPoiTeleport`) ship
    // the prim path as `startEndpointPath` in the swap case.
    const canDirections = isAdHocPin
        ? !!worldPos
        : Boolean(primPath);
    const showWheelchairRow = !isAdHocPin && typeof isAccessible === 'boolean';
    const showLocationRow = isAdHocPin && !!locationLabel;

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
                ref={sheetRef}
                className={`cu-restroom-widget__sheet${sheetExiting ? ' cu-sheet-dismiss-swipe--exiting' : ''}`}
                role="region"
                aria-labelledby="cu-map-marker-sheet-title"
                style={{ pointerEvents: 'auto', ...sheetStyle }}
                onAnimationEnd={onSheetAnimationEnd}
            >
                <div className="cu-sheet-dismiss-drag cu-restroom-widget__sheet-drag-chrome" {...dragBind}>
                    <div className="cu-restroom-widget__sheet-handle" aria-hidden />
                    <div
                        className={
                            showLocationRow || isAdHocPin
                                ? 'cu-restroom-widget__sheet-head cu-restroom-widget__sheet-head--with-location'
                                : 'cu-restroom-widget__sheet-head'
                        }
                    >
                        <div className="cu-restroom-widget__sheet-title-block">
                            <h2 id="cu-map-marker-sheet-title" className="cu-restroom-widget__sheet-title">
                                {sheetTitle}
                            </h2>
                            {showLocationRow ? (
                                <div className="cu-restroom-widget__sheet-location">
                                    <BookmarkLocationPinIcon
                                        className="cu-restroom-widget__sheet-location-icon"
                                        width={16}
                                        height={16}
                                        aria-hidden
                                    />
                                    <span>{locationLabel}</span>
                                </div>
                            ) : null}
                        </div>
                        <PoiSheetHeaderActions
                            showBookmark={!!adHocBookmarkInput}
                            bookmarkInput={adHocBookmarkInput}
                            onClose={requestClose}
                            closeAriaLabel={t('people.closePanel')}
                        />
                    </div>
                </div>
                <div className="cu-restroom-widget__sheet-actions">
                    <button
                        type="button"
                        className="cu-primary-pill-btn cu-restroom-widget__btn cu-restroom-widget__btn--go"
                        disabled={!canDirections}
                        onClick={handleGetDirections}
                    >
                        <GetDirectionsButtonIcon aria-hidden />
                        {t('search.toiletGetDirections')}
                    </button>
                    {canTeleport ? (
                        <button type="button" className="cu-outlined-pill-btn cu-restroom-widget__btn cu-restroom-widget__btn--tele" onClick={handleTeleport}>
                            {t('search.toiletTeleportThere')}
                        </button>
                    ) : null}
                </div>
                {showWheelchairRow ? (
                    <div className="cu-restroom-widget__sheet-info">
                        <div className="cu-restroom-widget__sheet-info-row">
                            <RestroomSheetAccessibleIcon aria-hidden />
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
