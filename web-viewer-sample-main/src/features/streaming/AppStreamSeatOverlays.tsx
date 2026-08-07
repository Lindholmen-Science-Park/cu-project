/*
 * SPDX-FileCopyrightText: Copyright (c) 2024 NVIDIA CORPORATION & AFFILIATES. All rights reserved.
 * SPDX-License-Identifier: LicenseRef-NvidiaProprietary
 */
import React from 'react';
import { useTranslation } from 'react-i18next';
import { ExportShareCheckedBoxIcon, PanelCloseIcon } from '../cu/controls/settings-icons/SettingsIcons';
import TtsSpeakerIcon from './overlays/TtsSpeakerIcon';
import seatArrivalCelebrationImg from './assets/seat-arrival-celebration.png';
import {
    formatSeatLabel,
    formatSeatNavTimeRemainingLabel,
    seatNavigationPillText,
} from './seatNavigationLabels';
import type { SeatNavigationOverlayProps } from './appStreamTypes';
import {
    WayfindingDestinationIcon,
    WayfindingDistanceIcon,
    WayfindingDurationIcon,
    WayfindingManeuverIcon,
    WayfindingPauseIcon,
    WayfindingPlayIcon,
} from './widgets/WayfindingIcons';

export interface AppStreamSeatOverlaysProps {
    isViewer: boolean;
    seatRouteStreamAudioMuted: boolean;
    setSeatRouteStreamAudioMuted: React.Dispatch<React.SetStateAction<boolean>>;
    seatArrivalCelebrationVisible: boolean;
    seatArrivalLabel: string | null;
    onArrivalDismiss?: () => void;
    poiArrivalVisible: boolean;
    poiArrivalLabel: string | null;
    onPoiArrivalDismiss?: () => void;
    seatNavigationOverlay: SeatNavigationOverlayProps | null;
}

