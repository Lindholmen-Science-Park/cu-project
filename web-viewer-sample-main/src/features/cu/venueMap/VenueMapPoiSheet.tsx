import React, { useCallback, useEffect, useMemo, useRef } from 'react';
import { useTranslation } from 'react-i18next';
import PoiSheetHeaderActions from '../bookmarks/PoiSheetHeaderActions';
import type { BookmarkSaveInput } from '../bookmarks/bookmarkTypes';
import PoiMetadataRows from '../widgets/PoiMetadataRows';
import { useControl, useEnvironment, useNavigation } from '../../streaming/contexts';
import { useModalAccessibility } from '../../streaming/hooks/useModalAccessibility';
import { resolvePoiLocalizedTitle } from '../../streaming/utils/poiLocalizedTitle';
import { GetDirectionsButtonIcon } from '../../streaming/widgets/NavigationIcons';
import type { VenueMapMarker } from './venueMapTypes';
import {
    onVenueMapSheetCloseBirdEye,
    onVenueMapSheetOpenBirdEye,
    runVenueMapGetDirections,
    runVenueMapTeleport,
} from './venueMapPoiNavigation';
import '../../streaming/widgets/RestroomWidget.css';

interface VenueMapPoiSheetProps {
    marker: VenueMapMarker;
    onClose: () => void;
    onNavigate: () => void;
}

const VenueMapPoiSheet: React.FC<VenueMapPoiSheetProps> = ({ marker, onClose, onNavigate }) => {
    const { t } = useTranslation();
    const nav = useNavigation();
    const env = useEnvironment();
    const ctrl = useControl();
    const sheetRef = useRef<HTMLDivElement>(null);
    const transitioningToDirectionsRef = useRef(false);

    const isBirdEye = env.currentCamera === 'bird_eye';

    useModalAccessibility(sheetRef, { enabled: true });

    useEffect(() => {
        if (!isBirdEye) return undefined;
        onVenueMapSheetOpenBirdEye(marker);
        return () => {
            if (transitioningToDirectionsRef.current) {
                transitioningToDirectionsRef.current = false;
                return;
            }
            onVenueMapSheetCloseBirdEye();
        };
    }, [isBirdEye, marker.primPath]);

    const title = useMemo(() => {
        const localized = resolvePoiLocalizedTitle(marker.poiType, marker.metadata, t);
        if (localized) return localized;
        if (marker.poiType === 'quiet_zone') return t('search.findQuietArea');
        if (marker.poiType === 'exit') return t('search.poiNameEmergencyExit');
        if (marker.poiType === 'kiosk') return t('search.poiNameKiosk');
        if (marker.poiType === 'ticket_office') return t('search.poiNameTicketOffice');
        return t('search.findToilet');
    }, [marker.poiType, marker.metadata, t]);

    const bookmarkInput = useMemo((): BookmarkSaveInput => {
        const md = marker.metadata;
        const xformId = marker.poiId || marker.primPath.split('/').pop() || undefined;
        return {
            defaultName: title,
            poiType: marker.poiType,
            primPath: marker.primPath,
            xformId,
            metadata: md,
            displayName: title,
        };
    }, [marker, title]);

    const navCtx = useMemo(
        () => ({
            t,
            currentCamera: env.currentCamera,
            handlePoiGetDirections: nav.handlePoiGetDirections,
            forceActivatePoiRoute: nav.forceActivatePoiRoute,
            handlePoiTeleport: nav.handlePoiTeleport,
            clearPoiRouteState: nav.clearPoiRouteState,
            setBirdEyeRoutePoints: ctrl.setBirdEyeRoutePoints,
        }),
        [t, env.currentCamera, nav, ctrl.setBirdEyeRoutePoints],
    );

    const handleGetDirections = useCallback(() => {
        if (isBirdEye) {
            transitioningToDirectionsRef.current = true;
        }
        runVenueMapGetDirections(marker, title, navCtx);
        onNavigate();
    }, [isBirdEye, marker, title, navCtx, onNavigate]);

    const handleTeleport = useCallback(() => {
        runVenueMapTeleport(marker, navCtx);
        onNavigate();
    }, [marker, navCtx, onNavigate]);

    return (
        <div
            className="cu-restroom-widget cu-restroom-widget--sheet-open cu-poi-sheet-host vm-poi-sheet-host"
            role="presentation"
            onClick={(e) => e.stopPropagation()}
        >
            <button
                type="button"
                className="cu-restroom-widget__sheet-backdrop"
                aria-label={t('search.toiletDismissSheet')}
                onClick={(e) => {
                    e.stopPropagation();
                    onClose();
                }}
            />
            <div
                ref={sheetRef}
                className="cu-restroom-widget__sheet"
                role="dialog"
                aria-modal="true"
                aria-labelledby="cu-venue-map-poi-sheet-title"
            >
                <div className="cu-restroom-widget__sheet-handle" aria-hidden />
                <div className="cu-restroom-widget__sheet-head">
                    <h2 id="cu-venue-map-poi-sheet-title" className="cu-restroom-widget__sheet-title">
                        {title}
                    </h2>
                    <PoiSheetHeaderActions
                        bookmarkInput={bookmarkInput}
                        onClose={onClose}
                        closeAriaLabel={t('people.closePanel')}
                    />
                </div>
                <div className="cu-restroom-widget__sheet-actions">
                    <button
                        type="button"
                        className="cu-primary-pill-btn cu-restroom-widget__btn cu-restroom-widget__btn--go"
                        onClick={handleGetDirections}
                    >
                        <GetDirectionsButtonIcon aria-hidden />
                        {t('search.toiletGetDirections')}
                    </button>
                    {marker.primPath ? (
                        <button
                            type="button"
                            className="cu-outlined-pill-btn cu-restroom-widget__btn cu-restroom-widget__btn--tele"
                            onClick={handleTeleport}
                        >
                            {t('search.toiletTeleportThere')}
                        </button>
                    ) : null}
                </div>
                <PoiMetadataRows poiType={marker.poiType} metadata={marker.metadata} variant="sheet" />
            </div>
        </div>
    );
};

export default VenueMapPoiSheet;
