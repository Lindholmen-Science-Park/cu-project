import { useEffect, useId, useRef } from 'react';
import { useTranslation } from 'react-i18next';

import type { CmsPin } from '../../services/cmsRows';
import { Video360Player } from './Video360Player';
import { VideobookPlayer } from './VideobookPlayer';

type MediaOverlayProps = {
  pin: CmsPin;
  onClose: () => void;
};

export function MediaOverlay({ pin, onClose }: MediaOverlayProps) {
  const { t } = useTranslation();
  const closeRef = useRef<HTMLButtonElement>(null);
  const titleId = useId();
  const src = pin.mediaUrl || '';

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

  return (
    <div className="media-overlay" role="dialog" aria-modal="true" aria-labelledby={titleId}>
      <div className="media-overlay__bar">
        <h2 id={titleId}>{pin.title}</h2>
        <button ref={closeRef} type="button" className="icon-button icon-button--on-dark" onClick={onClose} aria-label={t('media.close')}>
          <span aria-hidden="true">×</span>
        </button>
      </div>
      <div className="media-overlay__stage">
        {pin.mediaKind === 'video360' ? <Video360Player src={src} /> : null}
        {pin.mediaKind === 'videobook' ? <VideobookPlayer src={src} chapters={pin.chapters} /> : null}
        {pin.mediaKind === 'spatialSound' ? (
          <audio className="media-audio" src={src} controls autoPlay />
        ) : null}
      </div>
    </div>
  );
}
