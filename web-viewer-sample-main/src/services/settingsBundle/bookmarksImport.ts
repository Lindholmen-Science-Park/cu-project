import { loadBookmarks, replaceAllBookmarks } from '../../features/cu/bookmarks/bookmarkStorage';
import type { BookmarkEntry, BookmarkStorageFile } from '../../features/cu/bookmarks/bookmarkTypes';
import type { SettingsBundleV1 } from './types';

export function snapshotBookmarkIds(): Set<string> {
    return new Set(loadBookmarks().map((b) => b.id));
}

function normalizeImportedEntries(file: BookmarkStorageFile): BookmarkEntry[] {
    return file.bookmarks.filter((b) => b && typeof b.id === 'string' && typeof b.name === 'string');
}

/**
 * Apply shared bookmarks without wiping the user's own saves:
 * upsert by id from the link; keep local entries whose ids are not in the import.
 */
export function mergeImportedBookmarks(file: BookmarkStorageFile): void {
    const imported = normalizeImportedEntries(file);
    if (imported.length === 0) return;

    const importedIds = new Set(imported.map((b) => b.id));
    const keptLocal = loadBookmarks().filter((b) => !importedIds.has(b.id));
    replaceAllBookmarks([...imported, ...keptLocal]);
}

/**
 * On "Use default settings", drop bookmarks that came from this link only
 * (ids present in the link but not saved before the link was opened).
 */
export function removeLinkOnlyBookmarks(
    bundle: SettingsBundleV1,
    idsBeforeImport: ReadonlySet<string>,
): void {
    const file = bundle.bookmarks;
    if (!file?.bookmarks?.length) return;

    const linkIds = new Set(normalizeImportedEntries(file).map((b) => b.id));
    const next = loadBookmarks().filter((b) => {
        if (!linkIds.has(b.id)) return true;
        return idsBeforeImport.has(b.id);
    });
    replaceAllBookmarks(next);
}
