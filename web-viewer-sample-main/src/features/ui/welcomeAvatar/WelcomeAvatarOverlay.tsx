import React, { startTransition, useEffect, useRef, useState } from 'react';
import speakerSimpleHighSvg from '../../cu/figma-export-icons/SpeakerSimpleHigh.svg';
import './WelcomeAvatarOverlay.css';

const avatarModules: Record<string, string> = {};
const rawModules = import.meta.glob(
    '@kit-avatars/*.{png,jpg,webp}',
    { eager: true, import: 'default' },
);
for (const [path, url] of Object.entries(rawModules)) {
    const filename = path.split('/').pop();
    if (filename) avatarModules[filename] = url as string;
}

/** Sama naisääni-heuristiikka kuin CU search assistant -TTS */
function pickFemaleSpeechVoice(): SpeechSynthesisVoice | null {
    if (typeof window === 'undefined' || !window.speechSynthesis) return null;
    const voices = window.speechSynthesis.getVoices();
    if (!voices.length) return null;

    const nameHints =
        /female|woman|zira|samantha|karen|moira|fiona|serena|martha|victoria|amy|joanna|ivy|kimberly|linda|susan|hazel|sonia|mathilde|ines|celine/i;

    const byName = voices.find((v) => nameHints.test(v.name));
    if (byName) return byName;

    const enFemale = voices.find(
        (v) =>
            v.lang.toLowerCase().startsWith('en') &&
            (/female/i.test(v.name) || /woman/i.test(v.name))
    );
    if (enFemale) return enFemale;

    return (
        voices.find((v) => v.lang.toLowerCase().startsWith('en')) ??
        voices.find((v) => v.default) ??
        voices[0]
    );
}

interface WelcomeAvatarOverlayProps {
    avatarImage?: string;
    message?: string;
    onDismiss?: () => void;
}

const WelcomeAvatarOverlay: React.FC<WelcomeAvatarOverlayProps> = ({
    avatarImage = 'red_wave.png',
    message = 'Choose where to start!',
    onDismiss,
}) => {
    const [dismissed, setDismissed] = useState(false);
    const [isWelcomeSpeaking, setIsWelcomeSpeaking] = useState(false);
    const welcomeTtsBusyRef = useRef(false);
    const welcomeVoiceRef = useRef<SpeechSynthesisVoice | null>(null);

    const imgUrl = avatarModules[avatarImage];

    useEffect(() => {
        if (typeof window === 'undefined' || !window.speechSynthesis) return;
        const synth = window.speechSynthesis;
        const warm = () => {
            synth.getVoices();
            const list = synth.getVoices();
            if (list.length) welcomeVoiceRef.current = pickFemaleSpeechVoice();
        };
        warm();
        synth.addEventListener('voiceschanged', warm);
        return () => {
            synth.removeEventListener('voiceschanged', warm);
            synth.cancel();
        };
    }, []);

    const playWelcomeMessage = (e: React.MouseEvent) => {
        e.stopPropagation();
        if (typeof window === 'undefined' || !window.speechSynthesis) return;
        const synth = window.speechSynthesis;
        if (
            welcomeTtsBusyRef.current ||
            synth.speaking ||
            synth.pending ||
            isWelcomeSpeaking
        ) {
            return;
        }

        welcomeTtsBusyRef.current = true;
        synth.resume();
        const voices = synth.getVoices();
        const cached = welcomeVoiceRef.current;
        const voiceStillValid =
            cached !== null && voices.some((v) => v.voiceURI === cached.voiceURI);
        let voice: SpeechSynthesisVoice | null = voiceStillValid ? cached : null;
        if (!voiceStillValid) {
            voice = pickFemaleSpeechVoice();
            welcomeVoiceRef.current = voice;
        }

        const utter = new SpeechSynthesisUtterance(message);
        utter.rate = 0.92;
        utter.pitch = 1.06;
        if (voice) utter.voice = voice;

        utter.onend = () => {
            welcomeTtsBusyRef.current = false;
            setIsWelcomeSpeaking(false);
        };
        utter.onerror = () => {
            welcomeTtsBusyRef.current = false;
            setIsWelcomeSpeaking(false);
        };

        try {
            synth.speak(utter);
        } catch {
            welcomeTtsBusyRef.current = false;
            setIsWelcomeSpeaking(false);
            return;
        }
        startTransition(() => setIsWelcomeSpeaking(true));
    };

    if (dismissed) return null;

    const handleDismiss = () => {
        if (typeof window !== 'undefined' && window.speechSynthesis) {
            window.speechSynthesis.cancel();
        }
        welcomeTtsBusyRef.current = false;
        setIsWelcomeSpeaking(false);
        setDismissed(true);
        onDismiss?.();
    };

    return (
        <div className="welcome-avatar-root">
            <div className="welcome-avatar-wrapper">
                <div className="welcome-avatar-bubble">
                    <p className="welcome-avatar-bubble-text">{message}</p>
                    <div className="welcome-avatar-bubble-actions">
                        <button
                            type="button"
                            className={`welcome-avatar-bubble-voice${
                                isWelcomeSpeaking ? ' welcome-avatar-bubble-voice--playing' : ''
                            }`}
                            title="Play message"
                            aria-label={`Play message: ${message}`}
                            aria-busy={isWelcomeSpeaking}
                            disabled={isWelcomeSpeaking}
                            onClick={playWelcomeMessage}
                        >
                            <span className="welcome-avatar-bubble-voice-icon" aria-hidden="true">
                                <img
                                    src={speakerSimpleHighSvg}
                                    alt=""
                                    width={17}
                                    height={17}
                                    draggable={false}
                                    className="welcome-avatar-bubble-voice-img"
                                />
                            </span>
                        </button>
                        <button
                            type="button"
                            className="welcome-avatar-bubble-btn close"
                            title="Dismiss"
                            aria-label="Dismiss"
                            onClick={handleDismiss}
                        >
                            &times;
                        </button>
                    </div>
                </div>
                {imgUrl && (
                    <img
                        className="welcome-avatar-image"
                        src={imgUrl}
                        alt="Welcome avatar"
                    />
                )}
            </div>
        </div>
    );
};

export default WelcomeAvatarOverlay;