const AppStreamSeatOverlays: React.FC<AppStreamSeatOverlaysProps> = ({
    isViewer,
    seatRouteStreamAudioMuted,
    setSeatRouteStreamAudioMuted,
    seatArrivalCelebrationVisible,
    seatArrivalLabel,
    onArrivalDismiss,
    poiArrivalVisible,
    poiArrivalLabel,
    onPoiArrivalDismiss,
    seatNavigationOverlay,
}) => {
    const { t } = useTranslation();

    const toggleStreamAudioMute = () => {
        const a = document.getElementById('remote-audio') as HTMLAudioElement | null;
        if (!a) return;
        a.muted = !a.muted;
        setSeatRouteStreamAudioMuted(a.muted);
    };

    const narrationButton = (
        <button
            type="button"
            className={`stream-seat-nav-info__speaker${
                seatRouteStreamAudioMuted ? ' stream-seat-nav-info__speaker--muted' : ''
            }`}
            aria-label={seatRouteStreamAudioMuted ? t('seat.unmuteAudio') : t('seat.muteAudio')}
            aria-pressed={seatRouteStreamAudioMuted}
            onClick={toggleStreamAudioMute}
        >
            <TtsSpeakerIcon
                className="stream-seat-nav-info__speaker-icon"
                playing={!seatRouteStreamAudioMuted}
            />
        </button>
    );

    return (
        <>
            {!isViewer && seatArrivalCelebrationVisible && (
                <div className="stream-seat-arrival-celebration" aria-hidden="true">
                    <img src={seatArrivalCelebrationImg} alt="" draggable={false} />
                </div>
            )}

            {!isViewer && seatArrivalCelebrationVisible && seatArrivalLabel && (
                <div className="stream-seat-nav-info">
                    <div className="stream-seat-nav-info__shell">
                        <div className="stream-seat-nav-info__route-row">
                            <div className="stream-seat-nav-info__header-row">
                                <div className="stream-seat-nav-info__title-block">
                                    <ExportShareCheckedBoxIcon
                                        className="stream-seat-nav-info__route-flag stream-seat-nav-info__arrival-check"
                                        width={24}
                                        height={24}
                                        aria-hidden
                                    />
                                    <div className="cu-seat-panel__status">
                                        {formatSeatLabel(seatArrivalLabel, t)}
                                    </div>
                                </div>
                                <div className="stream-seat-nav-info__actions">
                                    {narrationButton}
                                    <button
                                        type="button"
                                        className="stream-seat-nav-info__close"
                                        title={t('seat.dismissArrival')}
                                        aria-label={t('seat.dismissArrival')}
                                        onClick={() => onArrivalDismiss?.()}
                                    >
                                        <PanelCloseIcon className="stream-seat-nav-info__close-icon" />
                                    </button>
                                </div>
                            </div>
                            <div className="stream-seat-nav-info__arrival-pill">{t('seat.arrived')}</div>
                        </div>
                    </div>
                </div>
            )}

            {!isViewer && poiArrivalVisible && poiArrivalLabel && (
                <div className="stream-seat-nav-info">
                    <div className="stream-seat-nav-info__shell">
                        <div className="stream-seat-nav-info__route-row">
                            <div className="stream-seat-nav-info__header-row">
                                <div className="stream-seat-nav-info__title-block">
                                    <ExportShareCheckedBoxIcon
                                        className="stream-seat-nav-info__route-flag stream-seat-nav-info__arrival-check"
                                        width={24}
                                        height={24}
                                        aria-hidden
                                    />
                                    <div className="cu-seat-panel__status">{poiArrivalLabel}</div>
                                </div>
                                <div className="stream-seat-nav-info__actions">
                                    {narrationButton}
                                    <button
                                        type="button"
                                        className="stream-seat-nav-info__close"
                                        title={t('seat.dismissArrival')}
                                        aria-label={t('seat.dismissArrival')}
                                        onClick={() => onPoiArrivalDismiss?.()}
                                    >
                                        <PanelCloseIcon className="stream-seat-nav-info__close-icon" />
                                    </button>
                                </div>
                            </div>
                            <div className="stream-seat-nav-info__arrival-pill">{t('seat.arrived')}</div>
                        </div>
                    </div>
                </div>
            )}

            {seatNavigationOverlay && !isViewer && !seatArrivalCelebrationVisible && !poiArrivalVisible && (
                <>
                    <div
                        className="stream-seat-nav-info"
                        role="navigation"
                        aria-label={t('seat.navigationRoute')}
                    >
                        <div className="stream-seat-nav-info__shell">
                            <div className="stream-seat-nav-info__route-row">
                                <div className="stream-seat-nav-info__header-row">
                                    <div className="stream-seat-nav-info__title-block">
                                        <WayfindingDestinationIcon className="stream-seat-nav-info__route-flag" />
                                        <div className="cu-seat-panel__status">
                                            {seatNavigationOverlay.displayLabel ??
                                                formatSeatLabel(seatNavigationOverlay.seatLabel, t)}
                                        </div>
                                    </div>
                                    <div className="stream-seat-nav-info__actions">
                                        {narrationButton}
                                        <button
                                            type="button"
                                            className="stream-seat-nav-info__close"
                                            title={t('seat.closeSeatRoute')}
                                            aria-label={t('seat.closeSeatRoute')}
                                            onClick={() => seatNavigationOverlay.onDismiss()}
                                        >
                                            <PanelCloseIcon className="stream-seat-nav-info__close-icon" />
                                        </button>
                                    </div>
                                </div>
                                <div
                                    className="stream-seat-nav-info__metrics-block"
                                    aria-live="polite"
                                    aria-atomic="false"
                                >
                                    {(() => {
                                        const rmEnabled =
                                            seatNavigationOverlay.routeMeasureEnabled !== false;
                                        const rm = seatNavigationOverlay.routeMeasure;
                                        const hasMeasure =
                                            rmEnabled &&
                                            rm?.success &&
                                            (rm.distanceMetersBase > 0 ||
                                                (rm.distanceMetersActual ?? 0) > 0);
                                        if (!hasMeasure || !rm) return null;
                                        const secondsLeft =
                                            rm.estimatedTimeSecondsActual ?? rm.estimatedTimeSecondsBase;
                                        const metersLeft = Math.max(
                                            1,
                                            Math.round(
                                                rm.distanceMetersActual ?? rm.distanceMetersBase,
                                            ),
                                        );
                                        return (
                                            <div className="cu-seat-panel__measure">
                                                <div className="stream-seat-nav-info__metric-list">
                                                    <div className="stream-seat-nav-info__metric-row">
                                                        <WayfindingDurationIcon
                                                            className="stream-seat-nav-info__metric-icon"
                                                            width={16}
                                                            height={16}
                                                            aria-hidden
                                                        />
                                                        <span className="stream-seat-nav-info__metric-text">
                                                            {formatSeatNavTimeRemainingLabel(secondsLeft, t)}
                                                        </span>
                                                    </div>
                                                    <div className="stream-seat-nav-info__metric-row">
                                                        <WayfindingDistanceIcon
                                                            className="stream-seat-nav-info__metric-icon"
                                                            width={16}
                                                            height={16}
                                                            aria-hidden
                                                        />
                                                        <span className="stream-seat-nav-info__metric-text">
                                                            {t('seat.metersLeft', { count: metersLeft })}
                                                        </span>
                                                    </div>
                                                </div>
                                            </div>
                                        );
                                    })()}
                                </div>
                                {(() => {
                                    const rmEnabled =
                                        seatNavigationOverlay.routeMeasureEnabled !== false;
                                    const rm = seatNavigationOverlay.routeMeasure;
                                    if (!rmEnabled || !rm) return null;
                                    const pillText = seatNavigationPillText(
                                        rm,
                                        t,
                                        !!seatNavigationOverlay.approachUsesGenericLabel,
                                    );
                                    if (!pillText) return null;
                                    const act = rm.navigationNextAction;
                                    const firstStep = rm.navigationSteps?.[0];
                                    const maneuverAction =
                                        act === 'turn_left' || act === 'turn_right'
                                            ? act
                                            : act === 'approach' ||
                                                (!act && firstStep?.action === 'approach')
                                              ? 'approach'
                                              : null;
                                    return (
                                        <div
                                            className="stream-seat-nav-info__turns-hint"
                                            aria-live="polite"
                                            aria-atomic="true"
                                            aria-label={pillText}
                                        >
                                            <WayfindingManeuverIcon
                                                action={maneuverAction}
                                                className="stream-seat-nav-info__turns-icon"
                                                width={24}
                                                height={24}
                                                aria-hidden
                                            />
                                            <span className="stream-seat-nav-info__turns-text">{pillText}</span>
                                        </div>
                                    );
                                })()}
                                <div
                                    id="stream-seat-nav-cu-controls-root"
                                    className="stream-seat-nav-info__cu-slot"
                                />
                            </div>
                        </div>
                    </div>
                    <div className="stream-seat-nav-overlay" role="presentation">
                        <button
                            type="button"
                            className="stream-seat-nav-overlay__btn"
                            onClick={() =>
                                seatNavigationOverlay.isMoving
                                    ? seatNavigationOverlay.onStop()
                                    : seatNavigationOverlay.onPlay()
                            }
                            title={
                                seatNavigationOverlay.isMoving
                                    ? t('seat.pauseMovement')
                                    : t('seat.moveTo', {
                                          label:
                                              seatNavigationOverlay.displayLabel ??
                                              formatSeatLabel(seatNavigationOverlay.seatLabel, t),
                                      })
                            }
                            aria-label={
                                seatNavigationOverlay.isMoving
                                    ? 'Pause navigation'
                                    : t('seat.playMoveTo', {
                                          label:
                                              seatNavigationOverlay.displayLabel ??
                                              formatSeatLabel(seatNavigationOverlay.seatLabel, t),
                                      })
                            }
                        >
                            {seatNavigationOverlay.isMoving ? (
                                <WayfindingPauseIcon
                                    className="stream-seat-nav-overlay__icon"
                                    width={32}
                                    height={32}
                                    aria-hidden
                                />
                            ) : (
                                <WayfindingPlayIcon
                                    className="stream-seat-nav-overlay__icon"
                                    width={32}
                                    height={32}
                                    aria-hidden
                                />
                            )}
                        </button>
                    </div>
                </>
            )}
        </>
    );
};

export default AppStreamSeatOverlays;
