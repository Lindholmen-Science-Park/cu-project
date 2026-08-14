import React, { useEffect, useMemo, useRef } from 'react';
import { useTranslation } from 'react-i18next';
import { resolvePoiLocalizedTitle } from '../../streaming/utils/poiLocalizedTitle';
import PoiSheetHeaderActions from '../bookmarks/PoiSheetHeaderActions';
import type { BookmarkSaveInput } from '../bookmarks/bookmarkTypes';
import { useBookmarkSave } from '../bookmarks/BookmarkSaveContext';
import { parseElevatorRide, type ElevatorRideDestination } from './elevatorRideTypes';
import PoiMetadataRows from './PoiMetadataRows';
import { useModalAccessibility } from '../../streaming/hooks/useModalAccessibility';
import './PoiInfoCard.css';

export interface PoiInfoCardProps {
    /** POI category — 'restroom' | 'quiet_zone' | 'exit' | future types. Drives which info rows render. */
    poiType: string;
    /** Full metadata entry (POI JSON row or CMS-normalized snake_case dict). */
    metadata: Record<string, unknown> | null | undefined;
    /** Legacy Kit English label; ignored when a structured localized title exists. */
    displayName?: string;
    /** Close handler — invoked on close button, backdrop tap, or Escape. */
    onClose: () => void;
    /** Teleport to another floor (NavShortcuts spawn); used for elevator coins only. */
    onElevatorRide?: (primPath: string) => void;
    /** Save-time Kit hints (coin POI world position). */
    xformId?: string;
    primPath?: string;
}

/**
 * Info-only POI detail card. Slides up from the bottom of the viewport,
 * matches the visual language of the restroom/quiet-zone widget detail
 * sheets but renders **no** action buttons (no Take Me There / Get
 * directions). Used by the coin-click flow where the user has already
 * physically approached the POI in 3D space; navigating to it would be
 * redundant.
 */
function destinationLabel(
    dest: ElevatorRideDestination,
    t: (k: string, o?: Record<string, unknown>) => string,
): string {
    const key = dest.i18n_key?.trim();
    if (key && key.length > 0) {
        const translated = t(key);
        if (translated !== key) return translated;
    }
    if (dest.label_en?.trim()) return dest.label_en.trim();
    return dest.node_id;
}

const PoiInfoCard: React.FC<PoiInfoCardProps> = ({
    poiType,
    metadata,
    displayName,
    onClose,
    onElevatorRide,
    xformId,
    primPath,
}) => {
    const { t } = useTranslation();
    const { saveModalOpen } = useBookmarkSave();

    const dialogRef = useRef<HTMLDivElement>(null);
    useModalAccessibility(dialogRef);

    useEffect(() => {
        const onKey = (e: KeyboardEvent) => {
            if (e.key === 'Escape' && !saveModalOpen) onClose();
        };
        window.addEventListener('keydown', onKey);
        return () => window.removeEventListener('keydown', onKey);
    }, [onClose, saveModalOpen]);

    const md = metadata || {};
    const title = useMemo(() => {
        const m = metadata || {};
        const localized = resolvePoiLocalizedTitle(poiType, m, t);
        if (localized) return localized;
        if (poiType === 'restroom') return t('search.findToilet');
        if (typeof displayName === 'string' && displayName.trim()) return displayName;
        if (typeof m.display_name === 'string' && (m.display_name as string).trim()) return m.display_name as string;
        if (poiType === 'quiet_zone') return t('search.findQuietArea');
        if (poiType === 'exit') return t('search.poiNameEmergencyExit');
        return t('search.findToilet');
    }, [poiType, metadata, t, displayName]);

    const elevatorRide = useMemo(
        () => (poiType === 'elevator' ? parseElevatorRide(md) : null),
        [poiType, md],
    );
    const showElevatorRide = Boolean(elevatorRide?.destinations.length && onElevatorRide);

    const bookmarkInput = useMemo((): BookmarkSaveInput => ({
        defaultName: title,
        poiType,
        primPath,
        xformId,
        displayName,
        metadata: metadata ?? undefined,
    }), [title, poiType, primPath, xformId, displayName, metadata]);

    return (
        <div
            ref={dialogRef}
            className="cu-poi-info-card-root"
            role="dialog"
            aria-modal="true"
            aria-labelledby="cu-poi-info-card-title"
        >
            <button
                type="button"
                className="cu-poi-info-card__backdrop"
                aria-label={t('common.close')}
                onClick={onClose}
            />
            <div
                className="cu-poi-info-card__sheet"
                role="region"
                aria-labelledby="cu-poi-info-card-title"
            >
                <div className="cu-poi-info-card__handle" aria-hidden />
                <div className="cu-poi-info-card__head">
                    <h2 id="cu-poi-info-card-title" className="cu-poi-info-card__title">
                        {title}
                    </h2>
                    <PoiSheetHeaderActions
                        bookmarkInput={bookmarkInput}
                        onClose={onClose}
                    />
                </div>
                <PoiMetadataRows poiType={poiType} metadata={metadata} variant="card" />
                {showElevatorRide && elevatorRide && (
                    <div className="cu-poi-info-card__elevator">
                        <h3 className="cu-poi-info-card__elevator-heading">{t('coin.elevatorUse')}</h3>
                        <ul className="cu-poi-info-card__elevator-list">
                            {elevatorRide.destinations.map((dest) => {
                                const label = destinationLabel(dest, t);
                                return (
                                    <li key={dest.node_id}>
                                        <button
                                            type="button"
                                            className="cu-poi-info-card__elevator-btn"
                                            onClick={() => onElevatorRide?.(dest.prim_path)}
                                        >
                                            {label}
                                        </button>
                                    </li>
                                );
                            })}
                        </ul>
                    </div>
                )}
            </div>
        </div>
    );
};

export default PoiInfoCard;
