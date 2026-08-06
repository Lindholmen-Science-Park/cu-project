/** Bookmark-only Figma glyphs — `icons/bookmarks/`. Shared close/export/delete reuse SettingsIcons (`PanelCloseIcon`, `export_icon.svg`, `SettingsDeleteChatIcon`). */
import { CuSvgFromRaw, SETTINGS_ICON_CONTAINER_PX } from '../controls/settings-icons/SettingsIcons';
import bookmarkIconRaw from '@icons/bookmarks/bookmark.svg?raw';
import bookmarkCardRibbonIconRaw from '@icons/bookmarks/bookmark_card_ribbon.svg?raw';
import dragHandleIconRaw from '@icons/bookmarks/drag_handle.svg?raw';
import reorderIconRaw from '@icons/bookmarks/reorder.svg?raw';
import locationPinIconRaw from '@icons/bookmarks/location_pin.svg?raw';
import editIconRaw from '@icons/bookmarks/edit.svg?raw';
import checkMarkIconRaw from '@icons/bookmarks/check_mark.svg?raw';
import arrowLeftIconRaw from '@icons/bookmarks/arrow_left.svg?raw';
import arrowRightIconRaw from '@icons/bookmarks/arrow_right.svg?raw';

/** Figma bookmark glyphs use a 24×24 artboard; reorder arrows use 16×16. */
export const BOOKMARK_ICON_CONTAINER_PX = SETTINGS_ICON_CONTAINER_PX;
export const BOOKMARK_ARROW_ICON_PX = 16;

/** Card thumbnail ribbon — glyph aspect ~14.4×19.25, not square. */
export const BOOKMARK_CARD_RIBBON_WIDTH_PX = 18;
export const BOOKMARK_CARD_RIBBON_HEIGHT_PX = 24;

type BookmarkIconProps = {
    width?: number | string;
    height?: number | string;
    fit?: 'fill' | 'contain';
} & React.HTMLAttributes<HTMLSpanElement>;

function bookmarkIcon(
    raw: string,
    defaultClassName: string,
    {
        className,
        width = BOOKMARK_ICON_CONTAINER_PX,
        height = BOOKMARK_ICON_CONTAINER_PX,
        fit,
        ...rest
    }: BookmarkIconProps,
) {
    return (
        <CuSvgFromRaw
            raw={raw}
            className={className ? `${defaultClassName} ${className}` : defaultClassName}
            width={width}
            height={height}
            fit={fit}
            {...rest}
        />
    );
}

/** Card ribbon, save modal title, POI bookmark CTA, saved toast. */
export function BookmarkRibbonIcon(props: BookmarkIconProps) {
    const { fit = 'contain', ...rest } = props;
    return bookmarkIcon(bookmarkIconRaw, 'bkm-icon bkm-icon--ribbon', { fit, ...rest });
}

/** Card thumbnail ribbon — cropped artboard, natural ~18×24 aspect. */
export function BookmarkCardRibbonIcon(props: BookmarkIconProps) {
    const {
        fit = 'contain',
        width = BOOKMARK_CARD_RIBBON_WIDTH_PX,
        height = BOOKMARK_CARD_RIBBON_HEIGHT_PX,
        ...rest
    } = props;
    return bookmarkIcon(bookmarkCardRibbonIconRaw, 'bkm-icon bkm-icon--card-ribbon', {
        fit,
        width,
        height,
        ...rest,
    });
}

/** Reorder bookmarks pill / banner action. */
export function BookmarkReorderIcon(props: BookmarkIconProps) {
    return bookmarkIcon(reorderIconRaw, 'bkm-icon bkm-icon--reorder', props);
}

/** Reorder mode — six-dot drag handle on cards. */
export function BookmarkDragHandleIcon(props: BookmarkIconProps) {
    return bookmarkIcon(dragHandleIconRaw, 'bkm-icon bkm-icon--drag-handle', props);
}

/** Location line under bookmark title. */
export function BookmarkLocationPinIcon(props: BookmarkIconProps) {
    return bookmarkIcon(locationPinIconRaw, 'bkm-icon bkm-icon--location', props);
}

/** Edit bookmark sheet/modal title and detail sheet action. */
export function BookmarkEditIcon(props: BookmarkIconProps) {
    return bookmarkIcon(editIconRaw, 'bkm-icon bkm-icon--edit', props);
}

/** Save / save-changes primary actions (inherits button text color). */
export function BookmarkCheckmarkIcon(props: BookmarkIconProps) {
    return bookmarkIcon(checkMarkIconRaw, 'bkm-icon bkm-icon--check', props);
}

/** Reorder mode — move card earlier (white circle). */
export function BookmarkArrowLeftIcon(props: BookmarkIconProps) {
    const {
        className,
        width = BOOKMARK_ARROW_ICON_PX,
        height = BOOKMARK_ARROW_ICON_PX,
        ...rest
    } = props;
    return (
        <CuSvgFromRaw
            raw={arrowLeftIconRaw}
            className={className ? `bkm-icon bkm-icon--arrow-left ${className}` : 'bkm-icon bkm-icon--arrow-left'}
            width={width}
            height={height}
            {...rest}
        />
    );
}

/** Reorder mode — move card later (purple circle). */
export function BookmarkArrowRightIcon(props: BookmarkIconProps) {
    const {
        className,
        width = BOOKMARK_ARROW_ICON_PX,
        height = BOOKMARK_ARROW_ICON_PX,
        ...rest
    } = props;
    return (
        <CuSvgFromRaw
            raw={arrowRightIconRaw}
            className={className ? `bkm-icon bkm-icon--arrow-right ${className}` : 'bkm-icon bkm-icon--arrow-right'}
            width={width}
            height={height}
            {...rest}
        />
    );
}
