import React from 'react';
import { resolveRestroomDisplayKind } from '../utils/poiLocalizedTitle';
import {
    AccessibleToiletsIcon,
    ChangingTableIcon,
    CleanIcon,
    ClockIcon,
    CreditCardIcon,
    DistanceIcon,
    FemaleToiletsIcon,
    MaleToiletsIcon,
    ToiletSeatIcon,
    UnisexToiletsIcon,
    type FigmaIconProps,
} from '@icons/FigmaIcons';

type RestroomIconProps = FigmaIconProps;

const ICON_CONTAIN: Pick<FigmaIconProps, 'fit'> = { fit: 'contain' };

/** List card — default unisex restroom glyph (teal circle, white icon). */
export function RestroomCardUnisexIcon(props: RestroomIconProps) {
    return (
        <UnisexToiletsIcon
            className="cu-restroom-card__glyph-icon"
            width={32}
            height={32}
            {...ICON_CONTAIN}
            {...props}
        />
    );
}

/** List card — accessible restroom glyph (teal circle, white icon). */
export function RestroomCardAccessibleIcon(props: RestroomIconProps) {
    return (
        <AccessibleToiletsIcon
            className="cu-restroom-card__glyph-icon"
            width={32}
            height={32}
            {...ICON_CONTAIN}
            {...props}
        />
    );
}

/** List card — men's restroom glyph (teal circle, white icon). */
export function RestroomCardMaleIcon(props: RestroomIconProps) {
    return (
        <MaleToiletsIcon
            className="cu-restroom-card__glyph-icon"
            width={32}
            height={32}
            {...ICON_CONTAIN}
            {...props}
        />
    );
}

/** List card — women's restroom glyph (teal circle, white icon). */
export function RestroomCardFemaleIcon(props: RestroomIconProps) {
    return (
        <FemaleToiletsIcon
            className="cu-restroom-card__glyph-icon"
            width={32}
            height={32}
            {...ICON_CONTAIN}
            {...props}
        />
    );
}

export function RestroomFilterUnisexIcon(props: RestroomIconProps) {
    return (
        <UnisexToiletsIcon className="cu-restroom-widget__filter-type-icon" width={24} height={24} {...ICON_CONTAIN} {...props} />
    );
}

export function RestroomFilterMaleIcon(props: RestroomIconProps) {
    return (
        <MaleToiletsIcon className="cu-restroom-widget__filter-type-icon" width={24} height={24} {...ICON_CONTAIN} {...props} />
    );
}

export function RestroomFilterFemaleIcon(props: RestroomIconProps) {
    return (
        <FemaleToiletsIcon className="cu-restroom-widget__filter-type-icon" width={24} height={24} {...ICON_CONTAIN} {...props} />
    );
}

export function RestroomFilterAccessibleIcon(props: RestroomIconProps) {
    return (
        <AccessibleToiletsIcon className="cu-restroom-widget__filter-type-icon" width={24} height={24} {...ICON_CONTAIN} {...props} />
    );
}

export function RestroomFilterChangingTableIcon(props: RestroomIconProps) {
    return (
        <ChangingTableIcon className="cu-restroom-widget__filter-type-icon" width={24} height={24} {...ICON_CONTAIN} {...props} />
    );
}

export function RestroomMetaDistanceIcon(props: RestroomIconProps) {
    return (
        <DistanceIcon className="cu-restroom-card__meta-icon" width={16} height={16} {...ICON_CONTAIN} {...props} />
    );
}

export function RestroomMetaClockIcon(props: RestroomIconProps) {
    return (
        <ClockIcon className="cu-restroom-card__meta-icon" width={16} height={16} {...ICON_CONTAIN} {...props} />
    );
}

export function RestroomSheetFeeIcon(props: RestroomIconProps) {
    return (
        <CreditCardIcon className="cu-restroom-widget__sheet-info-icon" width={16} height={16} {...ICON_CONTAIN} {...props} />
    );
}

export function RestroomSheetAccessibleIcon(props: RestroomIconProps) {
    return (
        <AccessibleToiletsIcon className="cu-restroom-widget__sheet-info-icon" width={16} height={16} {...ICON_CONTAIN} {...props} />
    );
}

export function RestroomSheetCleanIcon(props: RestroomIconProps) {
    return (
        <CleanIcon className="cu-restroom-widget__sheet-info-icon" width={16} height={16} {...ICON_CONTAIN} {...props} />
    );
}

export function RestroomSheetToiletSeatIcon(props: RestroomIconProps) {
    return (
        <ToiletSeatIcon className="cu-restroom-widget__sheet-info-icon" width={16} height={16} {...ICON_CONTAIN} {...props} />
    );
}

