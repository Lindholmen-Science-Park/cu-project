/** Bookmark panel — thin wrappers over canonical `@icons/FigmaIcons` exports. */
import {
    ArrowLeftIcon,
    ArrowRightIcon,
    BookmarkCardRibbonIcon as FigmaBookmarkCardRibbonIcon,
    BookmarkIcon,
    CheckMarkIcon,
    DragHandleIcon,
    EditIcon,
    FIGMA_BOOKMARK_ARROW_ICON_PX,
    FIGMA_BOOKMARK_CARD_RIBBON_HEIGHT_PX,
    FIGMA_BOOKMARK_CARD_RIBBON_WIDTH_PX,
    FIGMA_ICON_CONTAINER_PX,
    LocationPinIcon,
    ReorderIcon,
    type FigmaIconProps,
} from '@icons/FigmaIcons';

export const BOOKMARK_ICON_CONTAINER_PX = FIGMA_ICON_CONTAINER_PX;
export const BOOKMARK_ARROW_ICON_PX = FIGMA_BOOKMARK_ARROW_ICON_PX;
export const BOOKMARK_CARD_RIBBON_WIDTH_PX = FIGMA_BOOKMARK_CARD_RIBBON_WIDTH_PX;
export const BOOKMARK_CARD_RIBBON_HEIGHT_PX = FIGMA_BOOKMARK_CARD_RIBBON_HEIGHT_PX;

type BookmarkIconProps = FigmaIconProps;

function withBookmarkClass(base: string, className?: string) {
    return className ? `${base} ${className}` : base;
}

/** Card ribbon, save modal title, POI bookmark CTA, saved toast. */
export function BookmarkRibbonIcon({ className, ...props }: BookmarkIconProps) {
    return <BookmarkIcon className={withBookmarkClass('bkm-icon bkm-icon--ribbon', className)} {...props} />;
}

/** Card thumbnail ribbon — cropped artboard, natural ~18×24 aspect. */
export function BookmarkCardRibbonIcon({ className, ...props }: BookmarkIconProps) {
    return (
        <FigmaBookmarkCardRibbonIcon
            className={withBookmarkClass('bkm-icon bkm-icon--card-ribbon', className)}
            {...props}
        />
    );
}

/** Reorder bookmarks pill / banner action. */
export function BookmarkReorderIcon({ className, ...props }: BookmarkIconProps) {
    return <ReorderIcon className={withBookmarkClass('bkm-icon bkm-icon--reorder', className)} {...props} />;
}

/** Reorder mode — six-dot drag handle on cards. */
export function BookmarkDragHandleIcon({ className, ...props }: BookmarkIconProps) {
    return <DragHandleIcon className={withBookmarkClass('bkm-icon bkm-icon--drag-handle', className)} {...props} />;
}

/** Location line under bookmark title. */
export function BookmarkLocationPinIcon({ className, ...props }: BookmarkIconProps) {
    return <LocationPinIcon className={withBookmarkClass('bkm-icon bkm-icon--location', className)} {...props} />;
}

/** Edit bookmark sheet/modal title and detail sheet action. */
export function BookmarkEditIcon({ className, ...props }: BookmarkIconProps) {
    return <EditIcon className={withBookmarkClass('bkm-icon bkm-icon--edit', className)} {...props} />;
}

/** Save / save-changes primary actions (inherits button text color). */
export function BookmarkCheckmarkIcon({ className, ...props }: BookmarkIconProps) {
    return <CheckMarkIcon className={withBookmarkClass('bkm-icon bkm-icon--check', className)} {...props} />;
}

/** Reorder mode — move card earlier (white circle). */
export function BookmarkArrowLeftIcon({ className, ...props }: BookmarkIconProps) {
    return <ArrowLeftIcon className={withBookmarkClass('bkm-icon bkm-icon--arrow-left', className)} {...props} />;
}

/** Reorder mode — move card later (purple circle). */
export function BookmarkArrowRightIcon({ className, ...props }: BookmarkIconProps) {
    return <ArrowRightIcon className={withBookmarkClass('bkm-icon bkm-icon--arrow-right', className)} {...props} />;
}
