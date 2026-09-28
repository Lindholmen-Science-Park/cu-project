import type { VideoBookEntry } from '../../cu/videobook/VideoBookOverlay';
import type { SpatialSoundEntry } from '../contexts/SpatialSoundContext';
import type { Video360Entry } from '../contexts/Video360Context';
import type { CoinPoiPayload } from '../hooks/useControlHandlers';
import {
    resolveInteractionConfigString,
    resolveMediaUrl,
} from './cmsLocalizedString';
import { resolvePoiLocalizedTitle, type PoiTitleTranslate } from './poiLocalizedTitle';

export type VideobookOpenSetters = {
    setVideobookShowEntrySplash: (show: boolean) => void;
    setVideobookEntry: (entry: VideoBookEntry) => void;
    setVideobookOpen: (open: boolean) => void;
};

export type CoinPoiOpenSetters = {
    setCoinPoiPayload: (payload: CoinPoiPayload) => void;
    setCoinPoiOpen: (open: boolean) => void;
};

export type NearestIconLike = {
    id?: string;
    iconConfig?: Record<string, any>;
} | null | undefined;

type Translate = (key: string) => string;

/**
 * Prefer the proximity-pill `iconConfig` when it is the same icon as a
 * 3D-click payload. Click messages can drop or nest media URLs; the pill
 * already uses `iconNearestUpdate`.
 */
export function pickNearestIconConfig(
    payload: Record<string, any> | null | undefined,
    nearest: NearestIconLike,
): Record<string, any> | null {
    const payloadId = String(payload?.iconId || '');
    const nearestCfg = nearest?.iconConfig;
    const nearestId = String(nearestCfg?.iconId || nearest?.id || '');
    if (nearestCfg && payloadId && nearestId === payloadId) {
        return { ...payload, ...nearestCfg };
    }
    return payload ?? nearestCfg ?? null;
}

function iconIdOf(cfg: Record<string, any>): string {
    return String(cfg.iconId || '');
}

function primPathOf(cfg: Record<string, any>): string | undefined {
    if (typeof cfg.primPath === 'string' && cfg.primPath.trim()) {
        return cfg.primPath.trim();
    }
    const name = String(cfg.iconName || cfg.iconId || '').trim();
    return name ? `/World/${name}` : undefined;
}

export function spatialSoundEntryFromIconConfig(
    cfg: Record<string, any> | null | undefined,
    language: string,
    t: Translate,
): SpatialSoundEntry | null {
    if (!cfg) return null;
    const iconId = iconIdOf(cfg);
    if (!iconId) return null;
    return {
        id: iconId,
        iconId,
        title: resolveInteractionConfigString(cfg.title, language, t),
        soundUrl: resolveMediaUrl(cfg.soundUrl ?? cfg.media?.soundUrl, language),
        soundTitle: resolveInteractionConfigString(cfg.soundTitle, language, t),
        captionsUrl: resolveMediaUrl(cfg.captionsUrl, language) || undefined,
        primPath: primPathOf(cfg),
    };
}

export function video360EntryFromIconConfig(
    cfg: Record<string, any> | null | undefined,
    language: string,
    t: Translate,
): Video360Entry | null {
    if (!cfg) return null;
    const iconId = iconIdOf(cfg);
    if (!iconId) return null;
    const rawUrl = cfg.videoUrl ?? cfg.media?.videoUrl;
    return {
        id: iconId,
        iconId,
        title: resolveInteractionConfigString(cfg.title, language, t),
        videoUrl: resolveMediaUrl(rawUrl, language),
        videoTitle: resolveInteractionConfigString(cfg.videoTitle, language, t),
        captionsUrl: resolveMediaUrl(cfg.captionsUrl, language) || undefined,
        primPath: primPathOf(cfg),
    };
}

export function videobookEntryFromIconConfig(
    cfg: Record<string, any> | null | undefined,
    language: string,
    t: Translate,
): VideoBookEntry | null {
    if (!cfg) return null;
    const iconId = iconIdOf(cfg);
    if (!iconId) return null;
    const chapters = Array.isArray(cfg.chapters) ? cfg.chapters : [];
    const rawUrl = cfg.videoUrl ?? cfg.media?.videoUrl;
    return {
        id: iconId,
        iconId,
        title: resolveInteractionConfigString(cfg.title, language, t),
        videoUrl: resolveMediaUrl(rawUrl, language),
        captionsUrl: resolveMediaUrl(cfg.captionsUrl, language) || undefined,
        chapters: chapters.map((ch: { id?: string; label?: unknown; timestampSeconds?: number }) => ({
            id: String(ch.id || ''),
            label: resolveInteractionConfigString(ch.label, language, t),
            timestampSeconds: Number(ch.timestampSeconds || 0),
        })),
    };
}

export function openSpatialSoundFromIconConfig(
    open: (entry: SpatialSoundEntry) => void,
    cfg: Record<string, any> | null | undefined,
    language: string,
    t: Translate,
): boolean {
    const entry = spatialSoundEntryFromIconConfig(cfg, language, t);
    if (!entry) return false;
    open(entry);
    return true;
}

export function openVideo360FromIconConfig(
    open: (entry: Video360Entry) => void,
    cfg: Record<string, any> | null | undefined,
    language: string,
    t: Translate,
): boolean {
    const entry = video360EntryFromIconConfig(cfg, language, t);
    if (!entry) return false;
    open(entry);
    return true;
}

/** Same open sequence for the proximity pill and Kit `videobook.open`. */
export function openVideobookFromIconConfig(
    ctrl: VideobookOpenSetters,
    cfg: Record<string, any> | null | undefined,
    language: string,
    t: Translate,
): boolean {
    const entry = videobookEntryFromIconConfig(cfg, language, t);
    if (!entry) return false;
    ctrl.setVideobookShowEntrySplash(true);
    ctrl.setVideobookEntry(entry);
    ctrl.setVideobookOpen(true);
    return true;
}

/**
 * POI coin detail card. Production opens this from the proximity pill only
 * (no pick collider). Kit `coinPoi.open` is unused leftover and calls this
 * same helper if a click path is wired later.
 */
export function coinPoiPayloadFromIconConfig(
    cfg: Record<string, any> | null | undefined,
    t: PoiTitleTranslate,
): CoinPoiPayload | null {
    if (!cfg) return null;
    const metadata = (cfg.metadata && typeof cfg.metadata === 'object')
        ? (cfg.metadata as Record<string, unknown>)
        : {};
    const poiType = String(cfg.poiType || '');
    const displayName = resolvePoiLocalizedTitle(poiType, metadata, t) || undefined;
    return {
        poiType,
        xformId: String(cfg.xformId || ''),
        coinType: String(cfg.coinType || ''),
        primPath: cfg.primPath ? String(cfg.primPath) : undefined,
        displayName,
        labelIcon: cfg.labelIcon ? String(cfg.labelIcon) : undefined,
        metadata,
    };
}

export function openCoinPoiFromIconConfig(
    ctrl: CoinPoiOpenSetters,
    cfg: Record<string, any> | null | undefined,
    t: PoiTitleTranslate,
): boolean {
    const payload = coinPoiPayloadFromIconConfig(cfg, t);
    if (!payload) return false;
    ctrl.setCoinPoiPayload(payload);
    ctrl.setCoinPoiOpen(true);
    return true;
}
