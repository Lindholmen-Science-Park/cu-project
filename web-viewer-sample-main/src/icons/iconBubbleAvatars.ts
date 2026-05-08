/**
 * Proximity bubble avatars resolved by basename (`interactions.iconConfig` filenames).
 */
const iconBubbleAvatarModules = import.meta.glob('./map-markers/*_avatar.{svg,png,jpg,webp}', {
    eager: true,
    import: 'default',
}) as Record<string, string>;

export function resolveIconBubbleAvatarUrl(filename: string): string | null {
    for (const [path, url] of Object.entries(iconBubbleAvatarModules)) {
        if (path.endsWith(`/${filename}`)) return url;
    }
    return null;
}
