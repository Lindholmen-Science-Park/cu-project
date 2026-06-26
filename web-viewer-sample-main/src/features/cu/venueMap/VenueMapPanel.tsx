import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import venueMapImgUrl from './assets/venue_map.svg';
import venueMapAccessiblePinUrl from '@icons/venue_map_icons/venue_map_toilet_accessible.svg';
import venueMapUnisexPinUrl from '@icons/venue_map_icons/venue_map_toilet_unisex.svg';
import { SettingsMenuListIcon } from '../controls/settings-icons/SettingsIcons';
import { useModalAccessibility } from '../../streaming/hooks/useModalAccessibility';
import { resolvePoiLocalizedTitle } from '../../streaming/utils/poiLocalizedTitle';
import locationArrowUrl from '@icons/map-markers/location_arrow.svg';
import { VENUE_MAP_CONFIG, venueMapTransformRevision } from './venueMapConfig';
import { mapHeadingToCssRotation, poseToMapHeadingDeg } from './playerMapHeading';
import { placeVenueMapMarkers, placeVenueMapPlayer } from './worldToVenueMap';
import { useVenueMapMarkers } from './useVenueMapMarkers';
import { useVenueMapPlayerLocation } from './useVenueMapPlayerLocation';
import VenueMapPoiSheet from './VenueMapPoiSheet';
import type { VenueMapMarker, VenueMapPinType } from './venueMapTypes';
import './VenueMapPanel.css';

interface VenueMapPanelProps {
    onClose: () => void;
    onBackToMenu: () => void;
}

const PIN_ICON_URL: Record<VenueMapPinType, string> = {
    accessible: venueMapAccessiblePinUrl,
    unisex: venueMapUnisexPinUrl,
};

const VenueMapFilterIcon: React.FC = () => (
    <svg
        className="vm-panel-filter-icon"
        xmlns="http://www.w3.org/2000/svg"
        width="20"
        height="20"
        viewBox="0 0 20 20"
        fill="none"
        aria-hidden
    >
        <path
            d="M2.5 4.5H17.5M5 10H15M7.5 15.5H12.5"
            stroke="currentColor"
            strokeWidth="1.75"
            strokeLinecap="round"
        />
    </svg>
);

