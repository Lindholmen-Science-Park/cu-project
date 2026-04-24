import React, { useCallback } from 'react';
import { sendMessage } from '../../../streaming/messaging';
import { useEnvironment, useControl } from '../../../streaming/contexts';
import type { TransitLiveOverlayVehicleRow } from '../../../streaming/types';

function transitRowPrimaryLabel(row: TransitLiveOverlayVehicleRow): string {
    const route =
        (typeof row.routeId === 'string' && row.routeId.trim()) ||
        (typeof row.line === 'string' && row.line.trim()) ||
        '';
    const kind = row.isTram === true ? 'Tram' : 'Bus';
    return route ? `${kind} · line ${route}` : kind;
}

function transitRowSecondaryLabel(row: TransitLiveOverlayVehicleRow): string {
    const j =
        typeof row.journeyName === 'string' && row.journeyName.trim()
            ? row.journeyName.trim()
            : typeof row.tripId === 'string' && row.tripId.trim()
                ? row.tripId.trim()
                : '';
    if (j) {
        return j.length > 52 ? `${j.slice(0, 50)}…` : j;
    }
    const lat = typeof row.lat === 'number' ? row.lat : null;
    const lon = typeof row.lon === 'number' ? row.lon : null;
    if (lat != null && lon != null) {
        return `${lat.toFixed(4)}°, ${lon.toFixed(4)}°`;
    }
    const tok = typeof row.token === 'string' ? row.token.trim() : '';
    return tok ? `Scene id ${tok}` : '';
}

export interface TransitLiveDevSectionProps {
    closeMenu: () => void;
    /** When true, closing the parent menu after toggle matches legacy Tools behaviour. */
    closeMenuOnToggle?: boolean;
}

/**
 * Dev-only: Västtrafik live transit toggle, status line, and bird-eye vehicle list.
 */
const TransitLiveDevSection: React.FC<TransitLiveDevSectionProps> = ({
    closeMenu,
    closeMenuOnToggle = false,
}) => {
    const env = useEnvironment();
    const ctrl = useControl();
    const birdEyeActive = env.currentCamera === 'bird_eye';

    const handleTransitVehicleBirdEyeFocus = useCallback(
        (row: TransitLiveOverlayVehicleRow) => {
            if (env.currentCamera !== 'bird_eye') return;
            const [x, y, z] = row.sceneXyzCm;
            if (![x, y, z].every((n) => typeof n === 'number' && Number.isFinite(n))) return;
            try {
                sendMessage('birdEyeRouteClear', {});
            } catch {
                /* ignore */
            }
            try {
                sendMessage('birdEyePanFocusWorld', { worldPos: [x, y, z] });
            } catch {
                /* ignore */
            }
        },
        [env.currentCamera],
    );

    const onToggleOverlay = () => {
        ctrl.handleTransitLiveOverlayToggle();
        if (closeMenuOnToggle) {
            closeMenu();
        }
    };

    return (
        <>
            <h4 className="controls-subtitle" style={{ marginTop: 14 }}>Live transit (Västtrafik)</h4>
            <p className="controls-iot-hint" style={{ fontSize: 12, opacity: 0.9, margin: '0 0 8px' }}>
                Planera Resa v4 /positions. Set VASTTRAFIK_CLIENT_ID and VASTTRAFIK_CLIENT_SECRET in repo-root .env; subscribe the OAuth app to Travel Planner v4.
            </p>
            <div className="controls-menu-buttons">
                <button
                    type="button"
                    className={`controls-menu-button ${ctrl.transitLiveOverlayStatus?.enabled ? 'active' : ''}`}
                    title="Live transit around the scene center when Kit credentials are set."
                    onClick={onToggleOverlay}
                >
                    <div className="controls-button-icon">{ctrl.transitLiveOverlayStatus?.enabled ? '🚌' : '🚏'}</div>
                    <span>{ctrl.transitLiveOverlayStatus?.enabled ? 'Stop live transit overlay' : 'Live transit overlay'}</span>
                </button>
            </div>
            {ctrl.transitLiveOverlayStatus && (
                <p className="controls-menu-hint" style={{ marginTop: 6 }}>
                    Transit live ({ctrl.transitLiveOverlayStatus.transitSource ?? '?'}):{' '}
                    {ctrl.transitLiveOverlayStatus.vehicleCount} vehicles
                    {ctrl.transitLiveOverlayStatus.lastError
                        ? ` — error: ${ctrl.transitLiveOverlayStatus.lastError}`
                        : ''}
                    {!ctrl.transitLiveOverlayStatus.hasApiKey &&
                        (ctrl.transitLiveOverlayStatus.hint
                            ? ` — ${ctrl.transitLiveOverlayStatus.hint}`
                            : ' — add VASTTRAFIK_CLIENT_ID and VASTTRAFIK_CLIENT_SECRET to .env')}
                </p>
            )}
            {ctrl.transitLiveOverlayStatus && ctrl.transitLiveOverlayStatus.vehicles.length > 0 && (
                <div style={{ marginTop: 8 }}>
                    <p className="controls-menu-hint" style={{ marginBottom: 6, fontSize: 11 }}>
                        {birdEyeActive
                            ? 'Tap a vehicle to pan the bird-eye view so that vehicle sits on the center of the screen (same motion as mouse pan; no route line).'
                            : 'Switch to bird\'s-eye view to tap a vehicle and center it in the view.'}
                    </p>
                    <div
                        role="list"
                        aria-label="Live transit vehicles snapshot"
                        style={{
                            maxHeight: 200,
                            overflowY: 'auto',
                            fontSize: 12,
                            lineHeight: 1.4,
                        }}
                    >
                        {ctrl.transitLiveOverlayStatus.vehicles.map((row, idx) => {
                            const secondary = transitRowSecondaryLabel(row);
                            return (
                                <button
                                    key={`${row.token}-${idx}`}
                                    type="button"
                                    role="listitem"
                                    disabled={!birdEyeActive}
                                    title={
                                        birdEyeActive
                                            ? 'Pan bird-eye view to center this vehicle (no route, camera angle unchanged)'
                                            : 'Switch to bird\'s-eye view to use this control'
                                    }
                                    onClick={() => handleTransitVehicleBirdEyeFocus(row)}
                                    style={{
                                        display: 'block',
                                        width: '100%',
                                        margin: 0,
                                        padding: '6px 8px',
                                        textAlign: 'left',
                                        cursor: birdEyeActive ? 'pointer' : 'not-allowed',
                                        opacity: birdEyeActive ? 1 : 0.55,
                                        color: 'inherit',
                                        font: 'inherit',
                                        background: 'transparent',
                                        border: '1px solid transparent',
                                        borderRadius: 6,
                                        borderBottom: '1px solid rgba(255,255,255,0.08)',
                                    }}
                                >
                                    <div style={{ fontWeight: 600 }}>{transitRowPrimaryLabel(row)}</div>
                                    {secondary ? (
                                        <div style={{ opacity: 0.82, marginTop: 2, wordBreak: 'break-word' }}>
                                            {secondary}
                                        </div>
                                    ) : null}
                                </button>
                            );
                        })}
                    </div>
                </div>
            )}
        </>
    );
};

export default TransitLiveDevSection;
