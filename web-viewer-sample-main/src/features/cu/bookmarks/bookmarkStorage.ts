import {
    BOOKMARK_STORAGE_KEY,
    BOOKMARK_STORAGE_VERSION,
    BOOKMARKS_CHANGED_EVENT,
    DEFAULT_BOOKMARK_LOCATION_NAME,
    MAX_BOOKMARKS,
    type BookmarkEntry,
    type BookmarkStorageFile,
} from './bookmarkTypes';

function normalizeEntry(raw: BookmarkEntry): BookmarkEntry {
    return {
        ...raw,
        locationName: raw.locationName?.trim() || DEFAULT_BOOKMARK_LOCATION_NAME,
    };
}

function persistBookmarks(bookmarks: BookmarkEntry[]): boolean {
    if (typeof window === 'undefined') return false;
    try {
        const file: BookmarkStorageFile = {
            version: BOOKMARK_STORAGE_VERSION,
            bookmarks,
        };
        window.localStorage.setItem(BOOKMARK_STORAGE_KEY, JSON.stringify(file));
        window.dispatchEvent(new CustomEvent(BOOKMARKS_CHANGED_EVENT));
        return true;
    } catch {
        return false;
    }
}

export function notifyBookmarksChanged(): void {
    if (typeof window === 'undefined') return;
    window.dispatchEvent(new CustomEvent(BOOKMARKS_CHANGED_EVENT));
}

export function loadBookmarks(): BookmarkEntry[] {
    if (typeof window === 'undefined') return [];
    try {
        const raw = window.localStorage.getItem(BOOKMARK_STORAGE_KEY);
        if (!raw) return [];
        const parsed = JSON.parse(raw) as BookmarkStorageFile;
        if (!parsed || !Array.isArray(parsed.bookmarks)) return [];
        const filtered = parsed.bookmarks.filter(
            (b) => b && typeof b.id === 'string' && typeof b.name === 'string',
        );
        const normalized = filtered.map((b) => normalizeEntry(b as BookmarkEntry));
        const needsLocationMigration = filtered.some(
            (b) => !(b as BookmarkEntry).locationName?.trim(),
        );
        if (needsLocationMigration && normalized.length > 0) {
            persistBookmarks(normalized);
        }
        return normalized;
    } catch {
        return [];
    }
}

export function addBookmark(entry: BookmarkEntry): boolean {
    const normalized = normalizeEntry({
        ...entry,
        locationName: entry.locationName || DEFAULT_BOOKMARK_LOCATION_NAME,
    });
    const existing = loadBookmarks();
    const next = [normalized, ...existing].slice(0, MAX_BOOKMARKS);
    return persistBookmarks(next);
}

export function updateBookmark(
    id: string,
    patch: Partial<Pick<BookmarkEntry, 'name' | 'thumbnailJpeg'>>,
): boolean {
    const existing = loadBookmarks();
    const idx = existing.findIndex((b) => b.id === id);
    if (idx < 0) return false;
    const next = [...existing];
    next[idx] = normalizeEntry({ ...next[idx], ...patch });
    return persistBookmarks(next);
}

export function deleteBookmark(id: string): boolean {
    const existing = loadBookmarks();
    const next = existing.filter((b) => b.id !== id);
    if (next.length === existing.length) return false;
    return persistBookmarks(next);
}

/** Replace the full list (e.g. settings import merge / link-only cleanup). */
export function replaceAllBookmarks(bookmarks: BookmarkEntry[]): boolean {
    return persistBookmarks(bookmarks);
}

export function reorderBookmarks(orderedIds: string[]): boolean {
    const existing = loadBookmarks();
    const byId = new Map(existing.map((b) => [b.id, b]));
    const next: BookmarkEntry[] = [];
    for (const id of orderedIds) {
        const item = byId.get(id);
        if (item) {
            next.push(item);
            byId.delete(id);
        }
    }
    for (const item of existing) {
        if (byId.has(item.id)) next.push(item);
    }
    return persistBookmarks(next);
}

export function getBookmarkLocationName(entry: BookmarkEntry): string {
    return entry.locationName?.trim() || DEFAULT_BOOKMARK_LOCATION_NAME;
}
