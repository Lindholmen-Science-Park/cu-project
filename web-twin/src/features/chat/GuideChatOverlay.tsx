import { useCallback, useEffect, useId, useMemo, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';

import { SUPPORTED_LANGUAGES, type SupportedLanguage } from '../../i18n';
import { GUIDE_AVATAR_ID } from '../../services/aiAgent';
import { speakText, type SpeechController } from '../../services/speakText';
import { usePrefs } from '../settings/PrefsContext';
import { useGuideChat } from './useGuideChat';

type GuideChatOverlayProps = {
  open: boolean;
  apiUrl: string;
  latitude?: number;
  longitude?: number;
  onClose: () => void;
};

export function GuideChatOverlay({ open, apiUrl, latitude, longitude, onClose }: GuideChatOverlayProps) {
  const { t, i18n } = useTranslation();
  const { prefs, setLanguage } = usePrefs();
  const { conversation, typing, send } = useGuideChat({
    apiUrl,
    uiLanguage: i18n.language,
    latitude,
    longitude,
  });
  const dialogRef = useRef<HTMLDivElement>(null);
  const closeRef = useRef<HTMLButtonElement>(null);
  const messagesRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLInputElement>(null);
  const speechRef = useRef<SpeechController | null>(null);
  const greetingSeeded = useRef(false);
  const titleId = useId();
  const [input, setInput] = useState('');
  const [playingIndex, setPlayingIndex] = useState<number | null>(null);
  const [liveAnnouncement, setLiveAnnouncement] = useState('');

  const greeting = t('interactions.avatar_saga.greeting');
  const quickActions = useMemo(
    () => [
      { id: 'navigate_help', label: t('interactions.avatar_saga.quickAction_navigate_help') },
      { id: 'horseshow_info', label: t('interactions.avatar_saga.quickAction_horseshow_info') },
    ],
    [t],
  );

  const rawMessages = conversation.getMessages(GUIDE_AVATAR_ID);
  useEffect(() => {
    if (!open || greetingSeeded.current) return;
    if (rawMessages.length === 0) {
      greetingSeeded.current = true;
      conversation.addMessage(GUIDE_AVATAR_ID, {
        role: 'assistant',
        text: greeting,
        quickActions,
      });
    } else {
      greetingSeeded.current = true;
    }
  }, [conversation, greeting, open, quickActions, rawMessages.length]);

  const messages = useMemo(() => {
    if (rawMessages.length === 0) return rawMessages;
    const first = rawMessages[0];
    if (first.role !== 'assistant') return rawMessages;
    return [{ ...first, text: greeting, quickActions }, ...rawMessages.slice(1)];
  }, [greeting, quickActions, rawMessages]);

  useEffect(() => {
    if (!open) return undefined;
    const previouslyFocused = document.activeElement as HTMLElement | null;
    closeRef.current?.focus();
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') {
        event.preventDefault();
        onClose();
        return;
      }
      if (event.key !== 'Tab' || !dialogRef.current) return;
      const focusable = dialogRef.current.querySelectorAll<HTMLElement>(
        'button, [href], input, select, textarea, [tabindex]:not([tabindex="-1"])',
      );
      if (focusable.length === 0) return;
      const first = focusable[0];
      const last = focusable[focusable.length - 1];
      if (event.shiftKey && document.activeElement === first) {
        event.preventDefault();
        last.focus();
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault();
        first.focus();
      }
    };
    document.addEventListener('keydown', onKeyDown);
    return () => {
      document.removeEventListener('keydown', onKeyDown);
      previouslyFocused?.focus();
      speechRef.current?.cancel({ notify: false });
      speechRef.current = null;
    };
  }, [open, onClose]);

  useEffect(() => {
    if (!open) return;
    messagesRef.current?.scrollTo({ top: messagesRef.current.scrollHeight });
  }, [open, messages, typing]);

  useEffect(() => {
    if (!open) return;
    const last = messages[messages.length - 1];
    if (typing) {
      setLiveAnnouncement(t('avatar.typing', { name: 'Saga' }));
      return;
    }
    if (last?.role === 'assistant' && last.text.trim()) {
      setLiveAnnouncement(last.text.trim());
    }
  }, [messages, open, t, typing]);

  const handleSend = useCallback(() => {
    const text = input.trim();
    if (!text) return;
    conversation.addMessage(GUIDE_AVATAR_ID, { role: 'user', text });
    setInput('');
    void send(text);
    inputRef.current?.focus();
  }, [conversation, input, send]);

  const handleQuickAction = useCallback(
    (label: string) => {
      conversation.addMessage(GUIDE_AVATAR_ID, { role: 'user', text: label });
      void send(label);
    },
    [conversation, send],
  );

  const handleListen = useCallback(
    (text: string, index: number, lang?: string) => {
      if (playingIndex === index) {
        speechRef.current?.cancel();
        speechRef.current = null;
        setPlayingIndex(null);
        return;
      }
      speechRef.current?.cancel({ notify: false });
      speechRef.current = speakText(text, {
        uiLang: lang ?? i18n.language,
        onEnd: () => setPlayingIndex((prev) => (prev === index ? null : prev)),
        onError: () => setPlayingIndex(null),
      });
      setPlayingIndex(index);
    },
    [i18n.language, playingIndex],
  );

  const handlePickerChange = useCallback(
    (messageIndex: number, next: SupportedLanguage) => {
      const current = String(prefs.language || i18n.language).split('-')[0];
      if (next === current) return;
      setLanguage(next);
      conversation.updateMessage(GUIDE_AVATAR_ID, messageIndex, {
        showLanguagePicker: false,
        languageSwitchMode: undefined,
      });
    },
    [conversation, i18n.language, prefs.language, setLanguage],
  );

  const handleSwitchYes = useCallback(
    (messageIndex: number) => {
      const msg = conversation.getMessages(GUIDE_AVATAR_ID)[messageIndex];
      if (!msg || msg.languageSwitchConfirmed === 'yes' || !msg.languageSwitchPendingId) return;
      setLanguage(msg.languageSwitchPendingId);
      conversation.updateMessage(GUIDE_AVATAR_ID, messageIndex, { languageSwitchConfirmed: 'yes' });
    },
    [conversation, setLanguage],
  );

  const handleSwitchNo = useCallback(
    (messageIndex: number) => {
      conversation.updateMessage(GUIDE_AVATAR_ID, messageIndex, {
        showLanguagePicker: false,
        languageSwitchMode: undefined,
        languageSwitchConfirmLang: undefined,
        languageSwitchPendingId: undefined,
      });
    },
    [conversation],
  );

  if (!open) return null;

  const canSend = input.trim().length > 0;
  const currentLang = String(prefs.language || i18n.language).split('-')[0];

  return (
    <div className="settings-backdrop settings-backdrop--chat">
      <button type="button" className="settings-backdrop__dismiss" aria-label={t('streaming.closeChat')} onClick={onClose} />
      <div
        ref={dialogRef}
        className="settings-dialog settings-dialog--chat"
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
      >
        <div className="settings-dialog__header">
          <h2 id={titleId}>Saga</h2>
          <button
            ref={closeRef}
            type="button"
            className="icon-button"
            onClick={onClose}
            aria-label={t('streaming.closeChat')}
          >
            <span aria-hidden="true">×</span>
          </button>
        </div>
        <div ref={messagesRef} className="guide-chat-messages">
          <div className="sr-only" role="status" aria-live="polite" aria-atomic="true">
            {liveAnnouncement}
          </div>
          {messages.map((message, index) => {
            const showConfirm = Boolean(message.showLanguagePicker && message.languageSwitchMode === 'confirm');
            const showPicker = Boolean(message.showLanguagePicker && message.languageSwitchMode === 'picker');
            const yesSelected = message.languageSwitchConfirmed === 'yes';
            const displayLang = showConfirm ? (message.languageSwitchConfirmLang ?? message.lang) : message.lang;
            const confirmTextId = `guide-chat-lang-confirm-${index}`;
            const confirmLabels = showConfirm
              ? i18n.getFixedT(message.languageSwitchConfirmLang ?? i18n.language)
              : t;
            return (
              <div key={`${message.role}-${index}`} className={`guide-chat-msg guide-chat-msg--${message.role}`}>
                <div className={`guide-chat-bubble${message.isError ? ' guide-chat-bubble--error' : ''}`}>
                  {message.role === 'assistant' ? (
                    <>
                      <div className="guide-chat-bubble-head">
                        <p id={showConfirm ? confirmTextId : undefined} className="guide-chat-bubble-text">
                          {message.text}
                        </p>
                        {!message.isError ? (
                          <button
                            type="button"
                            className="text-button text-button--on-light"
                            aria-pressed={playingIndex === index}
                            onClick={() => handleListen(message.text, index, displayLang)}
                          >
                            {playingIndex === index ? t('common.stopListening') : t('avatar.listen')}
                          </button>
                        ) : null}
                      </div>
                      {showConfirm ? (
                        <div
                          role="group"
                          aria-labelledby={confirmTextId}
                          className="guide-chat-actions"
                        >
                          <button
                            type="button"
                            className="text-button text-button--on-light"
                            aria-describedby={confirmTextId}
                            aria-pressed={yesSelected}
                            disabled={yesSelected}
                            onClick={() => handleSwitchYes(index)}
                          >
                            {confirmLabels('avatar.languageSwitchYes')}
                          </button>
                          <button
                            type="button"
                            className="text-button text-button--on-light"
                            aria-describedby={confirmTextId}
                            disabled={yesSelected}
                            onClick={() => handleSwitchNo(index)}
                          >
                            {confirmLabels('avatar.languageSwitchNo')}
                          </button>
                        </div>
                      ) : null}
                      {showPicker ? (
                        <label className="guide-chat-picker">
                          <span className="sr-only">{t('settings.language')}</span>
                          <select
                            className="settings-select"
                            value={currentLang}
                            onChange={(event) =>
                              handlePickerChange(index, event.target.value as SupportedLanguage)
                            }
                          >
                            {SUPPORTED_LANGUAGES.map((code) => (
                              <option key={code} value={code}>
                                {code.toUpperCase()}
                              </option>
                            ))}
                          </select>
                        </label>
                      ) : null}
                      {message.quickActions && message.quickActions.length > 0 ? (
                        <div className="guide-chat-actions">
                          {message.quickActions.map((action) => (
                            <button
                              key={action.id}
                              type="button"
                              className="text-button text-button--on-light"
                              onClick={() => handleQuickAction(action.label)}
                            >
                              {action.label}
                            </button>
                          ))}
                        </div>
                      ) : null}
                    </>
                  ) : (
                    message.text
                  )}
                </div>
              </div>
            );
          })}
          {typing ? (
            <div className="guide-chat-msg guide-chat-msg--assistant">
              <div className="guide-chat-bubble guide-chat-bubble--typing" aria-hidden="true">
                <span className="guide-chat-typing-dot" />
                <span className="guide-chat-typing-dot" />
                <span className="guide-chat-typing-dot" />
              </div>
            </div>
          ) : null}
        </div>
        <form
          className="guide-chat-input"
          onSubmit={(event) => {
            event.preventDefault();
            handleSend();
          }}
        >
          <label className="sr-only" htmlFor="guide-chat-input">
            {t('avatar.askQuestion')}
          </label>
          <input
            id="guide-chat-input"
            ref={inputRef}
            className="guide-chat-input__field"
            type="text"
            value={input}
            onChange={(event) => setInput(event.target.value)}
            placeholder={t('avatar.askQuestion')}
            autoComplete="off"
          />
          <button
            type="submit"
            className="text-button text-button--on-light"
            disabled={!canSend}
            aria-label={t('avatar.sendMessage')}
          >
            {t('common.send')}
          </button>
        </form>
      </div>
    </div>
  );
}
