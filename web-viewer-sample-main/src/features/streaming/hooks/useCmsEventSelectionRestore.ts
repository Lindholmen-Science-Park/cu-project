import { useEffect, useRef } from 'react';
import { isMessagingAvailable, sendMessage } from '../messaging';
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
    cmsCatalogSynced: boolean;
    cmsEvents: unknown;
    selectedCmsEventId: string | null;
    /** When true, keep Kit's current selection — no pref restore and no auto-default. */
    showDisabledCmsEvents?: boolean;
};

/**
 * On each stream session, apply the user's saved CMS event choice (or venue default
 * on first visit). Always sends `cmsEventSelect` once (same id is an ack so a late
 * browser join does not drop the loading overlay before remount). Re-sends when
 * Kit's selection later differs from the resolved target.
 *
 * Production: saved localStorage id wins. CMS `default` / first enabled only when
 * there is no saved key (first visit). Do not restore on the empty pre-fetch
 * `cmsEvents: []` snapshot — wait for `cmsCatalogSynced`.
 *
 * Dev toggle on: no pref restore / auto-default; still acks Kit's current id.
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
            if (!restoredRef.current) {
                try {
                    sendMessage('cmsEventSelect', {
                        cmsEventId: selectedCmsEventId ? String(selectedCmsEventId) : null,
                    });
                } catch {
                    /* stream not ready */
                }
            }
            restoredRef.current = true;
            return;
        }

        if (!cmsCatalogSynced) {
            return;
        }
        if (!isMessagingAvailable()) {
            return;
        }

        const catalog = parseCmsEventListItems(cmsEvents);
        const preference = readCmsEventSelectionPreference(cmsEvents);
        const targetId = resolveEffectiveCmsEventId(catalog, preference);

        // First visit only (no `selectedCmsEventId` key). Do not rewrite
        // storage when a saved event already exists.
        if (preference.mode === 'default' && targetId) {
            writeCmsEventSelectionPreference(targetId, cmsEvents);
        }

        const currentId = selectedCmsEventId ? String(selectedCmsEventId) : null;
        if (currentId === targetId) {
            if (!restoredRef.current) {
                try {
                    sendMessage('cmsEventSelect', { cmsEventId: targetId });
                } catch {
                    /* stream not ready */
                }
            }
            restoredRef.current = true;
            return;
        }

        // Kit still on a different id (typical late join: Kit auto-selected the
        // CMS default). Keep sending until world state echoes the saved id —
        // a no-op send must not latch restoredRef or restore never retries.
        try {
            sendMessage('cmsEventSelect', { cmsEventId: targetId });
        } catch {
            /* stream not ready */
        }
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
