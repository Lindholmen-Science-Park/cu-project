import React, { useState, useEffect, useCallback } from 'react';
import { useTranslation } from 'react-i18next';
import { SeatQuery, SeatNavigateWidgetProps } from './types';
import { useBottomSheet } from './hooks/useBottomSheet';
import { useCuModeSwitching } from './hooks/useCuModeSwitching';
import SeatFormBody from './components/SeatFormBody';
import CuBottomSheet from './components/CuBottomSheet';
import DefaultSeatPanel from './components/DefaultSeatPanel';
import AvoidanceToggles from './components/AvoidanceToggles';
import './SeatNavigateWidget.css';

export type { SeatQuery } from './types';

const SeatNavigateWidget: React.FC<SeatNavigateWidgetProps> = ({
    onClose, onSeatNavigate, onSeatRouteDismiss, activeSeatRouteId, movingToSeatId,
    onSeatMoveStart, onSeatMoveStop, onSeatTeleport, accessibilityMode,
    routeMeasure, routeMeasureEnabled,
    onRefreshRouteMeasure, avoidCrowds, avoidNoise, onAvoidCrowdsToggle, onAvoidNoiseToggle,
    variant = 'default',
    onNavmeshModeChange,
    navmeshBaking = false,
    hideRouteMeasureInPanel = false,
    forceExpandSignal = 0,
    initialDraft,
    onDraftChange,
}) => {
    const isCu = variant === 'cu';
    const { t } = useTranslation();

    // Form field state (section is one letter; WC seat draft may be legacy "R1")
    const [section, setSection] = useState(
        () => (initialDraft?.section ?? '').replace(/[^\p{L}]/gu, '').slice(0, 1),
    );
    const [row, setRow] = useState(initialDraft?.row ?? '');
    const [seat, setSeat] = useState(() => {
        const s = initialDraft?.seat ?? '';
        const t = s.trim();
        if (/^[rR]\d+$/.test(t)) return t.slice(1);
        return s;
    });
    const [useWaypoints, setUseWaypoints] = useState(true);

    const clearFormFields = useCallback(() => {
        setSection('');
        setRow('');
        setSeat('');
    }, []);

    // CU mode switching hook
    const cuMode = useCuModeSwitching({
        isCu,
        accessibilityMode,
        navmeshBaking,
        onNavmeshModeChange,
        onDraftChange,
        onSeatRouteDismiss,
        clearFormFields,
    });

    const meshModeForForm = isCu && onNavmeshModeChange ? cuMode.cuTabMode : accessibilityMode;
    const isWheelchair = meshModeForForm === 'wheelchair';

    const effectiveRow = isWheelchair ? 'WC' : row.trim();
    /** Wheelchair tickets show only the number; lookup uses e.g. R1. */
    const effectiveSeatForRoute = isWheelchair ? `R${seat.trim()}` : seat.trim();
    const isComplete =
        section.trim() !== '' && effectiveRow !== '' && seat.trim() !== '' && (!isWheelchair || /^\d+$/.test(seat.trim()));
    const isMoving = !!movingToSeatId;
    const hasValidRoute = !!activeSeatRouteId && !activeSeatRouteId.includes(':');

    // Bottom sheet hook (CU variant)
    const routeConfirmed = Boolean(routeMeasure?.success) || Boolean(movingToSeatId);
    const bottomSheet = useBottomSheet({
        onClose,
        isCu,
        forceExpandSignal,
        shouldAutoCollapse: isCu && hasValidRoute && routeConfirmed,
    });

    // Input validation — section is a single letter in this venue
    const onSectionChange = (raw: string) =>
        setSection(raw.replace(/[^\p{L}]/gu, '').slice(0, 1));

    // Migrate legacy wheelchair drafts like "R1" to digits-only display
    useEffect(() => {
        if (!isWheelchair) return;
        setSeat((s) => {
            const t = s.trim();
            if (/^[rR]\d+$/.test(t)) return t.slice(1);
            return s;
        });
    }, [isWheelchair]);
    const onDigitsOnlyChange = (raw: string, setter: (v: string) => void) => setter(raw.replace(/\D/g, ''));

    // Sync draft to parent
    useEffect(() => {
        onDraftChange?.({ section, row, seat });
    }, [section, row, seat, onDraftChange]);

    // Dismiss route when form changes and no longer matches
    useEffect(() => {
        if (!activeSeatRouteId || !onSeatRouteDismiss) return;
        const formKey = `${section.trim()}-${effectiveRow}-${effectiveSeatForRoute}`;
        if (!activeSeatRouteId.includes(':')) {
            if (!isComplete || formKey !== activeSeatRouteId) {
                onSeatRouteDismiss();
            }
            return;
        }
        if (!isComplete) {
            onSeatRouteDismiss();
        }
    }, [section, row, seat, effectiveRow, effectiveSeatForRoute, isComplete, activeSeatRouteId, onSeatRouteDismiss]);

    // Build query from current form state
    const buildQuery = (): SeatQuery => ({
        section: section.trim(),
        row: effectiveRow,
        seat: effectiveSeatForRoute,
        useWaypoints,
    });

    const handleGo = () => {
        if (!isComplete) return;
        if (isCu) cuMode.armCooldown();
        onSeatNavigate(buildQuery());
    };

    const handleGetDirectionsOrStop = () => {
        if (hasValidRoute) {
            if (isCu) cuMode.armCooldown();
            onSeatNavigate(buildQuery());
        } else {
            handleGo();
        }
    };

    const handleTeleport = onSeatTeleport
        ? () => {
              if (!isComplete) return;
              if (isCu) cuMode.armCooldown();
              onSeatTeleport(buildQuery());
          }
        : undefined;

    // Seat status text
    const seatInputError =
        !!activeSeatRouteId &&
        (activeSeatRouteId.startsWith('not_found:') ||
            activeSeatRouteId.startsWith('not_available:') ||
            activeSeatRouteId.startsWith('unreachable:'));

    const seatStatusText = !activeSeatRouteId
        ? ''
        : activeSeatRouteId.startsWith('not_found:')
          ? t('seat.doesNotExist', { id: activeSeatRouteId.replace('not_found:', '') })
          : activeSeatRouteId.startsWith('not_available:')
            ? t('seat.notAvailable', { id: activeSeatRouteId.replace('not_available:', '') })
            : activeSeatRouteId.startsWith('unreachable:')
              ? isWheelchair
                  ? t('seat.notAvailable', { id: activeSeatRouteId.replace('unreachable:', '') })
                  : t('seat.unreachable', { id: activeSeatRouteId.replace('unreachable:', '') })
              : activeSeatRouteId.includes(':')
                ? t('seat.genericNotAvailable')
                : t('seat.routeTo', { id: activeSeatRouteId });

    const hasMeasure =
        hasValidRoute &&
        routeMeasureEnabled &&
        !!routeMeasure?.success &&
        (routeMeasure.distanceMetersBase > 0 || (routeMeasure.distanceMetersActual ?? 0) > 0);

    const actionsBusy = cuMode.cuSeatActionsBusy || !!cuMode.cuInteractLocked;

    // Shared form body
    const formBody = (
        <SeatFormBody
            isCu={isCu}
            isWheelchair={isWheelchair}
            section={section}
            row={row}
            seat={seat}
            onSectionChange={onSectionChange}
            onRowChange={(v) => onDigitsOnlyChange(v, setRow)}
            onSeatChange={(v) => onDigitsOnlyChange(v, setSeat)}
            onEnterSubmit={handleGo}
            disabled={!!cuMode.cuInteractLocked}
            seatInputError={seatInputError}
            seatStatusText={seatStatusText}
            activeSeatRouteId={activeSeatRouteId}
            hasValidRoute={hasValidRoute}
            isComplete={isComplete}
            onGetDirectionsOrStop={handleGetDirectionsOrStop}
            onTeleport={handleTeleport}
            actionsBusy={actionsBusy}
            routeMeasure={routeMeasure}
            hasMeasure={hasMeasure}
            hideRouteMeasureInPanel={hideRouteMeasureInPanel}
            onRefreshRouteMeasure={onRefreshRouteMeasure}
            onArmCooldown={cuMode.armCooldown}
        />
    );

    if (isCu) {
        return (
            <CuBottomSheet
                sheetShellRef={bottomSheet.sheetShellRef}
                handlebarHitRef={bottomSheet.handlebarHitRef}
                sheetExiting={bottomSheet.sheetExiting}
                sheetEnterDone={bottomSheet.sheetEnterDone}
                sheetCollapsed={bottomSheet.sheetCollapsed}
                cuSheetShellStyle={bottomSheet.cuSheetShellStyle}
                requestClose={bottomSheet.requestClose}
                onSheetShellAnimationEnd={bottomSheet.onSheetShellAnimationEnd}
                onHandlePointerDown={bottomSheet.onHandlePointerDown}
                onHandlePointerMove={bottomSheet.onHandlePointerMove}
                finishHandlePull={bottomSheet.finishHandlePull}
                onHandlePointerCancel={bottomSheet.onHandlePointerCancel}
                onHandleKeyDown={bottomSheet.onHandleKeyDown}
                onNavmeshModeChange={onNavmeshModeChange}
                cuTabMode={cuMode.cuTabMode}
                navmeshBaking={navmeshBaking}
                cuModeSwitchBusy={cuMode.cuModeSwitchBusy}
                selectNavmeshTab={cuMode.selectNavmeshTab}
                cuInteractLocked={cuMode.cuInteractLocked}
            >
                {formBody}
            </CuBottomSheet>
        );
    }

    return (
        <DefaultSeatPanel onClose={onClose}>
            {formBody}
            <div style={{ padding: '0 12px 12px' }}>
                <AvoidanceToggles
                    avoidCrowds={avoidCrowds}
                    avoidNoise={avoidNoise}
                    onAvoidCrowdsToggle={onAvoidCrowdsToggle}
                    onAvoidNoiseToggle={onAvoidNoiseToggle}
                    useWaypoints={useWaypoints}
                    onUseWaypointsToggle={() => setUseWaypoints(!useWaypoints)}
                    hasValidRoute={hasValidRoute}
                    isMoving={isMoving}
                    activeSeatRouteId={activeSeatRouteId}
                    onMoveStart={() => {
                        if (isCu) cuMode.armCooldown();
                        onSeatMoveStart();
                    }}
                    onMoveStop={() => {
                        if (isCu) cuMode.armCooldown();
                        onSeatMoveStop();
                    }}
                    moveDisabled={actionsBusy}
                />
            </div>
        </DefaultSeatPanel>
    );
};

export default SeatNavigateWidget;
