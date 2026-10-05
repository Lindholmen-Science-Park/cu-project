import React from 'react';

/** Figma artboard default — 24×24 container. */
export const FIGMA_ICON_CONTAINER_PX = 24;
/** Include bookmarks/settings checkbox — 32×32 container. */
export const FIGMA_CHECKED_BOX_ICON_CONTAINER_PX = 32;
/** Text size slider Aa endpoints. */
export const FIGMA_FONT_SIZE_ICON_CONTAINER_PX = 30;
/** Bookmark card ribbon — cropped artboard ~18×24. */
export const FIGMA_BOOKMARK_CARD_RIBBON_WIDTH_PX = 18;
export const FIGMA_BOOKMARK_CARD_RIBBON_HEIGHT_PX = 24;
/** Bookmark reorder arrow circles. */
export const FIGMA_BOOKMARK_ARROW_ICON_PX = 16;
/** Event dropdown calendar — 18×20 artboard. */
export const FIGMA_EVENT_CALENDAR_WIDTH_PX = 18;
export const FIGMA_EVENT_CALENDAR_HEIGHT_PX = 20;
/** Search landing cards — 48×48 glyph. */
export const FIGMA_SEARCH_CARD_ICON_PX = 48;
/** Main menu action cards — 40×40 glyph. */
export const FIGMA_MENU_ACTION_ICON_PX = 40;
/** Sensory sheet crowd and loud glyphs. */
export const FIGMA_SENSORY_MODE_ICON_PX = 32;

export type CuSvgFromRawProps = {
    raw: string;
    width?: number | string;
    height?: number | string;
    fit?: 'fill' | 'contain';
} & React.HTMLAttributes<HTMLSpanElement>;

/** Render a Figma SVG string with `currentColor` inside a sized container. */
export function CuSvgFromRaw({
    raw,
    className,
    width,
    height,
    fit = 'fill',
    style,
    ...rest
}: CuSvgFromRawProps) {
    let svg = raw;
    if (width != null) svg = svg.replace(/\swidth="[^"]*"/, ' width="100%"');
    if (height != null) svg = svg.replace(/\sheight="[^"]*"/, ' height="100%"');
    if (fit === 'contain' && !/\spreserveAspectRatio=/.test(svg)) {
        svg = svg.replace('<svg ', '<svg preserveAspectRatio="xMidYMid meet" ');
    } else if (fit === 'fill' && !/\spreserveAspectRatio=/.test(svg)) {
        svg = svg.replace('<svg ', '<svg preserveAspectRatio="none" ');
    }
    if (/style="/.test(svg)) {
        svg = svg.replace(/<svg([^>]*?)style="/, '<svg$1style="color:inherit;');
    } else {
        svg = svg.replace('<svg ', '<svg style="color:inherit" ');
    }

    const containerStyle: React.CSSProperties = { display: 'inline-flex', lineHeight: 0, flexShrink: 0 };
    if (width != null) containerStyle.width = typeof width === 'number' ? `${width}px` : width;
    if (height != null) containerStyle.height = typeof height === 'number' ? `${height}px` : height;

    return (
        <span
            className={className ? `cu-settings-fa-icon ${className}` : 'cu-settings-fa-icon'}
            aria-hidden
            style={{ ...containerStyle, ...style }}
            {...rest}
            dangerouslySetInnerHTML={{ __html: svg }}
        />
    );
}
