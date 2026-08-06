import React from 'react';
import { CuSvgFromRaw, SETTINGS_ICON_CONTAINER_PX } from '../controls/settings-icons/SettingsIcons';
import bookmarkIconRaw from '@icons/bookmarks/bookmark.svg?raw';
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

type BookmarkIconProps = {
    width?: number | string;
    height?: number | string;
} & React.HTMLAttributes<HTMLSpanElement>;

function bookmarkIcon(
    raw: string,
    defaultClassName: string,
    {
        className,
        width = BOOKMARK_ICON_CONTAINER_PX,
        height = BOOKMARK_ICON_CONTAINER_PX,
        ...rest
    }: BookmarkIconProps,
) {
    return (
        <CuSvgFromRaw
            raw={raw}
            className={className ? `${defaultClassName} ${className}` : defaultClassName}
            width={width}
            height={height}
            {...rest}
        />
    );
}

/** Card ribbon, save modal title, POI bookmark CTA, saved toast. */
export function BookmarkRibbonIcon(props: BookmarkIconProps) {
    return bookmarkIcon(bookmarkIconRaw, 'bkm-icon bkm-icon--ribbon', props);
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
