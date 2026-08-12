import React from 'react';
import { useTranslation } from 'react-i18next';
import {
    PoiCardAccessibleIcon,
    PoiCardCleanIcon,
    PoiCardFeeIcon,
    PoiCardToiletSeatIcon,
    RestroomSheetAccessibleIcon,
    RestroomSheetCleanIcon,
    RestroomSheetFeeIcon,
    RestroomSheetToiletSeatIcon,
} from '../../streaming/widgets/RestroomIcons';

const CLEANING_SCHEDULE_I18N: Record<string, string> = {
    once_daily: 'search.poiCleaningOnceDaily',
    twice_daily: 'search.poiCleaningTwiceDaily',
};

export function formatFee(
    fee: unknown,
    t: (k: string, o?: Record<string, unknown>) => string,
): string {
    if (typeof fee !== 'number') return '\u2014';
    return fee === 0 ? t('search.poiFeeFree') : t('search.poiFeeAmount', { amount: fee });
}

export function formatCleaning(code: unknown, t: (k: string) => string): string {
    if (typeof code !== 'string') return '\u2014';
    const key = CLEANING_SCHEDULE_I18N[code];
    return key ? t(key) : String(code);
}

export interface PoiMetadataRowsProps {
    poiType: string;
    metadata: Record<string, unknown> | null | undefined;
    /** `card` = PoiInfoCard BEM; `sheet` = RestroomWidget sheet BEM. */
    variant?: 'card' | 'sheet';
}

const PoiMetadataRows: React.FC<PoiMetadataRowsProps> = ({
    poiType,
    metadata,
    variant = 'card',
}) => {
    const { t } = useTranslation();
    const md = metadata || {};

    const isAccessible = md.is_accessible === true;
    const fee = md.fee;
    const cleaning = md.cleaning_schedule;
    const seats = typeof md.toilet_seats === 'number' ? md.toilet_seats : null;

    const showAccessibility = poiType === 'restroom' || poiType === 'quiet_zone';
    const showFee = poiType === 'restroom' || poiType === 'quiet_zone';
    const showCleaning = poiType === 'restroom' || poiType === 'quiet_zone';
    const showSeats = poiType === 'restroom' && seats !== null;

    if (!showFee && !showAccessibility && !showCleaning && !showSeats) {
        return null;
    }

    const isSheet = variant === 'sheet';
    const infoClass = isSheet ? 'cu-restroom-widget__sheet-info' : 'cu-poi-info-card__info';
    const rowClass = isSheet ? 'cu-restroom-widget__sheet-info-row' : 'cu-poi-info-card__row';
    const labelClass = isSheet ? 'cu-restroom-widget__sheet-info-label' : 'cu-poi-info-card__row-label';
    const valueClass = isSheet ? 'cu-restroom-widget__sheet-info-value' : 'cu-poi-info-card__row-value';

    const FeeIcon = isSheet ? RestroomSheetFeeIcon : PoiCardFeeIcon;
    const AccessibleIcon = isSheet ? RestroomSheetAccessibleIcon : PoiCardAccessibleIcon;
    const CleanIcon = isSheet ? RestroomSheetCleanIcon : PoiCardCleanIcon;
    const SeatIcon = isSheet ? RestroomSheetToiletSeatIcon : PoiCardToiletSeatIcon;

    return (
        <div className={infoClass}>
            {showFee && (
                <div className={rowClass}>
                    <FeeIcon aria-hidden />
                    <span className={labelClass}>{t('search.toiletInfoFee')}</span>
                    <span className={valueClass}>{formatFee(fee, t)}</span>
                </div>
            )}
            {showAccessibility && (
                <div className={rowClass}>
                    <AccessibleIcon aria-hidden />
                    <span className={labelClass}>{t('search.toiletInfoAccessible')}</span>
                    <span className={valueClass}>
                        {isAccessible ? t('search.toiletInfoAccessibleYes') : t('search.toiletInfoAccessibleNo')}
                    </span>
                </div>
            )}
            {showCleaning && (
                <div className={rowClass}>
                    <CleanIcon aria-hidden />
                    <span className={labelClass}>{t('search.toiletInfoCleaning')}</span>
                    <span className={valueClass}>{formatCleaning(cleaning, t)}</span>
                </div>
            )}
            {showSeats && (
                <div className={rowClass}>
                    <SeatIcon aria-hidden />
                    <span className={labelClass}>{t('search.toiletInfoSeats')}</span>
                    <span className={valueClass}>{seats}</span>
                </div>
            )}
        </div>
    );
};

export default PoiMetadataRows;
