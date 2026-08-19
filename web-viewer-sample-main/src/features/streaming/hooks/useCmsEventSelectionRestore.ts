import { useEffect, useRef } from 'react';
import { sendMessage } from '../messaging';
import {
    parseCmsEventListItems,
    resolveEffectiveCmsEventId,
    filterCmsEventsForCuSelection,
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
    /** When true, keep Kit's current selection — no pref restore and no auto-default. */
    showDisabledCmsEvents?: boolean;
};

/**
 * On each stream session, apply the user's saved CMS event choice (or venue default
 * on first visit). Re-sends when Kit's selection differs from the resolved target.
 *
 * Runs while the scene is still loading so Kit can place rich-media colliders
 * before the initial NavMesh bake (holes must exist for the first bake).
 *
 * Dev toggle on: skip entirely — dropdown changes are session-only.
 */
export function useCmsEventSelectionRestore({
    streamReady,
    isViewer,
    deferUntilShareImportResolved,
    cmsEvents,
    selectedCmsEventId,
    showDisabledCmsEvents = false,
}: UseCmsEventSelectionRestoreArgs): void {
    const restoredRef = useRef(false);
    const prevDeferRef = useRef(deferUntilShareImportResolved);

    useEffect(() => {
        restoredRef.current = false;
    }, [showDisabledCmsEvents]);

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

        if (showDisabledCmsEvents) {
            restoredRef.current = true;
            return;
        }

        const catalog = parseCmsEventListItems(cmsEvents);
        const selectableCatalog = filterCmsEventsForCuSelection(catalog);

        const preference = readCmsEventSelectionPreference(cmsEvents);

        if (selectableCatalog.length === 0) {
            if (preference.mode === 'event') {
                writeCmsEventSelectionPreference(null, cmsEvents);
            }
            const currentId = selectedCmsEventId ? String(selectedCmsEventId) : null;
            if (currentId !== null || !restoredRef.current) {
                try {
                    sendMessage('cmsEventSelect', { cmsEventId: null });
                } catch {
                    /* stream not ready */
                }
            }
            restoredRef.current = true;
            return;
        }

        const targetId = resolveEffectiveCmsEventId(catalog, preference, {
            includeDisabled: false,
        });

        if (
            preference.mode === 'event' &&
            !selectableCatalog.some((event) => event.id === preference.eventId)
        ) {
            writeCmsEventSelectionPreference(targetId, cmsEvents);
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
        showDisabledCmsEvents,
    ]);
}
