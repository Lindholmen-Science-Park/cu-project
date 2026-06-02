import React, { useEffect, useLayoutEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import bookmarkFlagUrl from '@icons/bookmarks/bookmark_flag.svg';
import closeXUrl from '@icons/restrooms/close-x.svg';
import { findActivePoiSheetElement, POI_SHEET_SELECTOR } from './poiSheetAnchor';
import { useBookmarkSave } from './BookmarkSaveContext';
import './BookmarkSavedToast.css';

const TOAST_GAP_PX = 21;

const BookmarkSavedToast: React.FC = () => {
    const { t } = useTranslation();
    const { savedToastVisible, dismissSavedToast } = useBookmarkSave();
    const [bottomPx, setBottomPx] = useState<number | null>(null);

    const updatePosition = React.useCallback(() => {
        const sheet = findActivePoiSheetElement();
        if (!sheet) {
            setBottomPx(null);
            return;
        }
        const rect = sheet.getBoundingClientRect();
        const viewportH = window.innerHeight;
        const toastBottomFromViewportBottom = viewportH - rect.top + TOAST_GAP_PX;
        setBottomPx(toastBottomFromViewportBottom);
    }, []);

    useLayoutEffect(() => {
        if (!savedToastVisible) {
            setBottomPx(null);
            return;
        }
        updatePosition();
        const sheet = findActivePoiSheetElement();
        if (!sheet) return;

        const ro = new ResizeObserver(() => updatePosition());
        ro.observe(sheet);
        window.addEventListener('resize', updatePosition);
        window.addEventListener('scroll', updatePosition, true);

        return () => {
            ro.disconnect();
            window.removeEventListener('resize', updatePosition);
            window.removeEventListener('scroll', updatePosition, true);
        };
    }, [savedToastVisible, updatePosition]);

    useEffect(() => {
        if (!savedToastVisible) return;
        const sheets = document.querySelectorAll(POI_SHEET_SELECTOR);
        const observers: MutationObserver[] = [];
        sheets.forEach((el) => {
            const mo = new MutationObserver(updatePosition);
            mo.observe(el, { attributes: true, attributeFilter: ['style', 'class'] });
            observers.push(mo);
        });
        return () => observers.forEach((mo) => mo.disconnect());
    }, [savedToastVisible, updatePosition]);

    if (!savedToastVisible) return null;

    const style: React.CSSProperties | undefined =
        bottomPx != null
            ? { bottom: `${bottomPx}px`, top: 'auto' }
            : { bottom: 'calc(28vh + 21px)' };

    return (
        <div
            className="bkm-saved-toast"
            role="status"
            aria-live="polite"
            aria-atomic="true"
            style={style}
        >
            <div className="bkm-saved-toast__row">
                <img
                    src={bookmarkFlagUrl}
                    alt=""
                    className="bkm-saved-toast__icon"
                    width={24}
                    height={24}
                />
                <p className="bkm-saved-toast__message">{t('bookmarks.savedTitle')}</p>
                <button
                    type="button"
                    className="bkm-saved-toast__close"
                    onClick={dismissSavedToast}
                    aria-label={t('common.close')}
                >
                    <img src={closeXUrl} alt="" width={23} height={23} />
                </button>
            </div>
        </div>
    );
};

export default BookmarkSavedToast;
