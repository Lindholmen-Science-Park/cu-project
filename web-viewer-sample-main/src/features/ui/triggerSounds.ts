/**
 * Lightweight notification sounds using the Web Audio API.
 * No external audio files — everything is synthesized from oscillators.
 */

let _audioCtx: AudioContext | null = null;

function ctx(): AudioContext {
    if (!_audioCtx) {
        _audioCtx = new AudioContext();
    }
    return _audioCtx;
}

function playTone(
    frequency: number,
    duration: number,
    startOffset: number = 0,
    type: OscillatorType = 'sine',
    volume: number = 0.15,
) {
    const ac = ctx();
    const osc = ac.createOscillator();
    const gain = ac.createGain();

    osc.type = type;
    osc.frequency.value = frequency;
    gain.gain.setValueAtTime(volume, ac.currentTime + startOffset);
    gain.gain.exponentialRampToValueAtTime(0.001, ac.currentTime + startOffset + duration);

    osc.connect(gain);
    gain.connect(ac.destination);

    osc.start(ac.currentTime + startOffset);
    osc.stop(ac.currentTime + startOffset + duration);
}

const SOUNDS: Record<string, () => void> = {
    /**
     * Triumphant fanfare — reminiscent of classic Windows tada/startup.
     * C major arpeggio (C5-E5-G5) into a held resolve on C6.
     */
    arrival: () => {
        playTone(523.25, 0.18, 0,    'square',   0.10); // C5  - bright attack
        playTone(659.25, 0.18, 0.12, 'square',   0.10); // E5
        playTone(783.99, 0.18, 0.24, 'square',   0.10); // G5
        playTone(1046.5, 0.45, 0.36, 'sine',     0.14); // C6  - warm resolve
        playTone(783.99, 0.35, 0.36, 'triangle', 0.06); // G5  - harmony underneath
    },

    /** Soft single tone — subtle info notification. */
    info: () => {
        playTone(440, 0.3, 0, 'sine', 0.10); // A4
    },

    /** Attention-grabbing two-tone alert. */
    alert: () => {
        playTone(880, 0.15, 0,   'triangle', 0.14); // A5
        playTone(880, 0.15, 0.2, 'triangle', 0.14); // A5 repeat
    },
};

/**
 * Play a named notification sound. Unknown names are silently ignored.
 * The first call may require prior user interaction (browser autoplay policy).
 *
 * Currently disabled — sounds were used for testing only.
 * Remove the early return to re-enable.
 */
export function playTriggerSound(name: string): void {
    // Disabled: trigger sounds were for testing. Remove this return to re-enable.
    return;

    try {
        if (_audioCtx?.state === 'suspended') {
            _audioCtx.resume();
        }
        const fn = SOUNDS[name];
        if (fn) fn();
    } catch {
        // Audio may not be available in all environments
    }
}
