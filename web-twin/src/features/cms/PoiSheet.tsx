import { useEffect, useId, useRef } from 'react';
import { useTranslation } from 'react-i18next';

import type { CmsPin } from '../../services/cmsRows';
import { pinDisplayTitle, pinKindToPoiType } from '../../services/poiLocalizedTitle';
import { PoiMetadataRows } from './PoiMetadataRows';

type PoiSheetProps = {
  pin: CmsPin;
  onClose: () => void;
  onOpenMedia: (pin: CmsPin) => void;
  onGetDirections: (pin: CmsPin) => void;
  routing?: boolean;
};

export function PoiSheet({ pin, onClose, onOpenMedia, onGetDirections, routing = false }: PoiSheetProps) {
  const { t } = useTranslation();
  const dialogRef = useRef<HTMLDivElement>(null);
  const closeRef = useRef<HTMLButtonElement>(null);
  const titleId = useId();
  const title = pinDisplayTitle(pin, t);
  const amenityType = pinKindToPoiType(pin.kind);

  useEffect(() => {
    const previouslyFocused = document.activeElement as HTMLElement | null;
    closeRef.current?.focus();
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') {
        event.preventDefault();
        onClose();
      }
    };
    document.addEventListener('keydown', onKeyDown);
    return () => {
      document.removeEventListener('keydown', onKeyDown);
      previouslyFocused?.focus();
    };
  }, [onClose]);

  const canPlay = Boolean(
    pin.mediaKind && pin.mediaUrl && (pin.mediaUrl.startsWith('http') || pin.mediaUrl.startsWith('/')),
  );

  return (
    <div className="settings-backdrop">
      <button type="button" className="settings-backdrop__dismiss" aria-label={t('poi.close')} onClick={onClose} />
      <div ref={dialogRef} className="settings-dialog" role="dialog" aria-modal="true" aria-labelledby={titleId}>
        <div className="settings-dialog__header">
          <h2 id={titleId}>{title}</h2>
          <button ref={closeRef} type="button" className="icon-button" onClick={onClose} aria-label={t('poi.close')}>
            <span aria-hidden="true">×</span>
          </button>
        </div>
        <div className="settings-dialog__body">
          {!amenityType ? <p className="poi-kind">{t(`poi.kind.${pin.kind}`)}</p> : null}
          <PoiMetadataRows kind={pin.kind} metadata={pin.metadata} />
          <button
            type="button"
            className="text-button text-button--on-light"
            onClick={() => onGetDirections(pin)}
            disabled={routing}
            aria-busy={routing}
          >
            {routing ? t('search.findingDirections') : t('search.toiletGetDirections')}
          </button>
          {canPlay ? (
            <button type="button" className="text-button text-button--on-light" onClick={() => onOpenMedia(pin)}>
              {t('poi.openMedia')}
            </button>
          ) : null}
        </div>
      </div>
    </div>
  );
}
