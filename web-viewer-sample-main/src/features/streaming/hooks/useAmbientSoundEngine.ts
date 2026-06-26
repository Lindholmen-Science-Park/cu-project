import { useEffect, useRef } from 'react';
import { useCuUiPrefs, useSpatialSound, useStream } from '../contexts';
import { getAmbientZoneEngine } from '../audio/ambientZoneEngine';
import { onSharedAudioUnlocked, unlockSharedAudioContext } from '../audio/sharedAudioContext';
import { sendMessage } from '../messaging';

const AMBIENT_DUCK_LEVEL = 0.15;

/**
 * Wires the browser-side ambient zone engine to the streaming lifecycle.
 *
 * - Starts the engine once the stream is ready.
 * - Unlocks the shared AudioContext on first user gesture.
 * - CU environment-sound toggle + volume slider drive master gain.
 * - Ducks ambient beds while the Spatial Sound Overlay is open.
 *
 * Zone config is driven by ``worldStateHandlers`` (``ambientZones``).
 * v3 LOS audibility gains arrive via ``ambientZoneAudibility``.
 */
export function useAmbientSoundEngine(): void {
    const stream = useStream();
    const spatialSound = useSpatialSound();
    const { prefs } = useCuUiPrefs();
    const startedRef = useRef(false);
    const unlockedRef = useRef(false);

    useEffect(() => {
        if (!stream.streamReady || startedRef.current) return;
        getAmbientZoneEngine().start();
        startedRef.current = true;
        try {
            sendMessage('ambientZones.request', {});
        } catch {
            /* stream channel not ready yet */
        }
    }, [stream.streamReady]);

    useEffect(() => {
        const markUnlocked = () => {
            if (unlockedRef.current) return;
            unlockedRef.current = true;
            getAmbientZoneEngine().markUnlocked();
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
        const engine = getAmbientZoneEngine();
        const envLevel = prefs.environmentSoundEnabled ? prefs.envVolume / 100 : 0;
        const duck = spatialSound.isOpen ? AMBIENT_DUCK_LEVEL : 1.0;
        engine.setMasterGain(envLevel * duck);
    }, [spatialSound.isOpen, prefs.environmentSoundEnabled, prefs.envVolume]);
}
