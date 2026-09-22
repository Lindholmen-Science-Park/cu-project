import searchChatPlaceholderUrl from './figma/search_chat_placeholder.svg';

/** CMS portraits use query-free `iconUrl` (https). Missing image → empty. */
export function npcPortraitSrc(opts: {
    avatarId?: string;
    avatarImage?: string;
}): string | undefined {
    const image = String(opts.avatarImage || '').trim();
    if (image.startsWith('http://') || image.startsWith('https://')) {
        return image;
    }
    return undefined;
}

/**
 * Search-route Saga portrait. CMS `iconUrl` when the event has one;
 * otherwise the local placeholder (no event, or Saga with no icon).
 */
export function searchChatPortraitSrc(avatarImage?: string): string {
    return npcPortraitSrc({ avatarImage }) ?? searchChatPlaceholderUrl;
}
