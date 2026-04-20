import React, { createContext, useCallback, useContext, useMemo, useState } from 'react';

/**
 * Payload carried by a single spatial-sound iconGroup point. Authored Kit-side
 * by `_expand_icon_group_entry` in `younite.interactions_extension`'s
 * `config_loader.py`; the shape is normalised here so the rest of the web
 * stack speaks one type. See `topics/spatial-audio.mdc` → "Captions" for the
 * sidecar `.vtt` naming convention that drives `captionsUrl`.
 */
export interface SpatialSoundEntry {
    id: string;
    iconId: string;
    title: string;
    soundUrl: string;
    soundTitle: string;
    captionsUrl?: string;
    primPath?: string;
}

/**
 * Spatial-sound overlay state — owns the open/closed lifecycle, the active
 * iconGroup payload, and the per-session "has the user already seen the
 * onboarding card?" flag. The flag lives at provider scope (i.e. for the
 * lifetime of the streaming session) so first-open shows onboarding and
 * subsequent re-opens jump straight to the player.
 *
 * 360° video is the parallel feature with its own `Video360Context` — kept
 * deliberately separate so completing one experience doesn't suppress the
 * other's onboarding.
 */
export interface SpatialSoundContextType {
    entry: SpatialSoundEntry | null;
    isOpen: boolean;
    hasOnboarded: boolean;
    open: (entry: SpatialSoundEntry) => void;
    close: () => void;
    markOnboarded: () => void;
}

const SpatialSoundContext = createContext<SpatialSoundContextType | null>(null);

export function SpatialSoundProvider({ children }: { children: React.ReactNode }) {
    const [entry, setEntry] = useState<SpatialSoundEntry | null>(null);
    const [hasOnboarded, setHasOnboarded] = useState(false);

    const open = useCallback((next: SpatialSoundEntry) => setEntry(next), []);
    const close = useCallback(() => setEntry(null), []);
    const markOnboarded = useCallback(() => setHasOnboarded(true), []);

    const value = useMemo<SpatialSoundContextType>(() => ({
        entry,
        isOpen: entry !== null,
        hasOnboarded,
        open,
        close,
        markOnboarded,
    }), [entry, hasOnboarded, open, close, markOnboarded]);

    return <SpatialSoundContext.Provider value={value}>{children}</SpatialSoundContext.Provider>;
}

export function useSpatialSound(): SpatialSoundContextType {
    const ctx = useContext(SpatialSoundContext);
    if (!ctx) throw new Error('useSpatialSound must be used within SpatialSoundProvider');
    return ctx;
}

export { SpatialSoundContext };
