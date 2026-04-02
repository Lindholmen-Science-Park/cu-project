import { useState, useCallback } from 'react';
import { sendMessage } from '../../messaging';
import type { OsmRouteInfo } from '../../types';

export function useOsmNavigation() {
    const [osmNavigateOpen, setOsmNavigateOpen] = useState(false);
    const [osmSelectedPoiId, setOsmSelectedPoiId] = useState<string | null>(null);
    const [osmRouteInfo, setOsmRouteInfo] = useState<OsmRouteInfo | null>(null);
    const [osmMapVisible, setOsmMapVisible] = useState(false);

    const handleOsmPoiSelect = useCallback((poiId: string) => {
        setOsmSelectedPoiId(poiId);
        setOsmRouteInfo(null);
        sendMessage('osmNavigateSetPoi', { poiId });
    }, []);

    const handleOsmClear = useCallback(() => {
        setOsmSelectedPoiId(null);
        setOsmRouteInfo(null);
        setOsmMapVisible(false);
        sendMessage('osmNavigateClear', {});
    }, []);

    const handleOsmNavigateClose = useCallback(() => {
        setOsmNavigateOpen(false);
        setOsmSelectedPoiId(null);
        setOsmRouteInfo(null);
        setOsmMapVisible(false);
        sendMessage('osmNavigateClear', {});
    }, []);

    const handleOsmToggleMap = useCallback(() => {
        const next = !osmMapVisible;
        setOsmMapVisible(next);
        sendMessage('osmNavigateToggleMap', { visible: next });
    }, [osmMapVisible]);

    return {
        osmNavigateOpen, setOsmNavigateOpen,
        osmSelectedPoiId, setOsmSelectedPoiId,
        osmRouteInfo, setOsmRouteInfo,
        osmMapVisible,
        handleOsmPoiSelect,
        handleOsmClear,
        handleOsmNavigateClose,
        handleOsmToggleMap,
    };
}
