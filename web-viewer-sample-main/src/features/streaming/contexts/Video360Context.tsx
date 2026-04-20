import React, { createContext, useCallback, useContext, useMemo, useState } from 'react';

/**
 * 360° video iconGroup payload — the video-side counterpart to
 * {@link SpatialSoundEntry}. `videoUrl` is filename-only (Kit-side ships
 * just the file from `nucleus/videos/`); the overlay resolves it through
 * the `@nucleus-videos` Vite alias. Optional sidecar WebVTT captions
 * follow the same prefix-naming convention as spatial sound.
 */
export interface Video360Entry {
    id: string;
    iconId: string;
    title: string;
    videoUrl: string;
    videoTitle: string;
    captionsUrl?: string;
    primPath?: string;
}

/**
 * 360° video overlay state — mirrors {@link SpatialSoundContextType}.
 * Kept as a separate context (not a single "immersiveMedia" namespace) so
 * the two overlays can be independently mounted, opened, and onboarded
 * without one piggybacking on the other's state.
 */
export interface Video360ContextType {
    entry: Video360Entry | null;
    isOpen: boolean;
    hasOnboarded: boolean;
    open: (entry: Video360Entry) => void;
    close: () => void;
    markOnboarded: () => void;
}

const Video360Context = createContext<Video360ContextType | null>(null);

export function Video360Provider({ children }: { children: React.ReactNode }) {
    const [entry, setEntry] = useState<Video360Entry | null>(null);
    const [hasOnboarded, setHasOnboarded] = useState(false);

    const open = useCallback((next: Video360Entry) => setEntry(next), []);
    const close = useCallback(() => setEntry(null), []);
    const markOnboarded = useCallback(() => setHasOnboarded(true), []);

    const value = useMemo<Video360ContextType>(() => ({
        entry,
        isOpen: entry !== null,
        hasOnboarded,
        open,
        close,
        markOnboarded,
    }), [entry, hasOnboarded, open, close, markOnboarded]);

    return <Video360Context.Provider value={value}>{children}</Video360Context.Provider>;
}

export function useVideo360(): Video360ContextType {
    const ctx = useContext(Video360Context);
    if (!ctx) throw new Error('useVideo360 must be used within Video360Provider');
    return ctx;
}

export { Video360Context };
