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
// Hourly estimate chart is paused. Restore VenueMapSensoryEstimateChart from ./sensory when it returns.
import type { VenueMapSensoryKind } from './sensory/types';
import VenueMapSensorySourceDropdown from './VenueMapSensorySourceDropdown';
import type { VenueMapSensorySource } from './VenueMapSensorySourceDropdown';
import './VenueMapSensorySheet.css';

export type { VenueMapSensorySource };

interface VenueMapSensorySheetProps {
    shown: boolean;
    onShownChange: (next: boolean) => void;
    source: VenueMapSensorySource;
    onSourceChange: (next: VenueMapSensorySource) => void;
    /** Dev flag. Off shows Live as a label and hides the period picker. */
    allowTimePeriod?: boolean;
    rangeFrom: string;
    rangeTo: string;
    onRangeChange: (from: string, to: string) => void;
    dayMin: string;
    dayMax: string;
    kind: VenueMapSensoryKind;
    onKindChange: (next: VenueMapSensoryKind) => void;
    onClose: () => void;
}

const VenueMapSensorySheet: React.FC<VenueMapSensorySheetProps> = ({
    shown,
    onShownChange,
    source,
    onSourceChange,
    allowTimePeriod = false,
    rangeFrom,
    rangeTo,
    onRangeChange,
    dayMin,
    dayMax,
    kind,
    onKindChange,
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
                        {allowTimePeriod ? (
                            <VenueMapSensorySourceDropdown source={source} onSourceChange={onSourceChange} />
                        ) : (
                            <div className="vm-sensory-source vm-sensory-live-only">
                                <span className="vm-sensory-live-only-value">
                                    <SettingsEventCalendarIcon />
                                    {t('venueMap.sensoryLive')}
                                </span>
                            </div>
                        )}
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
                    {allowTimePeriod && source === 'range' ? (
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

                    <div className="vm-sensory-card">
                        <div className="vm-sensory-modes" role="group" aria-label={t('venueMap.sensoryData')}>
                            <button
                                type="button"
                                className={`vm-sensory-mode${shown && kind === 'crowd' ? ' vm-sensory-mode--on' : ''}`}
                                aria-pressed={shown && kind === 'crowd'}
                                disabled={!shown}
                                onClick={() => onKindChange('crowd')}
                            >
                                <VenueMapCrowdIcon aria-hidden />
                                <span>{t('venueMap.crowdDensity')}</span>
                            </button>
                            <button
                                type="button"
                                className={`vm-sensory-mode vm-sensory-mode--sound${shown && kind === 'sound' ? ' vm-sensory-mode--on' : ''}`}
                                aria-pressed={shown && kind === 'sound'}
                                disabled={!shown}
                                onClick={() => onKindChange('sound')}
                            >
                                <VenueMapLoudIcon aria-hidden />
                                <span>{t('venueMap.sensorySoundLevel')}</span>
                            </button>
                        </div>
                        {/* Hourly estimate chart paused. Restore VenueMapSensoryEstimateChart here. */}
                    </div>
                </div>
            </div>
        </div>
    );
};

export default VenueMapSensorySheet;
