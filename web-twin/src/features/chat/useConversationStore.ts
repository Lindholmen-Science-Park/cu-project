import { useCallback, useRef, useState } from 'react';

import type { GuideChatMessage } from './chatTypes';

export type ConversationStore = {
  getMessages: (avatarId: string) => GuideChatMessage[];
  addMessage: (avatarId: string, msg: GuideChatMessage) => void;
  updateMessage: (avatarId: string, index: number, patch: Partial<GuideChatMessage>) => void;
};

export function useConversationStore(): ConversationStore {
  const [store, setStore] = useState<Record<string, GuideChatMessage[]>>({});
  const storeRef = useRef(store);
  storeRef.current = store;

  const getMessages = useCallback(
    (avatarId: string): GuideChatMessage[] => storeRef.current[avatarId] ?? [],
    [],
  );

  const addMessage = useCallback((avatarId: string, msg: GuideChatMessage) => {
    setStore((prev) => ({
      ...prev,
      [avatarId]: [...(prev[avatarId] ?? []), msg],
    }));
  }, []);

  const updateMessage = useCallback((avatarId: string, index: number, patch: Partial<GuideChatMessage>) => {
    setStore((prev) => {
      const msgs = prev[avatarId];
      if (!msgs || index < 0 || index >= msgs.length) return prev;
      const nextMsgs = [...msgs];
      nextMsgs[index] = { ...nextMsgs[index], ...patch };
      return { ...prev, [avatarId]: nextMsgs };
    });
  }, []);

  return { getMessages, addMessage, updateMessage };
}
