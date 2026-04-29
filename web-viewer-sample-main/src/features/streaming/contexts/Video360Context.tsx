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
 * Onboarding is always shown first; playback starts after the user confirms.
 */
export interface Video360ContextType {
    entry: Video360Entry | null;
    isOpen: boolean;
    open: (entry: Video360Entry) => void;
    close: () => void;
}

const Video360Context = createContext<Video360ContextType | null>(null);

export function Video360Provider({ children }: { children: React.ReactNode }) {
    const [entry, setEntry] = useState<Video360Entry | null>(null);

    const open = useCallback((next: Video360Entry) => setEntry(next), []);
    const close = useCallback(() => setEntry(null), []);

    const value = useMemo<Video360ContextType>(() => ({
        entry,
        isOpen: entry !== null,
        open,
        close,
    }), [entry, open, close]);

    return <Video360Context.Provider value={value}>{children}</Video360Context.Provider>;
}

export function useVideo360(): Video360ContextType {
    const ctx = useContext(Video360Context);
    if (!ctx) throw new Error('useVideo360 must be used within Video360Provider');
    return ctx;
}

export { Video360Context };
