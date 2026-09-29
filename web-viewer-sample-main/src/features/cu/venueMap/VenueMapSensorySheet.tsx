import React, { useEffect, useId } from 'react';
import { useTranslation } from 'react-i18next';
import { LayersIcon } from '@icons/FigmaIcons';
import { VenueMapCrowdIcon, VenueMapLoudIcon } from './VenueMapIcons';
import PanelCloseButton from '../controls/PanelCloseButton';
import SettingsTrackSwitch from '../controls/SettingsPanel/components/SettingsTrackSwitch';
import { SettingsEventCalendarIcon } from '../controls/settings-icons/SettingsIcons';
import { useModalAccessibility } from '../../streaming/hooks/useModalAccessibility';
import { useSheetDismissSwipe } from '../../streaming/hooks/useSheetDismissSwipe';
import '../../streaming/hooks/sheetDismissSwipe.css';
import { clampVenueRange, SENSORY_HISTORY_DAYS, SENSORY_RANGE_DAYS } from './sensory/venueDay';
import VenueMapSensorySourceDropdown from './VenueMapSensorySourceDropdown';
import type { VenueMapSensorySource } from './VenueMapSensorySourceDropdown';
import './VenueMapSensorySheet.css';

export type { VenueMapSensorySource };

interface VenueMapSensorySheetProps {
    shown: boolean;
    onShownChange: (next: boolean) => void;
    source: VenueMapSensorySource;
    onSourceChange: (next: VenueMapSensorySource) => void;
    rangeFrom: string;
    rangeTo: string;
    onRangeChange: (from: string, to: string) => void;
    dayMin: string;
    dayMax: string;
    onClose: () => void;
}

const VenueMapSensorySheet: React.FC<VenueMapSensorySheetProps> = ({
    shown,
    onShownChange,
    source,
    onSourceChange,
    rangeFrom,
    rangeTo,
    onRangeChange,
    dayMin,
    dayMax,
    onClose,
}) => {
    const { t } = useTranslation();
    const titleId = useId();
    const fromInputId = useId();
    const toInputId = useId();
    const showSwitchId = useId();

    const {
        sheetRef,
        sheetStyle,
        sheetExiting,
        requestClose,
        onSheetAnimationEnd,
        dragBind,
    } = useSheetDismissSwipe({ onClose, enabled: true });

    useModalAccessibility(sheetRef, { enabled: !sheetExiting });

    useEffect(() => {
        const onKey = (e: KeyboardEvent) => {
            if (e.key !== 'Escape') return;
            requestClose();
            e.stopPropagation();
        };
        window.addEventListener('keydown', onKey);
        return () => window.removeEventListener('keydown', onKey);
    }, [requestClose]);

    return (
        <div className="vm-sensory-host">
            <button
                type="button"
                className="vm-sensory-backdrop"
                aria-label={t('venueMap.sensoryClose')}
                onClick={requestClose}
            />
            <div
                ref={sheetRef}
                className={`vm-sensory-sheet${sheetExiting ? ' cu-sheet-dismiss-swipe--exiting' : ''}`}
                style={sheetStyle}
                role="dialog"
                aria-modal="true"
                aria-labelledby={titleId}
                onAnimationEnd={onSheetAnimationEnd}
                onClick={(e) => e.stopPropagation()}
            >
                <div className="cu-sheet-dismiss-drag vm-sensory-drag-chrome" {...dragBind}>
                    <div className="vm-sensory-handle" aria-hidden />
                    <div className="vm-sensory-header">
                        <div className="vm-sensory-title-group">
                            <LayersIcon className="vm-sensory-title-icon" width={24} height={24} aria-hidden />
                            <h2 className="vm-sensory-title" id={titleId}>
                                {t('venueMap.sensoryData')}
                            </h2>
                        </div>
                        <PanelCloseButton
                            onClick={requestClose}
                            ariaLabel={t('venueMap.sensoryClose')}
                        />
                    </div>
                </div>

                <div className="vm-sensory-body">
                    <div className="vm-sensory-toolbar">
                        <VenueMapSensorySourceDropdown source={source} onSourceChange={onSourceChange} />
                        <div className="vm-sensory-show">
                            <span className="vm-sensory-show-state" aria-hidden>
                                {shown ? t('common.on') : t('common.off')}
                            </span>
                            <SettingsTrackSwitch
                                id={showSwitchId}
                                label={t('venueMap.sensoryShowOnMap')}
                                checked={shown}
                                onChange={onShownChange}
                            />
                        </div>
                    </div>
                    {source === 'range' ? (
                        <>
                        <div className="vm-sensory-day-fields">
                            <div className="vm-sensory-day-field">
                                <label className="vm-sensory-day-label" htmlFor={fromInputId}>
                                    {t('venueMap.sensoryFrom')}
                                </label>
                                <div className="vm-sensory-day-control">
                                    <input
                                        id={fromInputId}
                                        className="vm-sensory-day-input"
                                        type="date"
                                        value={rangeFrom}
                                        min={dayMin}
                                        max={dayMax}
                                        onChange={(event) => {
                                            const next = event.target.value;
                                            if (!next) return;
                                            const clamped = clampVenueRange(next, rangeTo, 'from');
                                            onRangeChange(clamped.from, clamped.to);
                                        }}
                                    />
                                    <SettingsEventCalendarIcon className="vm-sensory-day-calendar" width={14} height={16} aria-hidden />
                                </div>
                            </div>
                            <div className="vm-sensory-day-field">
                                <label className="vm-sensory-day-label" htmlFor={toInputId}>
                                    {t('venueMap.sensoryTo')}
                                </label>
                                <div className="vm-sensory-day-control">
                                    <input
                                        id={toInputId}
                                        className="vm-sensory-day-input"
                                        type="date"
                                        value={rangeTo}
                                        min={dayMin}
                                        max={dayMax}
                                        onChange={(event) => {
                                            const next = event.target.value;
                                            if (!next) return;
                                            const clamped = clampVenueRange(rangeFrom, next, 'to');
                                            onRangeChange(clamped.from, clamped.to);
                                        }}
                                    />
                                    <SettingsEventCalendarIcon className="vm-sensory-day-calendar" width={14} height={16} aria-hidden />
                                </div>
                            </div>
                        </div>
                        <p className="vm-sensory-period-hint">
                            {t('venueMap.sensoryPeriodHint', {
                                span: SENSORY_RANGE_DAYS,
                                days: SENSORY_HISTORY_DAYS,
                            })}
                        </p>
                        </>
                    ) : null}

                    <div className="vm-sensory-modes" role="group" aria-label={t('venueMap.sensoryData')}>
                        <button
                            type="button"
                            className={`vm-sensory-mode${shown ? ' vm-sensory-mode--on' : ''}`}
                            aria-pressed={shown}
                            disabled={!shown}
                            onClick={() => onShownChange(true)}
                        >
                            <VenueMapCrowdIcon aria-hidden />
                            <span>{t('venueMap.crowdDensity')}</span>
                        </button>
                        <button
                            type="button"
                            className="vm-sensory-mode"
                            disabled
                        >
                            <VenueMapLoudIcon aria-hidden />
                            <span>{t('venueMap.sensorySoundLevel')}</span>
                        </button>
                    </div>
                </div>
            </div>
        </div>
    );
};

export default VenueMapSensorySheet;
