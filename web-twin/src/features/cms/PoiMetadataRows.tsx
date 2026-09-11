import { useTranslation } from 'react-i18next';

import { pinKindToPoiType } from '../../services/poiLocalizedTitle';
import type { PinKind } from '../../services/cmsRows';

const CLEANING_SCHEDULE_I18N: Record<string, string> = {
  once_daily: 'search.poiCleaningOnceDaily',
  twice_daily: 'search.poiCleaningTwiceDaily',
};

function formatFee(fee: unknown, t: (key: string, options?: Record<string, unknown>) => string): string {
  if (typeof fee !== 'number') return '\u2014';
  return fee === 0 ? t('search.poiFeeFree') : t('search.poiFeeAmount', { amount: fee });
}

function formatCleaning(code: unknown, t: (key: string) => string): string {
  if (typeof code !== 'string') return '\u2014';
  const key = CLEANING_SCHEDULE_I18N[code];
  return key ? t(key) : String(code);
}

type PoiMetadataRowsProps = {
  kind: PinKind;
  metadata: Record<string, unknown> | null | undefined;
};

export function PoiMetadataRows({ kind, metadata }: PoiMetadataRowsProps) {
  const { t } = useTranslation();
  const md = metadata || {};
  const poiType = pinKindToPoiType(kind);
  const isAccessible = md.isAccessible === true;
  const fee = md.fee;
  const cleaning = md.cleaningSchedule;
  const seats = typeof md.toiletSeats === 'number' ? md.toiletSeats : null;

  const showAccessibility = poiType === 'restroom' || poiType === 'quiet_zone';
  const showFee = poiType === 'restroom' || poiType === 'quiet_zone';
  const showCleaning = poiType === 'restroom' || poiType === 'quiet_zone';
  const showSeats = poiType === 'restroom' && seats !== null;

  if (!showFee && !showAccessibility && !showCleaning && !showSeats) {
    return null;
  }

  return (
    <dl className="poi-meta">
      {showFee ? (
        <div className="poi-meta__row">
          <dt>{t('search.toiletInfoFee')}</dt>
          <dd>{formatFee(fee, t)}</dd>
        </div>
      ) : null}
      {showAccessibility ? (
        <div className="poi-meta__row">
          <dt>{t('search.toiletInfoAccessible')}</dt>
          <dd>{isAccessible ? t('search.toiletInfoAccessibleYes') : t('search.toiletInfoAccessibleNo')}</dd>
        </div>
      ) : null}
      {showCleaning ? (
        <div className="poi-meta__row">
          <dt>{t('search.toiletInfoCleaning')}</dt>
          <dd>{formatCleaning(cleaning, t)}</dd>
        </div>
      ) : null}
      {showSeats ? (
        <div className="poi-meta__row">
          <dt>{t('search.toiletInfoSeats')}</dt>
          <dd>{seats}</dd>
        </div>
      ) : null}
    </dl>
  );
}
