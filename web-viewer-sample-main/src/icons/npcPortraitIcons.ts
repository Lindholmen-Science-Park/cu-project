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
