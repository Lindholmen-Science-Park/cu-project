import { useAppMode } from '../../context/AppModeContext';

/** Dev session only — when true, disabled CMS test events appear in the CU event dropdown. */
export function useShowDisabledCmsEvents(): [boolean, (next: boolean) => void] {
    const { showDisabledCmsEvents, setShowDisabledCmsEvents } = useAppMode();
    return [showDisabledCmsEvents, setShowDisabledCmsEvents];
}
