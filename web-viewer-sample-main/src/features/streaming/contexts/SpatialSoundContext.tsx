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
 * Spatial-sound overlay state — open/closed lifecycle and active iconGroup
 * payload. Onboarding is always shown first when the overlay opens; playback
 * starts only after the user confirms in the overlay (see `SpatialSoundOverlay`).
 *
 * 360° video uses `Video360Context` separately.
 */
export interface SpatialSoundContextType {
    entry: SpatialSoundEntry | null;
    isOpen: boolean;
    open: (entry: SpatialSoundEntry) => void;
    close: () => void;
}

const SpatialSoundContext = createContext<SpatialSoundContextType | null>(null);

export function SpatialSoundProvider({ children }: { children: React.ReactNode }) {
    const [entry, setEntry] = useState<SpatialSoundEntry | null>(null);

    const open = useCallback((next: SpatialSoundEntry) => setEntry(next), []);
    const close = useCallback(() => setEntry(null), []);

    const value = useMemo<SpatialSoundContextType>(() => ({
        entry,
        isOpen: entry !== null,
        open,
        close,
    }), [entry, open, close]);

    return <SpatialSoundContext.Provider value={value}>{children}</SpatialSoundContext.Provider>;
}

export function useSpatialSound(): SpatialSoundContextType {
    const ctx = useContext(SpatialSoundContext);
    if (!ctx) throw new Error('useSpatialSound must be used within SpatialSoundProvider');
    return ctx;
}

export { SpatialSoundContext };
