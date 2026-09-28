import React, { useState, useCallback, useRef, useEffect } from 'react';
import { useTranslation } from 'react-i18next';
import { useAppUI, useChat, useControl, useStream, useSpatialSound, useVideo360 } from '../../contexts';
import { useNavTour } from '../../../cu/overlays/onboarding/navTour/NavTourContext';
import './NpcBubbleOverlay.css';
import { npcPortraitSrc } from '@icons/npcPortraitIcons';
import type { NearestNpcInfo } from '../../hooks/useControlHandlers';
import {
    speakText,
    ttsErrorKeyForCode,
    type SpeechController,
    type TtsErrorI18nKey,
    type TtsPlaybackStatus,
} from '../../../../services/speechSynthesis';
import TtsSpeakerIcon from '../TtsSpeakerIcon';
import { resolveInteractionConfigString } from '../../utils/cmsLocalizedString';

const NpcBubbleOverlayInner: React.FC<{ npc: NearestNpcInfo }> = ({ npc }) => {
    const { t, i18n } = useTranslation();
    const appUI = useAppUI();
    const chat = useChat();
    const [ttsPlaying, setTtsPlaying] = useState(false);
    const [ttsPlaybackStatus, setTtsPlaybackStatus] = useState<TtsPlaybackStatus | null>(null);
    const [ttsErrorKey, setTtsErrorKey] = useState<TtsErrorI18nKey | null>(null);
    const ttsControllerRef = useRef<SpeechController | null>(null);

    const cfg = npc.npcConfig;
    const chatEnabled = cfg.chatEnabled !== false;
    const avatarIconSrc = npcPortraitSrc({
        avatarId: cfg.avatarId,
        avatarImage: cfg.avatarImage,
    });
    const greeting =
        appUI.sagaWelcomeOnboardingVisible && npc.id === 'avatar_saga'
            ? t('onboarding.sagaGreeting')
            : resolveInteractionConfigString(cfg.greeting, i18n.language, t);

    const ttsStatusText = ttsErrorKey
        ? t(ttsErrorKey)
        : ttsPlaybackStatus === 'preparing'
            ? t('common.ttsPreparing')
            : ttsPlaybackStatus === 'playing'
                ? t('common.ttsPlaying')
                : '';

    // Cancel any in-flight TTS request/playback on unmount.
    useEffect(() => {
        return () => {
            ttsControllerRef.current?.cancel({ notify: false });
        };
    }, []);

    const handleSpeak = useCallback((e: React.MouseEvent) => {
        e.stopPropagation();
        if (ttsPlaying) {
            ttsControllerRef.current?.cancel();
            ttsControllerRef.current = null;
            setTtsPlaying(false);
            setTtsPlaybackStatus(null);
            setTtsErrorKey(null);
            return;
        }
        setTtsErrorKey(null);
        setTtsPlaybackStatus(null);
        ttsControllerRef.current = speakText(greeting, {
            uiLang: i18n.language,
            voiceProfile: cfg.voiceProfile,
            onStart: () => {
                setTtsPlaying(true);
                setTtsPlaybackStatus('preparing');
            },
            onStatus: (status) => {
                setTtsPlaying(true);
                setTtsPlaybackStatus(status);
            },
            onEnd: () => {
                setTtsPlaying(false);
                setTtsPlaybackStatus(null);
            },
            onError: (error) => {
                setTtsErrorKey(ttsErrorKeyForCode(error.code));
            },
        });
    }, [greeting, ttsPlaying, i18n.language, cfg.voiceProfile]);

    const handleClick = useCallback(() => {
        if (!chatEnabled) return;
        chat.interactionActions.dispatch('overlay', 'avatarChat.open', cfg as Record<string, unknown>);
    }, [chat.interactionActions, cfg, chatEnabled]);

    return (
        <div className={`npc-bubble-wrap${
            appUI.streamNavOverlayActive ? ' npc-bubble-wrap--automove' : ''
        }${appUI.sagaWelcomeOnboardingVisible ? ' npc-bubble-wrap--saga-welcome' : ''}`}>
            <span className="npc-bubble-avatar-wrap" aria-hidden>
                {avatarIconSrc ? (
                    <img src={avatarIconSrc} alt="" draggable={false} />
                ) : null}
            </span>
            <div className="npc-bubble-body">
                {chatEnabled ? (
                <button
                    type="button"
                    tabIndex={appUI.streamNavOverlayActive ? -1 : 0}
                    className="npc-bubble-open"
                    aria-label={t('avatar.openChatWithGuide')}
                    onClick={handleClick}
                >
                    <span className="npc-bubble-text">{greeting}</span>
                </button>
                ) : (
                <p className="npc-bubble-open npc-bubble-open--no-chat">
                    <span className="npc-bubble-text">{greeting}</span>
                </p>
                )}
                <button
                    type="button"
                    tabIndex={appUI.streamNavOverlayActive ? -1 : 0}
                    className={`npc-bubble-speaker${ttsPlaying ? ' npc-bubble-speaker--playing' : ''}`}
                    title={ttsPlaying ? t('common.stopListening') : t('common.listen')}
                    aria-label={ttsPlaying ? t('common.stopListening') : t('common.listen')}
                    aria-pressed={ttsPlaying}
                    onClick={handleSpeak}
                >
                    <TtsSpeakerIcon className="npc-bubble-speaker-icon" playing={ttsPlaying} />
                </button>
                {ttsStatusText ? (
                    <p
                        className={`npc-bubble-tts-status${ttsErrorKey ? ' npc-bubble-tts-status--error' : ''}`}
                        role={ttsErrorKey ? 'alert' : 'status'}
                        aria-live="polite"
                    >
                        {ttsStatusText}
                    </p>
                ) : null}
            </div>
        </div>
    );
};

const NpcBubbleOverlay: React.FC = () => {
    const ctrl = useControl();
    const stream = useStream();
    const appUI = useAppUI();
    const navTour = useNavTour();
    const spatialSound = useSpatialSound();
    const video360 = useVideo360();
    if (
        appUI.onboardingVisible
        || navTour.inTour
        || ctrl.avatarChatOpen
        || stream.sceneLoading
        || spatialSound.isOpen
        || video360.isOpen
        || !ctrl.nearestNpc
    ) return null;
    return <NpcBubbleOverlayInner npc={ctrl.nearestNpc} />;
};

export default NpcBubbleOverlay;
