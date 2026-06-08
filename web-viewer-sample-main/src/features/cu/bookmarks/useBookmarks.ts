import { useCallback, useEffect, useState } from 'react';
import { BOOKMARKS_CHANGED_EVENT, type BookmarkEntry } from './bookmarkTypes';
import { loadBookmarks } from './bookmarkStorage';

export function useBookmarks(): BookmarkEntry[] {
    const [bookmarks, setBookmarks] = useState<BookmarkEntry[]>(() => loadBookmarks());

    const refresh = useCallback(() => {
        setBookmarks(loadBookmarks());
    }, []);

    useEffect(() => {
        if (typeof window === 'undefined') return;
        const onChanged = () => refresh();
        window.addEventListener(BOOKMARKS_CHANGED_EVENT, onChanged);
        return () => window.removeEventListener(BOOKMARKS_CHANGED_EVENT, onChanged);
    }, [refresh]);

    return bookmarks;
}
