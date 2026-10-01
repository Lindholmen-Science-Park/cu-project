import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import venueMapImgUrl from './assets/venue_map.svg';
import {
    VenueMapFindOnMapIcon,
    VenueMapSensoryDataIcon,
    venueMapPinAccessibleUrl,
    venueMapPinEmergencyExitUrl,
    venueMapPinKioskUrl,
    venueMapPinQuietUrl,
    venueMapPinTicketOfficeUrl,
    venueMapPinUnisexUrl,
    venueMapPinWomenUrl,
} from './VenueMapIcons';
import { SettingsMenuListIcon } from '../controls/settings-icons/SettingsIcons';
import { useModalAccessibility } from '../../streaming/hooks/useModalAccessibility';
import { PanelQuickLoadingOverlay } from '../../streaming/components/loading';
import { resolvePoiLocalizedTitle } from '../../streaming/utils/poiLocalizedTitle';
import locationArrowUrl from '@icons/figma/location_arrow.svg';
import { VENUE_MAP_CONFIG, venueMapTransformRevision } from './venueMapConfig';
import { mapHeadingToCssRotation, poseToMapHeadingDeg } from './playerMapHeading';
import { placeVenueMapMarkers, placeVenueMapPlayer } from './worldToVenueMap';
import { useVenueMapMarkers } from './useVenueMapMarkers';
import { useVenueMapPlayerLocation } from './useVenueMapPlayerLocation';
import { DEFAULT_VENUE_MAP_FIND_FILTER, filterVenueMapMarkers } from './venueMapFilter';
import VenueMapFindOnMapPanel from './VenueMapFindOnMapPanel';
import VenueMapPoiSheet from './VenueMapPoiSheet';
import VenueMapSensorySheet from './VenueMapSensorySheet';
import {
    VenueMapCrowdDensityMeter,
    VenueMapSensoryStack,
    useVenueMapSensoryOverlay,
} from './sensory';
import {
    formatVenueDay,
    SENSORY_HISTORY_DAYS,
    SENSORY_RANGE_DAYS,
    venueCalendarDay,
} from './sensory/venueDay';
import type { VenueMapSensoryKind } from './sensory/types';
import type { VenueMapFindFilterState, VenueMapMarker, VenueMapPinType } from './venueMapTypes';
import './VenueMapPanel.css';

interface VenueMapPanelProps {
    onClose: () => void;
    onBackToMenu: () => void;
    /** Dev Cameras toggle. Off keeps the sheet on Live, which is the citizen UI. */
    showSensoryTimePeriod?: boolean;
}

const FloorCaretUp: React.FC = () => (
    <svg className="vm-panel-floor-caret" width="12" height="8" viewBox="0 0 24 16" fill="none" aria-hidden>
        <path
            d="M20.296 11.796a1.125 1.125 0 0 1-1.594 0L12 5.094l-6.704 6.702a1.126 1.126 0 1 1-1.594-1.594l7.5-7.5a1.125 1.125 0 0 1 1.594 0l7.5 7.5a1.125 1.125 0 0 1 0 1.594Z"
            fill="#351A84"
        />
    </svg>
);

const FloorCaretDown: React.FC = () => (
    <svg className="vm-panel-floor-caret" width="12" height="8" viewBox="0 0 24 16" fill="none" aria-hidden>
        <path
            d="M3.704 4.204a1.125 1.125 0 0 1 1.594 0L12 10.906l6.704-6.702a1.126 1.126 0 1 1 1.594 1.594l-7.5 7.5a1.125 1.125 0 0 1-1.594 0l-7.5-7.5a1.125 1.125 0 0 1 0-1.594Z"
            fill="#351A84"
        />
    </svg>
);

