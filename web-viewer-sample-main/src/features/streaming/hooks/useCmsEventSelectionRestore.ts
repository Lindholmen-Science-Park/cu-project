import { useEffect, useRef } from 'react';
import { sendMessage } from '../messaging';
import {
    parseCmsEventListItems,
    resolveEffectiveCmsEventId,
} from '../utils/cmsEventCatalog';
import {
    readCmsEventSelectionPreference,
    writeCmsEventSelectionPreference,
} from '../../../services/userPrefs/userPrefsStorage';

type UseCmsEventSelectionRestoreArgs = {
    streamReady: boolean;
    isViewer: boolean;
    deferUntilShareImportResolved: boolean;
    cmsEvents: unknown;
    selectedCmsEventId: string | null;
};

/**
 * On each stream session, apply the user's saved CMS event choice (or venue default
 * on first visit). Re-sends when Kit's selection differs from the resolved target.
 *
 * Runs while the scene is still loading so Kit can place rich-media colliders
 * before the initial NavMesh bake (holes must exist for the first bake).
 */
export function useCmsEventSelectionRestore({
    streamReady,
    isViewer,
    deferUntilShareImportResolved,
    cmsEvents,
    selectedCmsEventId,
}: UseCmsEventSelectionRestoreArgs): void {
    const restoredRef = useRef(false);
    const prevDeferRef = useRef(deferUntilShareImportResolved);

    useEffect(() => {
        if (prevDeferRef.current && !deferUntilShareImportResolved) {
            restoredRef.current = false;
        }
        prevDeferRef.current = deferUntilShareImportResolved;
    }, [deferUntilShareImportResolved]);

    useEffect(() => {
        if (!streamReady) {
            restoredRef.current = false;
            return;
        }
        if (isViewer || deferUntilShareImportResolved) return;

        const catalog = parseCmsEventListItems(cmsEvents);
        if (catalog.length === 0) return;

        const preference = readCmsEventSelectionPreference();
        const targetId = resolveEffectiveCmsEventId(catalog, preference);

        if (
            preference.mode === 'event' &&
            !catalog.some((event) => event.id === preference.eventId)
        ) {
            writeCmsEventSelectionPreference(targetId);
        }

        const currentId = selectedCmsEventId ? String(selectedCmsEventId) : null;
        if (currentId === targetId && restoredRef.current) {
            return;
        }

        if (currentId !== targetId || !restoredRef.current) {
            try {
                sendMessage('cmsEventSelect', { cmsEventId: targetId });
            } catch {
                /* stream not ready */
            }
        }
        restoredRef.current = true;
    }, [
        streamReady,
        isViewer,
        deferUntilShareImportResolved,
        cmsEvents,
        selectedCmsEventId,
    ]);
}