/** POI info card row icons — same glyphs, card BEM class. */
export function PoiCardFeeIcon(props: RestroomIconProps) {
    return (
        <CreditCardIcon className="cu-poi-info-card__row-icon" width={16} height={16} {...ICON_CONTAIN} {...props} />
    );
}

export function PoiCardAccessibleIcon(props: RestroomIconProps) {
    return (
        <AccessibleToiletsIcon className="cu-poi-info-card__row-icon" width={16} height={16} {...ICON_CONTAIN} {...props} />
    );
}

export function PoiCardCleanIcon(props: RestroomIconProps) {
    return (
        <CleanIcon className="cu-poi-info-card__row-icon" width={16} height={16} {...ICON_CONTAIN} {...props} />
    );
}

export function PoiCardToiletSeatIcon(props: RestroomIconProps) {
    return (
        <ToiletSeatIcon className="cu-poi-info-card__row-icon" width={16} height={16} {...ICON_CONTAIN} {...props} />
    );
}

export type RestroomFilterKey = 'unisex' | 'men' | 'accessible' | 'women' | 'baby';

export const RESTROOM_FILTER_ICON: Record<RestroomFilterKey, React.FC<FigmaIconProps>> = {
    unisex: RestroomFilterUnisexIcon,
    men: RestroomFilterMaleIcon,
    women: RestroomFilterFemaleIcon,
    accessible: RestroomFilterAccessibleIcon,
    baby: RestroomFilterChangingTableIcon,
};

const RESTROOM_CARD_ICON = {
    women: RestroomCardFemaleIcon,
    men: RestroomCardMaleIcon,
    accessible: RestroomCardAccessibleIcon,
    unisex: RestroomCardUnisexIcon,
    unknown: RestroomCardUnisexIcon,
} as const;

/** List row glyph — matches ``resolvePoiLocalizedTitle`` / metadata flags. */
export function resolveRestroomCardIcon(
    metadata?: Record<string, unknown> | null,
): React.FC<FigmaIconProps> {
    const kind = resolveRestroomDisplayKind(metadata || {});
    return RESTROOM_CARD_ICON[kind];
}

/** Kit `coins_registry.json` coin types that represent restroom POIs. */
export type RestroomCoinType = 'unisex' | 'men' | 'women' | 'accessible' | 'changing_table';

const RESTROOM_COIN_TYPE_SET = new Set<string>(['unisex', 'men', 'women', 'accessible', 'changing_table']);

/** CMS ``icons[].type`` values → internal registry / pill glyph keys. */
const CMS_RESTROOM_COIN_TYPE_ALIASES: Record<string, RestroomCoinType> = {
    accessibleToilet: 'accessible',
    changingTable: 'changing_table',
};

const LEGACY_COIN_LABEL_TO_TYPE: Record<string, RestroomCoinType> = {
    'icon_unisex.svg': 'unisex',
    'icon_men.svg': 'men',
    'icon_women.svg': 'women',
    'icon_accessible.svg': 'accessible',
    'icon_changing_table.svg': 'changing_table',
};

export function resolveRestroomCoinType(coinType: string, labelIcon?: string): RestroomCoinType | null {
    if (RESTROOM_COIN_TYPE_SET.has(coinType)) return coinType as RestroomCoinType;
    const cmsAlias = CMS_RESTROOM_COIN_TYPE_ALIASES[coinType];
    if (cmsAlias) return cmsAlias;
    const legacy = labelIcon ? LEGACY_COIN_LABEL_TO_TYPE[labelIcon] : undefined;
    return legacy ?? null;
}

const RESTROOM_COIN_PILL_ICON: Record<RestroomCoinType, React.FC<FigmaIconProps>> = {
    unisex: UnisexToiletsIcon,
    men: MaleToiletsIcon,
    women: FemaleToiletsIcon,
    accessible: AccessibleToiletsIcon,
    changing_table: ChangingTableIcon,
};

/** Proximity pill — purple disc + white Figma glyph (IconBubbleOverlay). */
export function RestroomCoinPillIcon({
    coinType,
    ...props
}: RestroomIconProps & { coinType: string }) {
    const resolved = resolveRestroomCoinType(coinType);
    if (!resolved) return null;
    const Icon = RESTROOM_COIN_PILL_ICON[resolved];
    return (
        <Icon
            className="icon-bubble-coin-glyph"
            width={20}
            height={20}
            fit="contain"
            {...props}
        />
    );
}
