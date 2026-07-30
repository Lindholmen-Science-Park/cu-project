import { useState, useCallback, useRef } from 'react';
import type { AvatarChatMessage } from '../overlays/avatarChat/AvatarChatOverlay';

export interface ConversationStore {
    getMessages: (avatarId: string) => AvatarChatMessage[];
    addMessage: (avatarId: string, msg: AvatarChatMessage) => void;
    updateMessage: (avatarId: string, index: number, patch: Partial<AvatarChatMessage>) => void;
    hasConversation: (avatarId: string) => boolean;
    clearConversation: (avatarId: string) => void;
    clearAllConversations: () => void;
}

/**
 * Per-avatar conversation store that persists in React state for the
 * lifetime of the session (until page refresh). Closing the chat overlay
 * does NOT clear messages — users can continue conversations later.
 */
export function useConversationStore(): ConversationStore {
    const [store, setStore] = useState<Record<string, AvatarChatMessage[]>>({});
    const storeRef = useRef(store);
    storeRef.current = store;

    const getMessages = useCallback(
        (avatarId: string): AvatarChatMessage[] => storeRef.current[avatarId] ?? [],
        [],
    );

    const addMessage = useCallback(
        (avatarId: string, msg: AvatarChatMessage) => {
            setStore(prev => ({
                ...prev,
                [avatarId]: [...(prev[avatarId] ?? []), msg],
            }));
        },
        [],
    );

    const updateMessage = useCallback(
        (avatarId: string, index: number, patch: Partial<AvatarChatMessage>) => {
            setStore((prev) => {
                const msgs = prev[avatarId];
                if (!msgs || index < 0 || index >= msgs.length) return prev;
                const nextMsgs = [...msgs];
                nextMsgs[index] = { ...nextMsgs[index], ...patch };
                return { ...prev, [avatarId]: nextMsgs };
            });
        },
        [],
    );

    const hasConversation = useCallback(
        (avatarId: string): boolean => {
            const msgs = storeRef.current[avatarId];
            if (!msgs || msgs.length === 0) return false;
            return msgs.some(m => m.role === 'user');
        },
        [],
    );

    const clearConversation = useCallback(
        (avatarId: string) => {
            setStore(prev => {
                const next = { ...prev };
                delete next[avatarId];
                return next;
            });
        },
        [],
    );

    const clearAllConversations = useCallback(() => {
        setStore({});
    }, []);

    return {
        getMessages,
        addMessage,
        updateMessage,
        hasConversation,
        clearConversation,
        clearAllConversations,
    };
}