const VenueMapPanel: React.FC<VenueMapPanelProps> = ({ onClose, onBackToMenu }) => {
    const { t } = useTranslation();
    const dialogRef = useRef<HTMLDivElement>(null);
    const { markers, originXz, loading, error } = useVenueMapMarkers(true);
    const playerPose = useVenueMapPlayerLocation(true);
    const [selectedPrimPath, setSelectedPrimPath] = useState<string | null>(null);

    const sheetOpen = selectedPrimPath !== null;

    useModalAccessibility(dialogRef, { enabled: !sheetOpen });

    const dismissSheet = useCallback(() => {
        setSelectedPrimPath(null);
    }, []);

    useEffect(() => {
        const onKey = (e: KeyboardEvent) => {
            if (e.key !== 'Escape') return;
            if (selectedPrimPath) {
                dismissSheet();
                e.stopPropagation();
                return;
            }
            onClose();
            e.stopPropagation();
        };
        window.addEventListener('keydown', onKey);
        return () => window.removeEventListener('keydown', onKey);
    }, [onClose, selectedPrimPath, dismissSheet]);

    const transformRevision = venueMapTransformRevision(VENUE_MAP_CONFIG);

    const placements = useMemo(
        () => placeVenueMapMarkers(markers, VENUE_MAP_CONFIG, originXz),
        [markers, originXz, transformRevision],
    );

    const selectedMarker = useMemo((): VenueMapMarker | null => {
        if (!selectedPrimPath) return null;
        return markers.find((m) => m.primPath === selectedPrimPath) ?? null;
    }, [markers, selectedPrimPath]);

    const playerPlacement = useMemo(() => {
        if (!playerPose) return null;
        const { xFrac, yFrac } = placeVenueMapPlayer(
            playerPose.pos.x,
            playerPose.pos.z,
            VENUE_MAP_CONFIG,
            originXz,
        );
        const headingDeg = poseToMapHeadingDeg(playerPose, VENUE_MAP_CONFIG);
        return {
            xFrac,
            yFrac,
            rotationDeg: headingDeg != null ? mapHeadingToCssRotation(headingDeg) : null,
        };
    }, [playerPose, originXz, transformRevision]);

    const liveStatus = loading
        ? t('venueMap.loadingMarkers')
        : error
          ? t('venueMap.markersError')
          : placements.length === 0
            ? t('venueMap.markersEmpty')
            : t('venueMap.markersLoaded', { count: placements.length });

    const pinAriaLabel = (pinType: VenueMapPinType, metadata?: Record<string, unknown>) => {
        const title = resolvePoiLocalizedTitle('restroom', metadata, t);
        if (pinType === 'accessible') {
            return title
                ? t('venueMap.pinAccessibleAria', { name: title })
                : t('venueMap.pinAccessibleGeneric');
        }
        return title
            ? t('venueMap.pinUnisexAria', { name: title })
            : t('venueMap.pinUnisexGeneric');
    };

    const handlePinClick = useCallback((marker: VenueMapMarker, e: React.MouseEvent) => {
        e.stopPropagation();
        setSelectedPrimPath((prev) => (prev === marker.primPath ? null : marker.primPath));
    }, []);

    const handleNavigate = useCallback(() => {
        setSelectedPrimPath(null);
        onClose();
    }, [onClose]);

    return (
        <div
            ref={dialogRef}
            id="cu-venue-map-dialog"
            className="vm-panel-frost"
            role="dialog"
            aria-modal="true"
            aria-labelledby="cu-venue-map-panel-title"
            onClick={onClose}
        >
            <header className="vm-panel-header-bar" onClick={(e) => e.stopPropagation()}>
                <div className="vm-panel-header-inner">
                    <h1 className="vm-panel-title" id="cu-venue-map-panel-title">
                        {t('controls.venueMapTitle')}
                    </h1>
                    <button
                        type="button"
                        className="cu-hamburger cu-settings-header-hamburger"
                        title={t('settings.backToQuickActions')}
                        aria-label={t('settings.backToControlsMenu')}
                        onClick={(e) => {
                            e.stopPropagation();
                            onBackToMenu();
                        }}
                    >
                        <SettingsMenuListIcon />
                    </button>
                </div>
            </header>

            <div className="vm-panel-main" onClick={(e) => e.stopPropagation()}>
                <div className="vm-panel-map-wrap" role="img" aria-label={t('controls.venueMapDescription')}>
                    <img
                        className="vm-panel-map-img"
                        src={venueMapImgUrl}
                        alt=""
                        draggable={false}
                    />
                    {placements.map(({ marker, xFrac, yFrac }) => {
                        const isSelected = selectedPrimPath === marker.primPath;
                        return (
                            <button
                                key={marker.primPath}
                                type="button"
                                className={`vm-panel-pin${isSelected ? ' vm-panel-pin--selected' : ''}`}
                                aria-label={pinAriaLabel(marker.pinType, marker.metadata)}
                                aria-pressed={isSelected}
                                style={{
                                    left: `${xFrac * 100}%`,
                                    top: `${yFrac * 100}%`,
                                }}
                                onClick={(e) => handlePinClick(marker, e)}
                            >
                                <img
                                    className="vm-panel-pin-icon"
                                    src={PIN_ICON_URL[marker.pinType]}
                                    alt=""
                                    draggable={false}
                                />
                            </button>
                        );
                    })}
                    {playerPlacement && (
                        <div
                            className="vm-panel-player-location"
                            role="img"
                            aria-label={t('venueMap.playerLocationAria')}
                            style={{
                                left: `${playerPlacement.xFrac * 100}%`,
                                top: `${playerPlacement.yFrac * 100}%`,
                            }}
                        >
                            <img
                                className="vm-panel-player-location-icon"
                                src={locationArrowUrl}
                                alt=""
                                aria-hidden
                                style={
                                    playerPlacement.rotationDeg != null
                                        ? { transform: `rotate(${playerPlacement.rotationDeg}deg)` }
                                        : undefined
                                }
                                draggable={false}
                            />
                        </div>
                    )}
                </div>
                {(loading || error || placements.length === 0) && (
                    <p className="vm-panel-status" role="status">
                        {liveStatus}
                    </p>
                )}
            </div>

            <footer className="vm-panel-footer" onClick={(e) => e.stopPropagation()}>
                <div
                    className="vm-panel-footer-pill"
                    aria-disabled="true"
                    aria-label={`${t('venueMap.filterBy')}. ${t('venueMap.filterComingSoon')}`}
                >
                    <VenueMapFilterIcon />
                    <span aria-hidden>{t('venueMap.filterBy')}</span>
                </div>
                <div
                    className="vm-panel-footer-pill vm-panel-footer-pill--floor"
                    aria-disabled="true"
                    aria-label={`${t('venueMap.floors')}. ${t('venueMap.floorsComingSoon')}`}
                >
                    <span aria-hidden>{t('venueMap.floors')}</span>
                    <span className="vm-panel-floor-badge" aria-hidden>
                        {t('venueMap.groundFloor')}
                    </span>
                </div>
            </footer>

            {selectedMarker && (
                <VenueMapPoiSheet
                    marker={selectedMarker}
                    onClose={dismissSheet}
                    onNavigate={handleNavigate}
                />
            )}

            <p id="vm-panel-live" className="vm-panel-live" aria-live="polite">
                {liveStatus}
            </p>
        </div>
    );
};

export default VenueMapPanel;
