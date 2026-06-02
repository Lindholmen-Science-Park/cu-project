import React, { useCallback, useRef } from 'react';
import { useTranslation } from 'react-i18next';
import bookmarkEditUrl from '@icons/bookmarks/bookmark_edit.svg';
import sheetSignpostUrl from '@icons/restrooms/sheet-signpost.svg';
import pinScandinaviumUrl from '@icons/map-markers/Pin_scandinavium.svg';
import PoiSheetHeaderActions from './PoiSheetHeaderActions';
import { useControl, useEnvironment, useNavigation } from '../../streaming/contexts';
import { useModalAccessibility } from '../../streaming/hooks/useModalAccessibility';
import type { BookmarkEntry } from './bookmarkTypes';
import { getBookmarkLocationName } from './bookmarkStorage';
import {
    bookmarkCanGetDirections,
    bookmarkCanTeleport,
    runBookmarkGetDirections,
    runBookmarkTeleport,
} from './bookmarkNavigation';
import '../../streaming/widgets/RestroomWidget.css';
import './BookmarkDetailSheet.css';

interface BookmarkDetailSheetProps {
    bookmark: BookmarkEntry;
    onClose: () => void;
    onEdit: () => void;
    onNavigate: () => void;
}

const BookmarkDetailSheet: React.FC<BookmarkDetailSheetProps> = ({
    bookmark,
    onClose,
    onEdit,
    onNavigate,
}) => {
    const { t } = useTranslation();
    const nav = useNavigation();
    const ctrl = useControl();
    const env = useEnvironment();
    const sheetRef = useRef<HTMLDivElement>(null);
    const locationName = getBookmarkLocationName(bookmark);

    useModalAccessibility(sheetRef, { enabled: true });

    const navCtx = {
        t,
        currentCamera: env.currentCamera,
        setCurrentCamera: env.setCurrentCamera,
        clearPoiRouteState: nav.clearPoiRouteState,
        setBirdEyeRoutePoints: ctrl.setBirdEyeRoutePoints,
        forceActivatePinRoute: nav.forceActivatePinRoute,
        forceActivatePoiRoute: nav.forceActivatePoiRoute,
        handlePoiTeleport: nav.handlePoiTeleport,
    };

    const canDirections = bookmarkCanGetDirections(bookmark);
    const canTeleport = bookmarkCanTeleport(bookmark);

    const handleGetDirections = useCallback(() => {
        runBookmarkGetDirections(bookmark, navCtx);
        onNavigate();
    }, [bookmark, navCtx, onNavigate]);

    const handleTeleport = useCallback(() => {
        runBookmarkTeleport(bookmark, navCtx);
        onNavigate();
    }, [bookmark, navCtx, onNavigate]);

    return (
        <div
            className="cu-restroom-widget cu-restroom-widget--sheet-open bkm-detail-host"
            role="presentation"
            style={{ background: 'transparent', zIndex: 10055, pointerEvents: 'none' }}
        >
            <div
                ref={sheetRef}
                className="cu-restroom-widget__sheet bkm-detail-sheet"
                role="dialog"
                aria-modal="true"
                aria-labelledby="bkm-detail-sheet-title"
                style={{ pointerEvents: 'auto' }}
            >
                <div className="cu-restroom-widget__sheet-handle" aria-hidden />
                <div className="cu-restroom-widget__sheet-head bkm-detail-sheet__head">
                    <div className="bkm-detail-sheet__title-block">
                        <h2 id="bkm-detail-sheet-title" className="cu-restroom-widget__sheet-title">
                            {bookmark.name}
                        </h2>
                        <div className="bkm-detail-sheet__location">
                            <img src={pinScandinaviumUrl} alt="" width={16} height={16} />
                            <span>{locationName}</span>
                        </div>
                    </div>
                    <div className="bkm-detail-sheet__head-actions">
                        <button
                            type="button"
                            className="bkm-detail-sheet__icon-btn"
                            onClick={onEdit}
                            aria-label={t('bookmarks.detailEditAria')}
                            title={t('bookmarks.detailEditAria')}
                        >
                            <img src={bookmarkEditUrl} alt="" width={22} height={22} />
                        </button>
                        <PoiSheetHeaderActions
                            showBookmark={false}
                            onClose={onClose}
                            closeAriaLabel={t('bookmarks.detailCloseAria')}
                        />
                    </div>
                </div>
                <div className="cu-restroom-widget__sheet-actions">
                    <button
                        type="button"
                        className="cu-restroom-widget__btn cu-restroom-widget__btn--go"
                        disabled={!canDirections}
                        onClick={handleGetDirections}
                    >
                        <img
                            src={sheetSignpostUrl}
                            alt=""
                            className="cu-restroom-widget__btn-lead-icon"
                            width={20}
                            height={20}
                        />
                        {t('bookmarks.getDirections')}
                    </button>
                    {canTeleport ? (
                        <button
                            type="button"
                            className="cu-restroom-widget__btn cu-restroom-widget__btn--tele"
                            onClick={handleTeleport}
                        >
                            {t('bookmarks.teleportThere')}
                        </button>
                    ) : null}
                </div>
            </div>
        </div>
    );
};

export default BookmarkDetailSheet;
