import { useEffect, useRef } from 'react';
import { useControl, useCuUiPrefs, useSpatialSound, useStream, useVideo360 } from '../contexts';
import { getEnvironmentalSoundEngine } from '../audio/EnvironmentalSoundEngine';
import { onSharedAudioUnlocked, unlockSharedAudioContext } from '../audio/sharedAudioContext';

/**
 * Wires the browser-side Environmental sound engine to the streaming lifecycle.
 *
 * - Starts the engine once the stream is ready.
 * - Unlocks the shared AudioContext on first user gesture.
 * - CU environment-sound toggle + volume slider drive master gain.
 * - Mutes ambient beds while videobook, 360° video, or spatial-sound overlays are open.
 *
 * Zone config is driven by ``worldStateHandlers`` (``environmentalSounds`` from Kit).
 * Loop files are signed CMS https URLs on the selected event (not Nucleus bundle paths).
 * v3 LOS audibility gains arrive via ``environmentalSoundAudibility``.
 */
export function useEnvironmentalSoundEngine(): void {
    const stream = useStream();
    const spatialSound = useSpatialSound();
    const video360 = useVideo360();
    const ctrl = useControl();
    const { prefs } = useCuUiPrefs();
    const startedRef = useRef(false);
    const unlockedRef = useRef(false);

    useEffect(() => {
        if (!stream.streamReady || startedRef.current) return;
        getEnvironmentalSoundEngine().start();
        startedRef.current = true;
    }, [stream.streamReady]);

    useEffect(() => {
        const markUnlocked = () => {
            if (unlockedRef.current) return;
            unlockedRef.current = true;
            getEnvironmentalSoundEngine().markUnlocked();
        };

        const offUnlockListener = onSharedAudioUnlocked(markUnlocked);

        const handleFirstGesture = () => {
            void unlockSharedAudioContext();
            window.removeEventListener('pointerdown', handleFirstGesture, true);
            window.removeEventListener('keydown', handleFirstGesture, true);
            window.removeEventListener('touchstart', handleFirstGesture, true);
        };

        window.addEventListener('pointerdown', handleFirstGesture, true);
        window.addEventListener('keydown', handleFirstGesture, true);
        window.addEventListener('touchstart', handleFirstGesture, true);

        return () => {
            offUnlockListener();
            window.removeEventListener('pointerdown', handleFirstGesture, true);
            window.removeEventListener('keydown', handleFirstGesture, true);
            window.removeEventListener('touchstart', handleFirstGesture, true);
        };
    }, []);

    useEffect(() => {
        const engine = getEnvironmentalSoundEngine();
        const envLevel = prefs.environmentSoundEnabled ? prefs.envVolume / 100 : 0;
        const immersiveMediaOpen =
            spatialSound.isOpen || video360.isOpen || ctrl.videobookOpen;
        engine.setMasterGain(immersiveMediaOpen ? 0 : envLevel);
    }, [
        stream.streamReady,
        spatialSound.isOpen,
        video360.isOpen,
        ctrl.videobookOpen,
        prefs.environmentSoundEnabled,
        prefs.envVolume,
    ]);
}
