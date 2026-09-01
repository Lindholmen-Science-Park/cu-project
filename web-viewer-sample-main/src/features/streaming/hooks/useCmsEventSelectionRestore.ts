import { useEffect, useRef } from 'react';
import { sendMessage } from '../messaging';
import {
    parseCmsEventListItems,
    resolveEffectiveCmsEventId,
    filterCmsEventsForCuSelection,
} from '../utils/cmsEventCatalog';
import {
    clearPersistedCmsEventSelection,
    readCmsEventSelectionPreference,
    writeCmsEventSelectionPreference,
} from '../../../services/userPrefs/userPrefsStorage';

type UseCmsEventSelectionRestoreArgs = {
    streamReady: boolean;
    isViewer: boolean;
    deferUntilShareImportResolved: boolean;
    cmsCatalogSynced: boolean;
    cmsEvents: unknown;
    selectedCmsEventId: string | null;
    /** When true, keep Kit's current selection — no pref restore and no auto-default. */
    showDisabledCmsEvents?: boolean;
};

/**
 * On each stream session, apply the user's saved CMS event choice (or venue default
 * on first visit). Re-sends when Kit's selection differs from the resolved target.
 *
 * Production fallback (enabled events only): saved pref → CMS `default` flag →
 * first enabled row → null when none enabled.
 *
 * Dev toggle on: skip entirely — dropdown changes are session-only.
 */
export function useCmsEventSelectionRestore({
    streamReady,
    isViewer,
    deferUntilShareImportResolved,
    cmsCatalogSynced,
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

        if (!cmsCatalogSynced) {
            return;
        }

        const catalog = parseCmsEventListItems(cmsEvents);
        const selectableCatalog = filterCmsEventsForCuSelection(catalog);
        const preference = readCmsEventSelectionPreference(cmsEvents);
        const targetId = resolveEffectiveCmsEventId(catalog, preference);

        const prefEventId = preference.mode === 'event' ? preference.eventId : null;
        if (targetId !== prefEventId) {
            if (targetId) {
                writeCmsEventSelectionPreference(targetId, cmsEvents);
            } else {
                clearPersistedCmsEventSelection();
            }
        }

        if (selectableCatalog.length === 0) {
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

        const currentId = selectedCmsEventId ? String(selectedCmsEventId) : null;
        if (currentId === targetId) {
            restoredRef.current = true;
            return;
        }

        if (!restoredRef.current || currentId !== targetId) {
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
        cmsCatalogSynced,
        cmsEvents,
        selectedCmsEventId,
        showDisabledCmsEvents,
    ]);
}
