import { useCallback, useRef, useState } from 'react';

import { i18nCodeForAiLang, parseLanguageSwitchPayload } from '../../services/aiLanguage';
import { GUIDE_AVATAR_ID, postAiChat } from '../../services/aiAgent';
import type { GuideChatMessage } from './chatTypes';
import { useConversationStore } from './useConversationStore';

type UseGuideChatArgs = {
  apiUrl: string;
  uiLanguage: string;
  latitude?: number;
  longitude?: number;
};

function newSessionId(): string {
  if (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function') {
    return crypto.randomUUID();
  }
  return `saga-${Date.now().toString(36)}`;
}

export function useGuideChat({ apiUrl, uiLanguage, latitude, longitude }: UseGuideChatArgs) {
  const conversation = useConversationStore();
  const [typing, setTyping] = useState(false);
  const sessionRef = useRef('');
  const abortRef = useRef<AbortController | null>(null);
  const uiLanguageRef = useRef(uiLanguage);
  uiLanguageRef.current = uiLanguage;
  const geoRef = useRef({ latitude, longitude });
  geoRef.current = { latitude, longitude };

  const ensureSession = useCallback(() => {
    if (!sessionRef.current) sessionRef.current = newSessionId();
    return sessionRef.current;
  }, []);

  const send = useCallback(
    async (text: string) => {
      const prompt = text.trim();
      if (!prompt) return;
      abortRef.current?.abort();
      const ac = new AbortController();
      abortRef.current = ac;
      setTyping(true);
      try {
        const reply = await postAiChat({
          url: apiUrl,
          prompt,
          sessionId: ensureSession(),
          appLanguage: uiLanguageRef.current,
          latitude: geoRef.current.latitude,
          longitude: geoRef.current.longitude,
          signal: ac.signal,
        });
        if (ac.signal.aborted) return;
        sessionRef.current = reply.sessionId || sessionRef.current;
        if (reply.proposedAction === 'switch_language' && !reply.isError) {
          const switchPayload = parseLanguageSwitchPayload(reply.actionPayload);
          const toId = switchPayload ? i18nCodeForAiLang(switchPayload.to) : undefined;
          if (switchPayload && toId) {
            const fromI18n = i18nCodeForAiLang(switchPayload.from) ?? uiLanguageRef.current.split('-')[0];
            conversation.addMessage(GUIDE_AVATAR_ID, {
              role: 'assistant',
              text: reply.text,
              lang: fromI18n,
              showLanguagePicker: true,
              languageSwitchMode: 'confirm',
              languageSwitchConfirmLang: fromI18n,
              languageSwitchPendingId: toId,
            });
          } else {
            conversation.addMessage(GUIDE_AVATAR_ID, {
              role: 'assistant',
              text: reply.text,
              lang: reply.language,
              showLanguagePicker: true,
              languageSwitchMode: 'picker',
            });
          }
          return;
        }
        const message: GuideChatMessage = {
          role: 'assistant',
          text: reply.text,
          lang: reply.language,
          isError: reply.isError,
        };
        conversation.addMessage(GUIDE_AVATAR_ID, message);
      } catch (error) {
        if (ac.signal.aborted) return;
        conversation.addMessage(GUIDE_AVATAR_ID, {
          role: 'assistant',
          text: "I'm having trouble connecting right now. Please try again in a moment.",
          isError: true,
          lang: uiLanguageRef.current,
        });
      } finally {
        if (!ac.signal.aborted) setTyping(false);
      }
    },
    [apiUrl, conversation, ensureSession],
  );

  return {
    avatarId: GUIDE_AVATAR_ID,
    conversation,
    typing,
    send,
  };
}
