import React, { useState, useCallback, useRef, useEffect } from 'react';
import { useTranslation } from 'react-i18next';
import { useAppUI, useChat, useControl, useStream } from '../../contexts';
import './NpcBubbleOverlay.css';
import imageAvatarSvg from '../interactionBoxes/image-avatar.svg';
import type { NearestNpcInfo } from '../../hooks/useControlHandlers';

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

function SpeakerIcon() {
    return (
        <svg className="npc-bubble-speaker-icon" viewBox="0 0 20 20" fill="none" xmlns="http://www.w3.org/2000/svg">
            <path d="M10 3.5 L5.5 7 L2 7 L2 13 L5.5 13 L10 16.5 Z" fill="currentColor" />
            <path d="M13 7.5 C13.8 8.3 14.3 9.5 14.3 10.8 C14.3 12.1 13.8 13.2 13 14" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" fill="none" />
            <path d="M15.5 5.5 C17 7.2 18 9.4 18 11.8 C18 14.2 17 16.3 15.5 18" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" fill="none" />
        </svg>
    );
}

const NpcBubbleOverlayInner: React.FC<{ npc: NearestNpcInfo }> = ({ npc }) => {
    const { i18n } = useTranslation();
    const appUI = useAppUI();
    const chat = useChat();
    const [ttsPlaying, setTtsPlaying] = useState(false);
    const ttsVoiceRef = useRef<SpeechSynthesisVoice | null>(null);

    const cfg = npc.npcConfig;

    const greeting = (() => {
        const lang = i18n.language;
        if (lang && lang !== 'en') {
            const localized = cfg[`greeting_${lang}`];
            if (localized) return String(localized);
        }
        return String(cfg.greeting || '');
    })();

    useEffect(() => {
        if (typeof window === 'undefined' || !window.speechSynthesis) return;
        const synth = window.speechSynthesis;
        const warm = () => {
            const list = synth.getVoices();
            if (list.length) ttsVoiceRef.current = pickFemaleSpeechVoice();
        };
        warm();
        synth.addEventListener('voiceschanged', warm);
        return () => {
            synth.removeEventListener('voiceschanged', warm);
            try { synth.cancel(); } catch {}
        };
    }, []);

    const handleSpeak = useCallback((e: React.MouseEvent) => {
        e.stopPropagation();
        if (typeof window === 'undefined' || !window.speechSynthesis) return;
        const synth = window.speechSynthesis;
        const plain = greeting.replace(/\s*\n+\s*/g, ' ').trim();
        if (!plain) return;

        if (ttsPlaying) {
            try { synth.cancel(); } catch {}
            setTtsPlaying(false);
            return;
        }

        try {
            synth.cancel();
            synth.resume();
            const voices = synth.getVoices();
            let voice = ttsVoiceRef.current;
            const voiceStillValid = voice !== null && voices.some((v) => v.voiceURI === voice!.voiceURI);
            if (!voiceStillValid) {
                voice = pickFemaleSpeechVoice();
                ttsVoiceRef.current = voice;
            }

            const utter = new SpeechSynthesisUtterance(plain);
            utter.rate = 0.92;
            utter.pitch = 1.06;
            if (voice) utter.voice = voice;
            utter.onend = () => setTtsPlaying(false);
            utter.onerror = () => setTtsPlaying(false);
            synth.speak(utter);
            setTtsPlaying(true);
        } catch {
            setTtsPlaying(false);
        }
    }, [greeting, ttsPlaying]);

    const handleClick = useCallback(() => {
        chat.interactionActions.dispatch('overlay', 'avatarChat.open', cfg as Record<string, any>);
    }, [chat.interactionActions, cfg]);

    return (
        <div className={`npc-bubble-wrap${appUI.seatStreamOverlayActive ? ' npc-bubble-wrap--automove' : ''}`}>
            <span className="npc-bubble-avatar-wrap" aria-hidden>
                <img src={imageAvatarSvg} alt="" draggable={false} />
            </span>
            <div className="npc-bubble-body" onClick={handleClick}>
                <p className="npc-bubble-text">{greeting}</p>
                <button
                    type="button"
                    className={`npc-bubble-speaker${ttsPlaying ? ' npc-bubble-speaker--playing' : ''}`}
                    title="Listen"
                    aria-label="Listen"
                    aria-pressed={ttsPlaying}
                    onClick={handleSpeak}
                >
                    <SpeakerIcon />
                </button>
            </div>
        </div>
    );
};

const NpcBubbleOverlay: React.FC = () => {
    const ctrl = useControl();
    const stream = useStream();
    if (ctrl.avatarChatOpen || stream.sceneLoading || !ctrl.nearestNpc) return null;
    return <NpcBubbleOverlayInner npc={ctrl.nearestNpc} />;
};

export default NpcBubbleOverlay;
