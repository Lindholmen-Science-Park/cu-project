import React, { useState, useCallback } from 'react';
import { useControl } from '../../../streaming/contexts';
import {
    fetchGothenburgStationsFromWaqi,
    getWaqiToken,
    enrichStationsMissingPm25,
} from '../../../../services/iot/waqiAirQuality';
import { fetchGothenburgBikeShareStations } from '../../../../services/iot/styrStallGbfs';

interface Props {
    closeMenu: () => void;
}

const IotSubmenu: React.FC<Props> = ({ closeMenu }) => {
    const ctrl = useControl();
    const stations = ctrl.iotAirStations;
    const stationCount = stations?.length ?? 0;
    const bikeStations = ctrl.iotBikeShareStations;
    const bikeCount = bikeStations?.length ?? 0;
    const [loading, setLoading] = useState(false);
    const [lastError, setLastError] = useState<string | null>(null);
    const [bikeLoading, setBikeLoading] = useState(false);
    const [bikeLastError, setBikeLastError] = useState<string | null>(null);

    const openStationsPanel = useCallback(() => {
        if (!stations?.length) return;
        ctrl.setIotAirStationsPanelOpen(true);
        const sid = ctrl.iotAirSelectedStationId;
        if (!sid || !stations.some((s) => s.id === sid)) {
            ctrl.setIotAirSelectedStationId(stations[0].id);
        }
    }, [ctrl, stations]);

    const onFetchWaqi = useCallback(async () => {
        setLoading(true);
        setLastError(null);
        try {
            const token = getWaqiToken();
            if (!token) {
                setLastError(
                    'Set VITE_WAQI_TOKEN in the repo-root .env (folder with startstream.bat), then restart Vite — see .env.example',
                );
                setLoading(false);
                return;
            }
            const ac = new AbortController();
            const timeoutHandle = window.setTimeout(() => ac.abort(), 45000);
            let list = await fetchGothenburgStationsFromWaqi(token, ac.signal);
            list = await enrichStationsMissingPm25(list, token, ac.signal, { maxFeeds: 28, staggerMs: 85 });
            window.clearTimeout(timeoutHandle);
            ctrl.setIotAirStations(list);
            if (list.length > 0) {
                ctrl.setIotAirSelectedStationId(list[0].id);
                ctrl.setIotAirStationsPanelOpen(true);
                closeMenu();
            }
        } catch (e: unknown) {
            const msg = e instanceof Error ? e.message : String(e);
            setLastError(msg);
        } finally {
            setLoading(false);
        }
    }, [closeMenu, ctrl]);

    const openBikePanel = useCallback(() => {
        if (!bikeStations?.length) return;
        ctrl.setIotBikeSharePanelOpen(true);
        const sid = ctrl.iotBikeShareSelectedStationId;
        if (!sid || !bikeStations.some((s) => s.id === sid)) {
            ctrl.setIotBikeShareSelectedStationId(bikeStations[0].id);
        }
    }, [ctrl, bikeStations]);

    const onFetchBikeGbfs = useCallback(async () => {
        setBikeLoading(true);
        setBikeLastError(null);
        try {
            const ac = new AbortController();
            const timeoutHandle = window.setTimeout(() => ac.abort(), 60000);
            const list = await fetchGothenburgBikeShareStations(ac.signal);
            window.clearTimeout(timeoutHandle);
            ctrl.setIotBikeShareStations(list);
            if (list.length > 0) {
                ctrl.setIotBikeShareSelectedStationId(list[0].id);
                ctrl.setIotBikeSharePanelOpen(true);
                closeMenu();
            }
        } catch (e: unknown) {
            const msg = e instanceof Error ? e.message : String(e);
            setBikeLastError(msg);
        } finally {
            setBikeLoading(false);
        }
    }, [closeMenu, ctrl]);

    return (
        <div className="controls-submenu">
            <button type="button" className="controls-submenu-back" onClick={() => closeMenu()}>‹ Back</button>
            <h3 className="controls-menu-title">IoT / open data</h3>

            <div className="controls-menu-buttons">
                <button
                    type="button"
                    className="controls-menu-button"
                    onClick={() => { void onFetchWaqi(); }}
                    disabled={loading}
                >
                    <div className="controls-button-icon">{loading ? '⏳' : '🌡️'}</div>
                    <span>{loading ? 'Fetching…' : 'Refresh stations (Göteborg)'}</span>
                </button>
                {stationCount > 0 && (
                    <button type="button" className="controls-menu-button" onClick={() => { openStationsPanel(); closeMenu(); }}>
                        <div className="controls-button-icon">📋</div>
                        <span>Open stations list</span>
                    </button>
                )}
            </div>
            <div className="controls-menu-buttons" style={{ marginTop: 10 }}>
                <button
                    type="button"
                    className="controls-menu-button"
                    onClick={() => { void onFetchBikeGbfs(); }}
                    disabled={bikeLoading}
                >
                    <div className="controls-button-icon">{bikeLoading ? '⏳' : '🚲'}</div>
                    <span>{bikeLoading ? 'Fetching…' : 'Refresh docks (Göteborg)'}</span>
                </button>
                {bikeCount > 0 && (
                    <button type="button" className="controls-menu-button" onClick={() => { openBikePanel(); closeMenu(); }}>
                        <div className="controls-button-icon">📋</div>
                        <span>Open docks list</span>
                    </button>
                )}
            </div>
            {lastError && (
                <p className="controls-iot-err" style={{ fontSize: 12, color: '#f88', marginTop: 6 }} role="alert">
                    {lastError}
                </p>
            )}
            {bikeLastError && (
                <p className="controls-iot-err" style={{ fontSize: 12, color: '#f88', marginTop: 6 }} role="alert">
                    {bikeLastError}
                </p>
            )}
        </div>
    );
};

export default IotSubmenu;
