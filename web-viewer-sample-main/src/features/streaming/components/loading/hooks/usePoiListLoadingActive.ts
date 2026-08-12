import { useMemo } from 'react';
import { useNavigation } from '../../../contexts';

export type PoiListLoadingMessageKey = 'search.toiletFinding' | 'search.quietFinding';

export interface PoiListLoadingState {
    active: boolean;
    messageKey: PoiListLoadingMessageKey | null;
}

/** True while Kit measures distances for the toilet or quiet-zone POI list. */
export function usePoiListLoadingActive(): PoiListLoadingState {
    const nav = useNavigation();

    const restroomActive = nav.restroomPoiListLoading && nav.restroomWidgetOpen;
    const quietActive = nav.quietZonePoiListLoading && nav.quietZoneWidgetOpen;

    return useMemo(() => {
        if (restroomActive) {
            return { active: true, messageKey: 'search.toiletFinding' };
        }
        if (quietActive) {
            return { active: true, messageKey: 'search.quietFinding' };
        }
        return { active: false, messageKey: null };
    }, [restroomActive, quietActive]);
}