const PIN_ICON_URL: Record<VenueMapPinType, string> = {
    accessible: venueMapPinAccessibleUrl,
    unisex: venueMapPinUnisexUrl,
    women: venueMapPinWomenUrl,
    quiet: venueMapPinQuietUrl,
    emergencyExit: venueMapPinEmergencyExitUrl,
    kiosk: venueMapPinKioskUrl,
    ticketOffice: venueMapPinTicketOfficeUrl,
};

const VenueMapPanel: React.FC<VenueMapPanelProps> = ({ onClose, onBackToMenu, showSensoryTimePeriod = false }) => {
    const { t, i18n } = useTranslation();
    const dialogRef = useRef<HTMLDivElement>(null);
    const { markers, originXz, loading, error } = useVenueMapMarkers(true);
    const playerPose = useVenueMapPlayerLocation(true);
    const [selectedPrimPath, setSelectedPrimPath] = useState<string | null>(null);
    const [findOnMapOpen, setFindOnMapOpen] = useState(false);
    const [findFilter, setFindFilter] = useState<VenueMapFindFilterState>(DEFAULT_VENUE_MAP_FIND_FILTER);
    const [sensoryActive, setSensoryActive] = useState(false);
    const [sensorySheetOpen, setSensorySheetOpen] = useState(false);
    const [sensorySource, setSensorySource] = useState<'live' | 'range'>('live');
    const [sensoryFrom, setSensoryFrom] = useState(() => venueCalendarDay(1 - SENSORY_RANGE_DAYS));
    const [sensoryTo, setSensoryTo] = useState(() => venueCalendarDay(0));
    const [sensoryKind, setSensoryKind] = useState<VenueMapSensoryKind>('crowd');
    const { sensoryState, layersLoading } = useVenueMapSensoryOverlay({
        enabled: sensoryActive,
        source: sensorySource,
        from: sensoryFrom,
        to: sensoryTo,
        hour: null,
    });
    const sensoryLayers = useMemo(() => {
        const wanted = sensoryKind === 'sound' ? 'camera_sound_level' : 'camera_crowd_density';
        return sensoryState?.layers.filter((layer) => layer.kind === wanted) ?? [];
    }, [sensoryState, sensoryKind]);

    const changeSensorySource = useCallback((next: 'live' | 'range') => {
        setSensorySource(next);
    }, []);

    useEffect(() => {
        if (!showSensoryTimePeriod && sensorySource !== 'live') {
            setSensorySource('live');
        }
    }, [showSensoryTimePeriod, sensorySource]);

    const sheetOpen = selectedPrimPath !== null;
    const overlayOpen = findOnMapOpen || sheetOpen || sensorySheetOpen;

    useModalAccessibility(dialogRef, { enabled: !overlayOpen });

    const dismissSheet = useCallback(() => {
        setSelectedPrimPath(null);
    }, []);

    const closeFindOnMap = useCallback(() => {
        setFindOnMapOpen(false);
    }, []);

    const openSensorySheet = useCallback(() => {
        setFindOnMapOpen(false);
        setSelectedPrimPath(null);
        setSensorySheetOpen(true);
    }, []);

    const closeSensorySheet = useCallback(() => {
        setSensorySheetOpen(false);
    }, []);

    const setSensoryLive = useCallback((next: boolean) => {
        setSensoryActive(next);
        if (next) {
            setSelectedPrimPath(null);
        }
    }, []);

    useEffect(() => {
        const onKey = (e: KeyboardEvent) => {
            if (e.key !== 'Escape') return;
            // Find panel owns Escape (swipe-dismiss exit); do not unmount it here.
            if (findOnMapOpen || sensorySheetOpen) {
                e.stopPropagation();
                return;
            }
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
    }, [onClose, selectedPrimPath, dismissSheet, findOnMapOpen, sensorySheetOpen]);

    const transformRevision = venueMapTransformRevision(VENUE_MAP_CONFIG);

    const visibleMarkers = useMemo(
        () => filterVenueMapMarkers(markers, findFilter),
        [markers, findFilter],
    );

    const placements = useMemo(
        () => placeVenueMapMarkers(visibleMarkers, VENUE_MAP_CONFIG, originXz),
        [visibleMarkers, originXz, transformRevision],
    );

    const selectedMarker = useMemo((): VenueMapMarker | null => {
        if (!selectedPrimPath) return null;
        return markers.find((m) => m.primPath === selectedPrimPath) ?? null;
    }, [markers, selectedPrimPath]);

    const playerPlacement = useMemo(() => {
        if (!playerPose) return null;
        const placed = placeVenueMapPlayer(
            playerPose.pos.x,
            playerPose.pos.z,
            VENUE_MAP_CONFIG,
            originXz,
        );
        if (!placed) return null;
        const headingDeg = poseToMapHeadingDeg(playerPose, VENUE_MAP_CONFIG);
        return {
            xFrac: placed.xFrac,
            yFrac: placed.yFrac,
            rotationDeg: headingDeg != null ? mapHeadingToCssRotation(headingDeg) : null,
        };
    }, [playerPose, originXz, transformRevision]);

    const liveStatus = sensoryActive
        ? sensorySource === 'range'
            ? t(sensoryKind === 'sound' ? 'venueMap.sensoryActiveSoundPeriod' : 'venueMap.sensoryActiveCrowdPeriod', {
                from: formatVenueDay(sensoryFrom, i18n.language),
                to: formatVenueDay(sensoryTo, i18n.language),
            })
            : t(sensoryKind === 'sound' ? 'venueMap.sensoryActiveSoundLive' : 'venueMap.sensoryActiveLive')
        : loading
          ? t('venueMap.loadingMarkers')
          : error
            ? t('venueMap.markersError')
            : placements.length === 0
              ? t('venueMap.markersEmpty')
              : t('venueMap.markersLoaded', { count: placements.length });

    const pinAriaLabel = (marker: VenueMapMarker) => {
        const title = resolvePoiLocalizedTitle(marker.poiType, marker.metadata, t);
        if (marker.pinType === 'quiet') {
            return title
                ? t('venueMap.pinQuietAria', { name: title })
                : t('venueMap.pinQuietGeneric');
        }
        if (marker.pinType === 'accessible') {
            return title
                ? t('venueMap.pinAccessibleAria', { name: title })
                : t('venueMap.pinAccessibleGeneric');
        }
        if (marker.pinType === 'women') {
            return title
                ? t('venueMap.pinWomenAria', { name: title })
                : t('venueMap.pinWomenGeneric');
        }
        if (marker.pinType === 'unisex') {
            return title
                ? t('venueMap.pinUnisexAria', { name: title })
                : t('venueMap.pinUnisexGeneric');
        }
        if (marker.pinType === 'emergencyExit') {
            return title
                ? t('venueMap.pinEmergencyExitAria', { name: title })
                : t('venueMap.pinEmergencyExitGeneric');
        }
        if (marker.pinType === 'kiosk') {
            return title
                ? t('venueMap.pinKioskAria', { name: title })
                : t('venueMap.pinKioskGeneric');
        }
        if (marker.pinType === 'ticketOffice') {
            return title
                ? t('venueMap.pinTicketOfficeAria', { name: title })
                : t('venueMap.pinTicketOfficeGeneric');
        }
        return t('venueMap.pinUnisexGeneric');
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
                    <div className="vm-panel-header-actions">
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
                        <button
                            type="button"
                            className="vm-panel-floor-btn"
                            aria-label={`${t('venueMap.floors')}. ${t('venueMap.floorsComingSoon')}`}
                            aria-disabled="true"
                            disabled
                        >
                            <FloorCaretUp />
                            <span className="vm-panel-floor-copy">
                                <span className="vm-panel-floor-label">{t('venueMap.floorLabel')}</span>
                                <span className="vm-panel-floor-value">{t('venueMap.groundFloor')}</span>
                            </span>
                            <FloorCaretDown />
                        </button>
                    </div>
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
                    {sensoryActive && sensoryLayers.length ? (
                        <VenueMapSensoryStack layers={sensoryLayers} originXz={originXz} />
                    ) : null}
                    {!sensoryActive && placements.map(({ marker, xFrac, yFrac }) => {
                        const isSelected = selectedPrimPath === marker.primPath;
                        return (
                            <button
                                key={marker.primPath}
                                type="button"
                                className={`vm-panel-pin${isSelected ? ' vm-panel-pin--selected' : ''}`}
                                aria-label={pinAriaLabel(marker)}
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
                <p
                    className={`vm-panel-status${
                        !(sensoryActive || loading || error || placements.length === 0)
                            ? ' vm-panel-status--hidden'
                            : ''
                    }`}
                    role="status"
                    aria-hidden={!(sensoryActive || loading || error || placements.length === 0)}
                >
                    {liveStatus}
                </p>
            </div>

            <div className="vm-crowd-meter-wrap" aria-hidden={!(sensoryActive && !sensorySheetOpen)}>
                <VenueMapCrowdDensityMeter
                    kind={sensoryKind}
                    className={sensoryActive && !sensorySheetOpen ? undefined : 'vm-crowd-meter--hidden'}
                    onOpen={sensoryActive && !sensorySheetOpen ? openSensorySheet : undefined}
                />
            </div>

            <footer className="vm-panel-footer" onClick={(e) => e.stopPropagation()}>
                <button
                    type="button"
                    className="vm-panel-action-btn"
                    onClick={() => {
                        setSensorySheetOpen(false);
                        setFindOnMapOpen(true);
                    }}
                >
                    <VenueMapFindOnMapIcon width={24} height={24} aria-hidden />
                    <span>{t('venueMap.findOnMap')}</span>
                </button>
                <button
                    type="button"
                    className={`vm-panel-action-btn${sensoryActive ? ' vm-panel-action-btn--active' : ''}`}
                    aria-label={t('venueMap.sensoryData')}
                    aria-pressed={sensoryActive}
                    aria-expanded={sensorySheetOpen}
                    onClick={openSensorySheet}
                >
                    <VenueMapSensoryDataIcon width={24} height={24} aria-hidden />
                    <span>{t('venueMap.sensoryData')}</span>
                </button>
            </footer>

            {findOnMapOpen && (
                <VenueMapFindOnMapPanel
                    filter={findFilter}
                    onFilterChange={setFindFilter}
                    onClose={closeFindOnMap}
                />
            )}

            {sensorySheetOpen && (
                <VenueMapSensorySheet
                    shown={sensoryActive}
                    onShownChange={setSensoryLive}
                    source={sensorySource}
                    onSourceChange={changeSensorySource}
                    allowTimePeriod={showSensoryTimePeriod}
                    rangeFrom={sensoryFrom}
                    rangeTo={sensoryTo}
                    onRangeChange={(from, to) => {
                        setSensoryFrom(from);
                        setSensoryTo(to);
                    }}
                    dayMin={venueCalendarDay(-SENSORY_HISTORY_DAYS)}
                    dayMax={venueCalendarDay(0)}
                    kind={sensoryKind}
                    onKindChange={setSensoryKind}
                    onClose={closeSensorySheet}
                />
            )}

            {selectedMarker && !findOnMapOpen && !sensoryActive && (
                <VenueMapPoiSheet
                    marker={selectedMarker}
                    onClose={dismissSheet}
                    onNavigate={handleNavigate}
                />
            )}

            <p id="vm-panel-live" className="vm-panel-live" aria-live="polite">
                {liveStatus}
            </p>

            <PanelQuickLoadingOverlay
                active={layersLoading}
                message={t('venueMap.sensoryLoading')}
            />
        </div>
    );
};

export default VenueMapPanel;
