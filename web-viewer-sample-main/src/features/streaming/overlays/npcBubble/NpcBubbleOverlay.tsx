import React, { useState, useCallback, useRef, useEffect } from 'react';
import { useTranslation } from 'react-i18next';
import { useAppUI, useChat, useControl, useStream } from '../../contexts';
import './NpcBubbleOverlay.css';
import imageAvatarSvg from '../interactionBoxes/image-avatar.svg';
import type { NearestNpcInfo } from '../../hooks/useControlHandlers';
import { speakText, type SpeechController } from '../../../../services/speechSynthesis';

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
    const { t, i18n } = useTranslation();
    const appUI = useAppUI();
    const chat = useChat();
    const [ttsPlaying, setTtsPlaying] = useState(false);
    const ttsControllerRef = useRef<SpeechController | null>(null);

    const cfg = npc.npcConfig;

    const greeting = t(cfg.greeting || '');

    // Cancel any in-flight utterance on unmount.
    useEffect(() => {
        return () => {
            ttsControllerRef.current?.cancel();
        };
    }, []);

    const handleSpeak = useCallback((e: React.MouseEvent) => {
        e.stopPropagation();
        if (ttsPlaying) {
            ttsControllerRef.current?.cancel();
            setTtsPlaying(false);
            return;
        }
        ttsControllerRef.current = speakText(greeting, {
            uiLang: i18n.language,
            voiceProfile: cfg.voiceProfile,
            onStart: () => setTtsPlaying(true),
            onEnd: () => setTtsPlaying(false),
            onError: () => setTtsPlaying(false),
        });
    }, [greeting, ttsPlaying, i18n.language, cfg.voiceProfile]);

    const handleClick = useCallback(() => {
        chat.interactionActions.dispatch('overlay', 'avatarChat.open', cfg as Record<string, any>);
    }, [chat.interactionActions, cfg]);

    return (
        <div className={`npc-bubble-wrap${appUI.streamNavOverlayActive ? ' npc-bubble-wrap--automove' : ''}`}>
            <span className="npc-bubble-avatar-wrap" aria-hidden>
                <img src={imageAvatarSvg} alt="" draggable={false} />
            </span>
            <div className="npc-bubble-body" onClick={handleClick}>
                <p className="npc-bubble-text">{greeting}</p>
                <button
                    type="button"
                    className={`npc-bubble-speaker${ttsPlaying ? ' npc-bubble-speaker--playing' : ''}`}
                    title={ttsPlaying ? t('common.stopListening') : t('common.listen')}
                    aria-label={ttsPlaying ? t('common.stopListening') : t('common.listen')}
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
