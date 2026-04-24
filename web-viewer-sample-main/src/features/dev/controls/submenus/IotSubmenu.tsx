import React, { useState, useCallback } from 'react';
import { useControl } from '../../../streaming/contexts';
import TransitLiveDevSection from './TransitLiveDevSection';
import {
    fetchGothenburgStationsFromWaqi,
    getWaqiToken,
    enrichStationsMissingPm25,
} from '../../../../services/iot/waqiAirQuality';

interface Props {
    closeMenu: () => void;
}

const IotSubmenu: React.FC<Props> = ({ closeMenu }) => {
    const ctrl = useControl();
    const stations = ctrl.iotAirStations;
    const stationCount = stations?.length ?? 0;
    const [loading, setLoading] = useState(false);
    const [lastError, setLastError] = useState<string | null>(null);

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

    return (
        <div className="controls-submenu">
            <button type="button" className="controls-submenu-back" onClick={() => closeMenu()}>‹ Back</button>
            <h3 className="controls-menu-title">IoT / open data</h3>

            <h4 className="controls-subtitle" style={{ marginTop: 8 }}>Air quality (WAQI)</h4>
            <p className="controls-iot-hint" style={{ fontSize: 12, opacity: 0.9, margin: '0 0 8px' }}>
                WAQI (Gothenburg). Set VITE_WAQI_TOKEN in repo-root .env. 3D poles appear in Kit only while the stations list panel is open.
            </p>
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
            {stationCount > 0 && (
                <p className="controls-iot-status" style={{ fontSize: 12, marginTop: 8 }}>
                    {stationCount === 1 ? '1 station loaded' : `${stationCount} stations loaded`}
                    {stations?.[0] != null && (
                        <span>
                            {' '}
                            (e.g. AQI {stations[0].aqi < 0 ? 'n/a' : String(stations[0].aqi)})
                        </span>
                    )}
                </p>
            )}
            {lastError && (
                <p className="controls-iot-err" style={{ fontSize: 12, color: '#f88', marginTop: 6 }} role="alert">
                    {lastError}
                </p>
            )}

            <TransitLiveDevSection closeMenu={closeMenu} />

            <h4 className="controls-subtitle" style={{ marginTop: 14 }}>Noise (Naturvårdsverket)</h4>
            <p className="controls-iot-hint" style={{ fontSize: 12, opacity: 0.9, margin: 0 }}>
                Strategic EU noise mapping (Lden / Lnight) is a geospatial product — not a live dB &quot;IoT&quot; stream.
                A future sublayer (e.g. <code className="controls-iot-code">iot_noise_layer.usda</code>) could show WMS or baked meshes; real-time
                sound levels would need dedicated sensors or a municipal API if one exists.
            </p>
        </div>
    );
};

export default IotSubmenu;
