import React, { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react';
import type { CaptionSizeIndex, PlaybackSpeedIndex } from '../../cu/videobook/videoBookSettings';
import {
    readUserPrefs,
    USER_PREFS_CHANGED_EVENT,
    writeUserPrefs,
} from '../../../services/userPrefs/userPrefsStorage';

type PersistedMediaPrefsPatch = {
    captionSizeIndex?: CaptionSizeIndex;
    playbackSpeedIndex?: PlaybackSpeedIndex;
    mediaMuted?: boolean;
    mediaCaptionsOn?: boolean;
};

/**
 * Video Book / 360° / spatial-sound media preferences.
 *
 * Caption size, playback speed, mute, and captions-on persist in
 * `goteverse.cu.userPrefs.v1`. Videobook autoplay stays session-only.
 */
export interface VideoBookSettingsContextType {
    captionSizeIndex: CaptionSizeIndex;
    setCaptionSizeIndex: (next: CaptionSizeIndex) => void;
    autoplayEnabled: boolean;
    setAutoplayEnabled: (next: boolean) => void;
    muted: boolean;
    setMuted: (next: boolean) => void;
    captionsOn: boolean;
    setCaptionsOn: (next: boolean) => void;
    playbackSpeedIndex: PlaybackSpeedIndex;
    setPlaybackSpeedIndex: (next: PlaybackSpeedIndex) => void;
}

const VideoBookSettingsContext = createContext<VideoBookSettingsContextType | null>(null);

export function VideoBookSettingsProvider({ children }: { children: React.ReactNode }) {
    const [captionSizeIndex, setCaptionSizeIndexState] = useState<CaptionSizeIndex>(
        () => readUserPrefs().captionSizeIndex,
    );
    const [autoplayEnabled, setAutoplayEnabledState] = useState<boolean>(true);
    const [muted, setMutedState] = useState<boolean>(() => readUserPrefs().mediaMuted);
    const [captionsOn, setCaptionsOnState] = useState<boolean>(() => readUserPrefs().mediaCaptionsOn);
    const [playbackSpeedIndex, setPlaybackSpeedIndexState] = useState<PlaybackSpeedIndex>(
        () => readUserPrefs().playbackSpeedIndex,
    );

    const persistMediaPrefs = useCallback((patch: PersistedMediaPrefsPatch) => {
        const current = readUserPrefs();
        writeUserPrefs({
            ...current,
            ...patch,
        });
        try {
            window.dispatchEvent(new CustomEvent(USER_PREFS_CHANGED_EVENT));
        } catch {
            /* ignore */
        }
    }, []);

    useEffect(() => {
        const onExternalChange = () => {
            const stored = readUserPrefs();
            setCaptionSizeIndexState(stored.captionSizeIndex);
            setPlaybackSpeedIndexState(stored.playbackSpeedIndex);
            setMutedState(stored.mediaMuted);
            setCaptionsOnState(stored.mediaCaptionsOn);
        };
        window.addEventListener(USER_PREFS_CHANGED_EVENT, onExternalChange);
        return () => window.removeEventListener(USER_PREFS_CHANGED_EVENT, onExternalChange);
    }, []);

    const setCaptionSizeIndex = useCallback(
        (next: CaptionSizeIndex) => {
            setCaptionSizeIndexState(next);
            persistMediaPrefs({ captionSizeIndex: next });
        },
        [persistMediaPrefs],
    );

    const setAutoplayEnabled = useCallback((next: boolean) => {
        setAutoplayEnabledState(next);
    }, []);

    const setMuted = useCallback(
        (next: boolean) => {
            setMutedState(next);
            persistMediaPrefs({ mediaMuted: next });
        },
        [persistMediaPrefs],
    );

    const setCaptionsOn = useCallback(
        (next: boolean) => {
            setCaptionsOnState(next);
            persistMediaPrefs({ mediaCaptionsOn: next });
        },
        [persistMediaPrefs],
    );

    const setPlaybackSpeedIndex = useCallback(
        (next: PlaybackSpeedIndex) => {
            setPlaybackSpeedIndexState(next);
            persistMediaPrefs({ playbackSpeedIndex: next });
        },
        [persistMediaPrefs],
    );

    const value = useMemo<VideoBookSettingsContextType>(
        () => ({
            captionSizeIndex,
            setCaptionSizeIndex,
            autoplayEnabled,
            setAutoplayEnabled,
            muted,
            setMuted,
            captionsOn,
            setCaptionsOn,
            playbackSpeedIndex,
            setPlaybackSpeedIndex,
        }),
        [
            captionSizeIndex,
            setCaptionSizeIndex,
            autoplayEnabled,
            setAutoplayEnabled,
            muted,
            setMuted,
            captionsOn,
            setCaptionsOn,
            playbackSpeedIndex,
            setPlaybackSpeedIndex,
        ],
    );

    return (
        <VideoBookSettingsContext.Provider value={value}>
            {children}
        </VideoBookSettingsContext.Provider>
    );
}

export function useVideoBookSettings(): VideoBookSettingsContextType {
    const ctx = useContext(VideoBookSettingsContext);
    if (!ctx) throw new Error('useVideoBookSettings must be used within VideoBookSettingsProvider');
    return ctx;
}

export { VideoBookSettingsContext };
