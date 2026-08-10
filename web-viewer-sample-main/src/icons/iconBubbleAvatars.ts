/**
 * Proximity bubble avatars resolved by basename (`interactions.iconConfig` filenames).
 *
 * Looks up `*_avatar.{svg,png,jpg,webp}` under `figma/` (360° / videobook world
 * icons) and non-restroom coin badge SVGs under `figma/` (`icon_elevator.svg`,
 * `icon_kiosk.svg`, etc.). Rich-media proximity pills use dedicated FigmaIcons;
 * spatial sound uses `headphones.svg`. Restroom coins use `@icons/figma/` glyphs
 * via `RestroomCoinPillIcon`; see `poi-coins.mdc`.
 */
const iconBubbleAvatarModules = import.meta.glob('./figma/*_avatar.{svg,png,jpg,webp}', {
    eager: true,
    import: 'default',
}) as Record<string, string>;

const coinIconModules = import.meta.glob('./figma/icon_*.svg', {
    eager: true,
    import: 'default',
}) as Record<string, string>;

const figmaIconImageModules = import.meta.glob('./figma/*.svg', {
    eager: true,
    import: 'default',
}) as Record<string, string>;

/** Legacy Kit basenames → canonical figma asset. */
const ICON_BUBBLE_AVATAR_ALIASES: Record<string, string> = {
    'headphones_avatar.svg': 'headphones.svg',
    'a_letter.svg': 'logo.svg',
};

export function resolveIconBubbleAvatarUrl(filename: string): string | null {
    const resolved = ICON_BUBBLE_AVATAR_ALIASES[filename] ?? filename;
    for (const [path, url] of Object.entries(iconBubbleAvatarModules)) {
        if (path.endsWith(`/${resolved}`)) return url;
    }
    for (const [path, url] of Object.entries(coinIconModules)) {
        if (path.endsWith(`/${resolved}`)) return url;
    }
    for (const [path, url] of Object.entries(figmaIconImageModules)) {
        if (path.endsWith(`/${resolved}`)) return url;
    }
    return null;
}
