import React, { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { sendMessage } from '../../streaming/messaging';
import { useVideoBookSettings } from '../../streaming/contexts';
import { PLAYBACK_SPEED_STEPS } from './videoBookSettings';
import type { VideoBookEntry } from './VideoBookOverlay';
import PanelCloseButton from '../../cu/controls/PanelCloseButton';
/* The CC icon is loaded via CSS `mask-image` (see `.vbp-cc-icon` in `VideoBookPlayer.css`)
 * so we can drive its colour with `background-color: currentColor` — the Figma design
 * needs the chip to switch from white (inactive, on transparent button) to Dark Purple
 * (active, on white button) without changing the asset file or relying on brittle
 * brightness-invert filters. */
import '../CUControls.css';
import './VideoBookPlayer.css';

const nucleusVideoModules: Record<string, string> = {};
const rawNucleusVideos = import.meta.glob(
    '../../../../../kit-app-template-main/source/data/nucleus/videos/*.{mp4,webm,ogg}',
    { eager: true, import: 'default' },
);
for (const [path, url] of Object.entries(rawNucleusVideos)) {
    const filename = path.split('/').pop();
    if (filename) nucleusVideoModules[filename] = url as string;
}

const kitVideoModules: Record<string, string> = {};
const rawKitVideos = import.meta.glob(
    '../../../../../kit-app-template-main/source/data/Assets/Videos/*.{mp4,webm,ogg}',
    { eager: true, import: 'default' },
);
for (const [path, url] of Object.entries(rawKitVideos)) {
    const filename = path.split('/').pop();
    if (filename) kitVideoModules[filename] = url as string;
}

function resolveVideoSource(source: string): string {
    if (source.startsWith('http://') || source.startsWith('https://')) return source;
    return nucleusVideoModules[source] || kitVideoModules[source] || source;
}

/**
 * Sidecar WebVTT captions live next to the videos under
 * `nucleus/videos/captions/<lang>/<videoBasename>.vtt`. The expander on the Kit side does
 * not need to know about them — the convention is purely a frontend lookup so localised
 * captions can be shipped without touching `interactions.json`. An explicit `captionsUrl`
 * on the entry still wins (back-compat with spatialSound / video360 plumbing).
 */
const captionVttModules: Record<string, Record<string, string>> = {};
{
    const rawCaptionVtts = import.meta.glob(
        '../../../../../kit-app-template-main/source/data/nucleus/videos/captions/*/*.vtt',
        { eager: true, import: 'default' },
    );
    for (const [path, url] of Object.entries(rawCaptionVtts)) {
        const parts = path.split('/');
        const filename = parts[parts.length - 1];
        const lang = parts[parts.length - 2];
        if (!filename || !lang) continue;
        const base = filename.replace(/\.vtt$/i, '');
        if (!captionVttModules[lang]) captionVttModules[lang] = {};
        captionVttModules[lang][base] = url as string;
    }
}

/**
 * Resolve the captions URL for a given video filename + active locale.
 * Falls back from regional locale ("en-GB") → base ("en"). Returns undefined when no
 * sidecar VTT exists for that combination (the CC button stays disabled in that case).
 */
function resolveCaptionSource(videoSource: string, lang: string): string | undefined {
    const filename = (videoSource.split('/').pop() || videoSource).replace(/\.[^.]+$/, '');
    if (!filename) return undefined;
    const base = String(lang || 'en').split('-')[0].toLowerCase();
    return captionVttModules[base]?.[filename];
}

/** From menu chapter button: play [startSeconds, endExclusiveSeconds) — same as dot at start to dot at next chapter. */
export interface PickedChapterSegment {
    startSeconds: number;
    /** Next chapter’s start time; `null` = play to end of file (last chapter). */
    endExclusiveSeconds: number | null;
}

interface VideoBookPlayerProps {
    entry: VideoBookEntry;
    startAtSeconds: number;
    /** When true: initial state is continuous playback (no chapter stops). When false: start in segment mode until the user turns autoplay on in the player. */
    fullVideoAutoplay?: boolean;
    /** When false, in-player autoplay is disabled and full mode is forced off. Default true — can be toggled anytime during playback (including after opening from a chapter). */
    allowFullVideoModeToggle?: boolean;
    /** Set when opening from a chapter row: exact stop at the next dot (next chapter start). */
    pickedChapterSegment?: PickedChapterSegment | null;
    onBack: () => void;
    onClose: () => void;
    /**
     * Open the Video Book settings panel (captions size, autoplay, playback speed). Hoisted
     * to `VideoBookOverlay` so the same panel can render above the chapter menu too.
     */
    onOpenSettings?: () => void;
    /**
     * When true, the top-right button stack (close / settings / chapters) is hidden so it
     * doesn't peek out from behind a foreground panel (e.g. the settings modal). Bottom
     * controls remain visible — they're far from the panel and useful for context.
     */
    topBarHidden?: boolean;
    /**
     * Captions font-size step (0 = small / 1 = default / 2 = large). Surfaced as a
     * `data-caption-size` attribute on the cue overlay so `VideoBookPlayer.css` can
     * scale the cue text via attribute selectors without re-renders or inline styles.
     */
    captionSizeIndex?: number;
}

/** Same glyph as CUControls People / Groups (`cu-icon-btn`) */
function VbpPeopleGroupsIcon() {
    return (
        <svg xmlns="http://www.w3.org/2000/svg" width="23" height="23" viewBox="0 0 23 23" fill="none" className="cu-icon-btn-svg" aria-hidden>
            <path
                d="M2.875 7.18769C2.875 6.99706 2.95073 6.81424 3.08552 6.67944C3.22032 6.54465 3.40314 6.46892 3.59377 6.46892H6.93334C7.08826 5.94995 7.40654 5.49483 7.84085 5.17124C8.27515 4.84764 8.8023 4.67285 9.3439 4.67285C9.8855 4.67285 10.4126 4.84764 10.847 5.17124C11.2813 5.49483 11.5995 5.94995 11.7545 6.46892H19.4066C19.5973 6.46892 19.7801 6.54465 19.9149 6.67944C20.0497 6.81424 20.1254 6.99706 20.1254 7.18769C20.1254 7.37832 20.0497 7.56114 19.9149 7.69593C19.7801 7.83073 19.5973 7.90645 19.4066 7.90645H11.7545C11.5995 8.42543 11.2813 8.88054 10.847 9.20414C10.4126 9.52773 9.8855 9.70252 9.3439 9.70252C8.8023 9.70252 8.27515 9.52773 7.84085 9.20414C7.40654 8.88054 7.08826 8.42543 6.93334 7.90645H3.59377C3.40314 7.90645 3.22032 7.83073 3.08552 7.69593C2.95073 7.56114 2.875 7.37832 2.875 7.18769ZM19.4066 15.0941H17.5046C17.3497 14.5751 17.0314 14.12 16.5971 13.7964C16.1628 13.4728 15.6356 13.2981 15.094 13.2981C14.5524 13.2981 14.0253 13.4728 13.591 13.7964C13.1567 14.12 12.8384 14.5751 12.6835 15.0941H3.59377C3.40314 15.0941 3.22032 15.1698 3.08552 15.3046C2.95073 15.4394 2.875 15.6223 2.875 15.8129C2.875 16.0035 2.95073 16.1863 3.08552 16.3211C3.22032 16.4559 3.40314 16.5317 3.59377 16.5317H12.6835C12.8384 17.0506 13.1567 17.5057 13.591 17.8293C14.0253 18.1529 14.5524 18.3277 15.094 18.3277C15.6356 18.3277 16.1628 18.1529 16.5971 17.8293C17.0314 17.5057 17.3497 17.0506 17.5046 16.5317H19.4066C19.5973 16.5317 19.7801 16.4559 19.9149 16.3211C20.0497 16.1863 20.1254 16.0035 20.1254 15.8129C20.1254 15.6223 20.0497 15.4394 19.9149 15.3046C19.7801 15.1698 19.5973 15.0941 19.4066 15.0941Z"
                fill="currentColor"
            />
        </svg>
    );
}

/** Videobook / chapters — 32×32 asset (scaled glyph, single fill). */
function VbpChaptersVideobookIcon() {
    return (
        <svg
            className="vbp-chapters-btn__icon"
            xmlns="http://www.w3.org/2000/svg"
            width="32"
            height="32"
            viewBox="0 0 32 32"
            fill="none"
            aria-hidden
        >
            <path
                fillRule="evenodd"
                clipRule="evenodd"
                d="M26.333 2.66699C26.5982 2.66699 26.8525 2.77242 27.04 2.95996C27.2276 3.1475 27.333 3.40178 27.333 3.66699V23.667C27.3329 23.9321 27.2275 24.1866 27.04 24.374C26.8525 24.5614 26.5981 24.667 26.333 24.667H9.33301C8.80269 24.6671 8.29394 24.8779 7.91895 25.2529C7.54408 25.628 7.33301 26.1367 7.33301 26.667H24.333C24.5982 26.667 24.8525 26.7724 25.04 26.96C25.2276 27.1475 25.333 27.4018 25.333 27.667C25.3329 27.9321 25.2275 28.1866 25.04 28.374C24.8525 28.5614 24.5981 28.667 24.333 28.667H6.33301C6.06791 28.6669 5.81344 28.5615 5.62598 28.374C5.43852 28.1866 5.33309 27.9321 5.33301 27.667V6.66699C5.33301 5.60613 5.75474 4.58804 6.50488 3.83789C7.25494 3.08792 8.27234 2.66708 9.33301 2.66699H26.333ZM14.1953 8C14.0444 7.99736 13.8952 8.03391 13.7637 8.10547C13.6334 8.17596 13.5248 8.27886 13.4492 8.40332C13.3737 8.52771 13.3333 8.66923 13.333 8.81348V17.8525C13.3332 17.997 13.3736 18.1391 13.4492 18.2637C13.5249 18.3881 13.6334 18.4911 13.7637 18.5615C13.8952 18.6331 14.0444 18.6687 14.1953 18.666C14.3463 18.6633 14.4942 18.6222 14.623 18.5459L22.2637 14.0264C22.387 13.9543 22.4889 13.8519 22.5596 13.7305C22.6301 13.6092 22.6673 13.4722 22.667 13.333C22.6673 13.1938 22.6301 13.0569 22.5596 12.9355C22.489 12.8142 22.3869 12.7127 22.2637 12.6406L14.623 8.12109C14.4942 8.04482 14.3463 8.0027 14.1953 8Z"
                fill="#351A84"
            />
        </svg>
    );
}

/** Volume on (SpeakerSimpleHigh) — Figma `sound-mute-player` State=Volume on. Uses currentColor. */
function VbpVolumeOnIcon() {
    return (
        <svg className="vbp-mute-icon" width="20" height="20" viewBox="0 0 19 17" fill="none" xmlns="http://www.w3.org/2000/svg" aria-hidden>
            <path
                d="M11.25 0.643462V15.5997C11.2519 15.7116 11.2248 15.8221 11.1712 15.9205C11.1177 16.0188 11.0396 16.1015 10.9445 16.1607C10.8365 16.2249 10.7116 16.2551 10.5862 16.2473C10.4608 16.2395 10.3406 16.194 10.2414 16.1169L5.11875 12.1325C5.08161 12.1032 5.05162 12.0658 5.03105 12.0231C5.01048 11.9805 4.99986 11.9338 5 11.8864V4.36143C5.00014 4.3139 5.01112 4.26703 5.0321 4.22439C5.05309 4.18175 5.08352 4.14445 5.12109 4.11534L10.2437 0.130962C10.356 0.0439698 10.4946 -0.00219208 10.6366 8.00398e-05C10.7786 0.00235216 10.9156 0.0529228 11.025 0.143462C11.0969 0.205207 11.1543 0.282004 11.1932 0.368411C11.2321 0.454818 11.2515 0.54872 11.25 0.643462ZM3.4375 4.37393H1.25C0.918479 4.37393 0.600537 4.50563 0.366116 4.74005C0.131696 4.97447 0 5.29241 0 5.62393V10.6239C0 10.9555 0.131696 11.2734 0.366116 11.5078C0.600537 11.7422 0.918479 11.8739 1.25 11.8739H3.4375C3.52038 11.8739 3.59987 11.841 3.65847 11.7824C3.71708 11.7238 3.75 11.6443 3.75 11.5614V4.68643C3.75 4.60355 3.71708 4.52407 3.65847 4.46546C3.59987 4.40686 3.52038 4.37393 3.4375 4.37393ZM13.3414 6.00206C13.2797 6.05629 13.2293 6.12216 13.193 6.1959C13.1568 6.26964 13.1355 6.3498 13.1302 6.4318C13.125 6.51379 13.136 6.59602 13.1626 6.67376C13.1892 6.7515 13.2308 6.82324 13.2852 6.88487C13.5866 7.22724 13.7529 7.66776 13.7529 8.12393C13.7529 8.5801 13.5866 9.02062 13.2852 9.36299C13.2294 9.42431 13.1863 9.49611 13.1585 9.57422C13.1307 9.65234 13.1188 9.73519 13.1233 9.81797C13.1279 9.90075 13.1489 9.9818 13.185 10.0564C13.2212 10.131 13.2719 10.1976 13.3341 10.2525C13.3962 10.3073 13.4687 10.3492 13.5473 10.3758C13.6258 10.4023 13.7088 10.413 13.7915 10.4071C13.8742 10.4012 13.9549 10.379 14.029 10.3417C14.103 10.3043 14.1688 10.2526 14.2227 10.1896C14.7254 9.61887 15.0027 8.88445 15.0027 8.12393C15.0027 7.36341 14.7254 6.62899 14.2227 6.05831C14.1684 5.99647 14.1025 5.94596 14.0287 5.90965C13.9549 5.87335 13.8746 5.85197 13.7925 5.84674C13.7104 5.84152 13.6281 5.85255 13.5503 5.8792C13.4725 5.90585 13.4007 5.9476 13.3391 6.00206H13.3414ZM16.5359 3.95753C16.4822 3.89325 16.416 3.84044 16.3414 3.80225C16.2668 3.76405 16.1853 3.74126 16.1017 3.73521C16.0181 3.72916 15.9341 3.73999 15.8548 3.76704C15.7755 3.7941 15.7024 3.83683 15.6399 3.8927C15.5775 3.94857 15.5269 4.01643 15.4912 4.09225C15.4555 4.16807 15.4354 4.2503 15.4321 4.33404C15.4288 4.41779 15.4424 4.50134 15.472 4.57973C15.5017 4.65812 15.5468 4.72974 15.6047 4.79034C16.4248 5.70707 16.8781 6.89392 16.8781 8.12393C16.8781 9.35394 16.4248 10.5408 15.6047 11.4575C15.5468 11.5181 15.5017 11.5897 15.472 11.6681C15.4424 11.7465 15.4288 11.8301 15.4321 11.9138C15.4354 11.9976 15.4555 12.0798 15.4912 12.1556C15.5269 12.2314 15.5775 12.2993 15.6399 12.3552C15.7024 12.411 15.7755 12.4538 15.8548 12.4808C15.9341 12.5079 16.0181 12.5187 16.1017 12.5127C16.1853 12.5066 16.2668 12.4838 16.3414 12.4456C16.416 12.4074 16.4822 12.3546 16.5359 12.2903C17.5607 11.1445 18.1272 9.66117 18.1272 8.12393C18.1272 6.58669 17.5607 5.10337 16.5359 3.95753Z"
                fill="currentColor"
            />
        </svg>
    );
}

/** Mute (slashed speaker) — Figma `sound-mute-player` State=Mute. Uses currentColor. */
function VbpMuteIcon() {
    return (
        <svg className="vbp-mute-icon" width="20" height="20" viewBox="0 0 19 17" fill="none" xmlns="http://www.w3.org/2000/svg" aria-hidden>
            <path
                d="M15.4625 14.5786C15.5189 14.6392 15.5626 14.7103 15.5913 14.7879C15.62 14.8654 15.6329 14.9479 15.6295 15.0306C15.626 15.1132 15.6062 15.1943 15.5712 15.2692C15.5361 15.3442 15.4866 15.4114 15.4254 15.467C15.3642 15.5226 15.2925 15.5656 15.2146 15.5933C15.1367 15.621 15.0541 15.633 14.9715 15.6286C14.8889 15.6241 14.808 15.6033 14.7335 15.5674C14.659 15.5315 14.5924 15.4811 14.5375 15.4192L11.25 11.8028V15.5997C11.2519 15.7116 11.2248 15.8221 11.1712 15.9205C11.1177 16.0188 11.0396 16.1015 10.9445 16.1607C10.8365 16.2249 10.7116 16.2551 10.5862 16.2473C10.4608 16.2395 10.3406 16.194 10.2414 16.1169L5.12031 12.1325C5.08309 12.1035 5.05293 12.0664 5.0321 12.0241C5.01126 11.9817 5.00029 11.9352 5 11.888V4.92784L2.0375 1.66924C1.98115 1.60871 1.93737 1.53759 1.9087 1.46001C1.88004 1.38243 1.86705 1.29993 1.8705 1.2173C1.87396 1.13466 1.89378 1.05353 1.92881 0.978614C1.96385 0.903696 2.01341 0.836476 2.07462 0.780852C2.13582 0.725228 2.20746 0.682305 2.28538 0.654571C2.3633 0.626838 2.44595 0.614845 2.52854 0.619288C2.61112 0.623731 2.69201 0.644521 2.7665 0.680455C2.84099 0.716388 2.90761 0.766748 2.9625 0.828618L15.4625 14.5786ZM13.3367 10.2458C13.4609 10.3555 13.6237 10.4113 13.7891 10.4011C13.9545 10.3908 14.109 10.3153 14.2188 10.1911C14.7215 9.62044 14.9988 8.88601 14.9988 8.12549C14.9988 7.36497 14.7215 6.63055 14.2188 6.05987C14.1655 5.9952 14.0997 5.94192 14.0254 5.90318C13.9511 5.86444 13.8697 5.84104 13.7862 5.83437C13.7027 5.8277 13.6186 5.8379 13.5391 5.86436C13.4596 5.89081 13.3862 5.93299 13.3233 5.98838C13.2605 6.04377 13.2094 6.11124 13.1731 6.18678C13.1368 6.26232 13.1161 6.34439 13.1121 6.4281C13.1082 6.5118 13.1212 6.59545 13.1502 6.67405C13.1793 6.75266 13.2238 6.82462 13.2812 6.88565C13.5827 7.22802 13.749 7.66854 13.749 8.12471C13.749 8.58088 13.5827 9.02141 13.2812 9.36378C13.1717 9.4881 13.1159 9.65087 13.1263 9.81628C13.1367 9.98168 13.2124 10.1362 13.3367 10.2458ZM16.5336 3.95753C16.4798 3.89325 16.4137 3.84044 16.3391 3.80225C16.2645 3.76405 16.1829 3.74126 16.0993 3.73521C16.0157 3.72916 15.9318 3.73999 15.8525 3.76704C15.7731 3.7941 15.7001 3.83683 15.6376 3.8927C15.5751 3.94857 15.5245 4.01643 15.4888 4.09225C15.4531 4.16807 15.433 4.2503 15.4297 4.33404C15.4264 4.41779 15.44 4.50134 15.4697 4.57973C15.4993 4.65812 15.5444 4.72974 15.6023 4.79034C16.4224 5.70707 16.8758 6.89392 16.8758 8.12393C16.8758 9.35394 16.4224 10.5408 15.6023 11.4575C15.5444 11.5181 15.4993 11.5897 15.4697 11.6681C15.44 11.7465 15.4264 11.8301 15.4297 11.9138C15.433 11.9976 15.4531 12.0798 15.4888 12.1556C15.5245 12.2314 15.5751 12.2993 15.6376 12.3552C15.7001 12.411 15.7731 12.4538 15.8525 12.4808C15.9318 12.5079 16.0157 12.5187 16.0993 12.5127C16.1829 12.5066 16.2645 12.4838 16.3391 12.4456C16.4137 12.4074 16.4798 12.3546 16.5336 12.2903C17.5584 11.1445 18.1249 9.66117 18.1249 8.12393C18.1249 6.58669 17.5584 5.10337 16.5336 3.95753ZM10.7031 7.48878C10.7453 7.53666 10.8012 7.57047 10.8632 7.58565C10.9252 7.60083 10.9904 7.59665 11.05 7.57367C11.1096 7.5507 11.1607 7.51003 11.1964 7.45714C11.2322 7.40425 11.2509 7.34167 11.25 7.27784V0.643462C11.2515 0.54872 11.2321 0.454818 11.1932 0.368411C11.1543 0.282004 11.0969 0.205207 11.025 0.143462C10.9156 0.0529228 10.7786 0.00235216 10.6366 8.00398e-05C10.4946 -0.00219208 10.356 0.0439698 10.2437 0.130962L6.86172 2.75909C6.82773 2.78555 6.79958 2.81874 6.77903 2.8566C6.75848 2.89446 6.74598 2.93615 6.74231 2.97907C6.73865 3.02198 6.74389 3.06519 6.75772 3.10599C6.77154 3.14678 6.79365 3.18428 6.82266 3.21612L10.7031 7.48878ZM3.4375 4.37393H1.25C0.918479 4.37393 0.600537 4.50563 0.366116 4.74005C0.131696 4.97447 0 5.29241 0 5.62393V10.6239C0 10.9555 0.131696 11.2734 0.366116 11.5078C0.600537 11.7422 0.918479 11.8739 1.25 11.8739H3.4375C3.52038 11.8739 3.59987 11.841 3.65847 11.7824C3.71708 11.7238 3.75 11.6443 3.75 11.5614V4.68643C3.75 4.60355 3.71708 4.52407 3.65847 4.46546C3.59987 4.40686 3.52038 4.37393 3.4375 4.37393Z"
                fill="currentColor"
            />
        </svg>
    );
}

function formatTime(seconds: number): string {
    const m = Math.floor(seconds / 60);
    const s = Math.floor(seconds % 60);
    const f = Math.floor((seconds % 1) * 100);
    return `${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}:${String(f).padStart(2, '0')}`;
}

/** Unique sorted chapter start times (clamped to duration). Segments: [0, b0), [b0, b1), … [bn-1, duration]. */
function buildChapterBoundaries(
    chapters: Array<{ timestampSeconds: number }>,
    duration: number,
): number[] {
    const raw = chapters.map((c) => c.timestampSeconds).filter((x): x is number => Number.isFinite(x));
    if (raw.length === 0) return [];
    let sorted = [...new Set(raw)].sort((a, b) => a - b);
    if (duration > 0) {
        sorted = [...new Set(sorted.map((x) => Math.max(0, Math.min(x, duration))))].sort((a, b) => a - b);
    }
    return sorted;
}

/** End of the segment that contains `t` (playback pauses just before crossing this time when segment mode is on). */
function getSegmentEndForTime(t: number, boundaries: number[], duration: number): number {
    if (boundaries.length === 0) return duration;
    if (t < boundaries[0]) return boundaries[0];
    let idx = -1;
    for (let i = 0; i < boundaries.length; i++) {
        if (t >= boundaries[i]) idx = i;
    }
    if (idx < 0) return boundaries[0];
    const next = boundaries[idx + 1];
    return next != null ? next : duration;
}

/** Slack so we don’t miss a boundary between timeupdate ticks (often ~4Hz). */
const SEGMENT_END_EPS = 0.12;

/**
 * Segment boundary for current time `t` (same rules as enforce). Returns null when there are no chapter segments.
 * `t` may be snapped down to a menu-picked endExclusive when slightly past it.
 */
function resolveSegmentPauseState(
    tIn: number,
    duration: number,
    chapterBoundaries: number[],
    pickedChapterSegment: PickedChapterSegment | null,
    pickedSecondDotPaused: boolean,
): { t: number; segmentEnd: number } | null {
    if (!Number.isFinite(duration) || duration <= 0) return null;
    if (chapterBoundaries.length === 0 && !pickedChapterSegment) return null;

    let t = tIn;
    let segmentEnd: number;

    if (
        pickedChapterSegment?.endExclusiveSeconds != null
        && !pickedSecondDotPaused
    ) {
        const endExclusive = Math.min(pickedChapterSegment.endExclusiveSeconds, duration);
        if (t <= endExclusive + SEGMENT_END_EPS) {
            if (t > endExclusive) {
                t = endExclusive;
            }
            segmentEnd = endExclusive;
        } else {
            segmentEnd = chapterBoundaries.length > 0
                ? getSegmentEndForTime(t, chapterBoundaries, duration)
                : duration;
        }
    } else if (pickedChapterSegment && pickedChapterSegment.endExclusiveSeconds == null) {
        segmentEnd = chapterBoundaries.length > 0
            ? getSegmentEndForTime(t, chapterBoundaries, duration)
            : duration;
    } else if (chapterBoundaries.length > 0) {
        segmentEnd = getSegmentEndForTime(t, chapterBoundaries, duration);
    } else {
        segmentEnd = duration;
    }

    return { t, segmentEnd };
}

const VideoBookPlayer: React.FC<VideoBookPlayerProps> = ({
    entry,
    startAtSeconds,
    fullVideoAutoplay: initialFullVideoAutoplay = false,
    allowFullVideoModeToggle = true,
    pickedChapterSegment = null,
    onBack,
    onClose,
    onOpenSettings,
    topBarHidden = false,
    captionSizeIndex = 1,
}) => {
    const { t, i18n } = useTranslation();
    const videoRef = useRef<HTMLVideoElement>(null);
    /** After we pause at the menu-picked “second dot”, use normal segment rules so Play can continue. */
    const pickedSecondDotPausedRef = useRef(false);
    /** Autoplay just turned off while playing: keep playing until this segment’s end (next dot), then pause. */
    const playToSegmentEndAfterAutoplayOffRef = useRef(false);
    const controlsTimerRef = useRef<number | null>(null);
    const seekBarRef = useRef<HTMLDivElement>(null);

    const resolvedSource = useMemo(() => resolveVideoSource(entry.videoUrl), [entry.videoUrl]);

    const sortedChapters = useMemo(
        () => [...entry.chapters].sort((a, b) => a.timestampSeconds - b.timestampSeconds),
        [entry.chapters],
    );

    const [isPlaying, setIsPlaying] = useState(false);
    const [currentTime, setCurrentTime] = useState(0);
    const [duration, setDuration] = useState(0);
    const [showControls, setShowControls] = useState(true);
    /** true = continuous playback; false = pause at each chapter segment boundary. */
    const [fullVideoMode, setFullVideoMode] = useState(initialFullVideoAutoplay);
    /**
     * Mirrors `fullVideoMode` but is updated synchronously inside the toggle updater so `timeupdate` /
     * `playing` handlers don’t run segment enforcement with stale state for a frame after turning autoplay on.
     */
    const fullVideoModeRef = useRef(initialFullVideoAutoplay);
    /**
     * Active cue text mirrored out of the (hidden) `TextTrack`. We render captions ourselves so we
     * can use the brand Lexend font, the dark "chip" treatment from Figma, and lift the strip above
     * the bottom controls when they are visible — none of which native `::cue` rendering allows.
     */
    const [activeCueText, setActiveCueText] = useState<string>('');
    const [isSeeking, setIsSeeking] = useState(false);
    /**
     * Mute, captions on/off, and playback speed live in `VideoBookSettingsContext` so the
     * choices survive view transitions and videobook close/reopen within the same session
     * (the panel exposes speed; the in-player buttons toggle mute and CC). Caption-strip
     * font size is also read here for the `data-caption-size` attribute below.
     */
    const {
        muted,
        setMuted,
        captionsOn,
        setCaptionsOn,
        playbackSpeedIndex,
    } = useVideoBookSettings();

    const chapterBoundaries = useMemo(
        () => buildChapterBoundaries(entry.chapters, duration),
        [entry.chapters, duration],
    );

    const captionLang = useMemo(
        () => String(i18n.language || 'en').split('-')[0].toLowerCase(),
        [i18n.language],
    );
    /**
     * Explicit `entry.captionsUrl` (passed from the Kit-side payload) wins; otherwise we
     * auto-discover a sidecar VTT keyed by the active locale + video basename.
     */
    const resolvedCaptionsUrl = useMemo(
        () => entry.captionsUrl || resolveCaptionSource(entry.videoUrl, captionLang),
        [entry.captionsUrl, entry.videoUrl, captionLang],
    );
    const hasCaptions = !!resolvedCaptionsUrl;

    useEffect(() => {
        if (!allowFullVideoModeToggle) {
            fullVideoModeRef.current = false;
            setFullVideoMode(false);
        }
    }, [allowFullVideoModeToggle]);

    useEffect(() => {
        sendMessage('movementInputControl', { enabled: false });
        return () => { sendMessage('movementInputControl', { enabled: true }); };
    }, []);

    /* useLayoutEffect + autoPlay: start playback before paint so user-activation from the menu click still applies (useEffect runs too late and play() is often blocked). */
    useLayoutEffect(() => {
        pickedSecondDotPausedRef.current = false;
        playToSegmentEndAfterAutoplayOffRef.current = false;
        const video = videoRef.current;
        if (!video) return;
        const startPlayback = () => {
            if (startAtSeconds > 0) video.currentTime = startAtSeconds;
            void video.play().catch(() => {});
        };
        if (video.readyState >= 3) {
            startPlayback();
        } else {
            video.addEventListener('canplay', startPlayback, { once: true });
            return () => video.removeEventListener('canplay', startPlayback);
        }
    }, [startAtSeconds, resolvedSource, pickedChapterSegment]);

    useEffect(() => {
        const handleKeyDown = (e: KeyboardEvent) => {
            if (e.key === 'Escape') { onClose(); }
            else if (e.key === ' ' || e.key === 'k') { e.preventDefault(); togglePlayPause(); }
            else if (e.key === 'ArrowLeft') { e.preventDefault(); skipPrev(); }
            else if (e.key === 'ArrowRight') { e.preventDefault(); skipNext(); }
        };
        window.addEventListener('keydown', handleKeyDown);
        return () => window.removeEventListener('keydown', handleKeyDown);
    });

    const activeChapterIndex = useMemo(() => {
        const chapters = sortedChapters;
        for (let i = chapters.length - 1; i >= 0; i--) {
            if (currentTime >= chapters[i].timestampSeconds) return i;
        }
        return -1;
    }, [currentTime, sortedChapters]);

    /** Show controls and (re)arm the auto-hide. Hides after the timeout in both play and pause states. */
    const resetControlsTimer = useCallback(() => {
        setShowControls(true);
        if (controlsTimerRef.current) window.clearTimeout(controlsTimerRef.current);
        controlsTimerRef.current = window.setTimeout(() => {
            setShowControls(false);
        }, 3000);
    }, []);

    /** Tap on the video area: bring controls back and re-arm the auto-hide. Never affects play/pause — that's the play button's job only. */
    const handleVideoAreaTap = useCallback(() => {
        resetControlsTimer();
    }, [resetControlsTimer]);

    const togglePlayPause = useCallback(() => {
        const video = videoRef.current;
        if (!video) return;
        if (video.paused) video.play().catch(() => {});
        else video.pause();
    }, []);

    const seekTo = useCallback((seconds: number) => {
        const video = videoRef.current;
        if (video) {
            playToSegmentEndAfterAutoplayOffRef.current = false;
            video.currentTime = seconds;
            resetControlsTimer();
        }
    }, [resetControlsTimer]);

    const skipPrev = useCallback(() => {
        const chapters = sortedChapters;
        if (chapters.length === 0) return;
        if (activeChapterIndex <= 0) {
            seekTo(0);
            return;
        }
        seekTo(chapters[activeChapterIndex - 1].timestampSeconds);
    }, [sortedChapters, activeChapterIndex, seekTo]);

    const skipNext = useCallback(() => {
        const chapters = sortedChapters;
        if (chapters.length === 0) return;
        if (activeChapterIndex < 0) {
            seekTo(chapters[0].timestampSeconds);
            return;
        }
        const target = activeChapterIndex < chapters.length - 1 ? activeChapterIndex + 1 : activeChapterIndex;
        seekTo(chapters[target].timestampSeconds);
    }, [sortedChapters, activeChapterIndex, seekTo]);

    /**
     * Apply a target value for `fullVideoMode` and run the same side-effects the in-player
     * Autoplay button used to perform before it was replaced by the mute button:
     *   - turning ON: drop any deferred-pause flag and mark "we already passed our second
     *     chapter dot" so segment enforcement doesn't snap back to the previous boundary;
     *   - turning OFF mid-playback: keep playing to the next dot (`playToSegmentEndAfter…`)
     *     so the transition feels smooth instead of pausing instantly mid-sentence.
     * Ignored when the parent has disabled the toggle entirely (`allowFullVideoModeToggle`
     * = false), which currently never happens but is preserved for future flows.
     */
    const applyFullVideoMode = useCallback((next: boolean) => {
        if (!allowFullVideoModeToggle && next) return;
        if (fullVideoModeRef.current === next) return;
        fullVideoModeRef.current = next;
        if (next) {
            pickedSecondDotPausedRef.current = true;
            playToSegmentEndAfterAutoplayOffRef.current = false;
        } else {
            const video = videoRef.current;
            const canDeferToSegmentEnd =
                video
                && !video.paused
                && Number.isFinite(duration)
                && duration > 0
                && (chapterBoundaries.length > 0 || pickedChapterSegment != null);
            if (canDeferToSegmentEnd) {
                const resolved = resolveSegmentPauseState(
                    video.currentTime,
                    duration,
                    chapterBoundaries,
                    pickedChapterSegment,
                    pickedSecondDotPausedRef.current,
                );
                if (resolved != null) {
                    playToSegmentEndAfterAutoplayOffRef.current = true;
                }
            }
        }
        setFullVideoMode(next);
    }, [allowFullVideoModeToggle, chapterBoundaries, duration, pickedChapterSegment]);

    /**
     * Re-sync `fullVideoMode` whenever `initialFullVideoAutoplay` changes after mount —
     * this is how the settings-panel toggle reaches us: panel writes the context value,
     * the overlay re-passes it as the prop, and we apply it here. The first render is a
     * no-op because `fullVideoMode` was initialised from the same prop above; subsequent
     * changes flip the live mode with the deferred-pause logic above.
     */
    useEffect(() => {
        applyFullVideoMode(initialFullVideoAutoplay);
    }, [initialFullVideoAutoplay, applyFullVideoMode]);

    const toggleMuted = useCallback(() => {
        const video = videoRef.current;
        if (!video) return;
        const next = !video.muted;
        video.muted = next;
        setMuted(next);
    }, [setMuted]);

    const toggleCaptions = useCallback(() => {
        setCaptionsOn(!captionsOn);
    }, [captionsOn, setCaptionsOn]);

    /**
     * Keep `HTMLVideoElement.playbackRate` in sync with the user's chosen speed step. We
     * also write `defaultPlaybackRate` so that any place that resets playback (e.g. some
     * browsers after a media session interruption) restarts at the user's preferred rate
     * instead of snapping back to 1.0×.
     */
    useEffect(() => {
        const video = videoRef.current;
        if (!video) return;
        const step = PLAYBACK_SPEED_STEPS[playbackSpeedIndex] ?? PLAYBACK_SPEED_STEPS[1];
        video.playbackRate = step.rate;
        video.defaultPlaybackRate = step.rate;
    }, [playbackSpeedIndex, resolvedSource]);

    /**
     * Drive cue scheduling via the browser's native `<track>` machinery (which parses VTT for
     * us), but suppress the native cue rendering and mirror the active cue text into our own
     * `activeCueText` state so we can style + position the caption strip ourselves.
     *
     * `mode = 'hidden'` keeps the parser running and `cuechange` firing without showing the
     * default white-on-translucent-black box at the bottom of the video. `mode = 'disabled'`
     * stops parsing entirely (cheap when captions are off).
     *
     * The `<track>` element is re-keyed on locale change so the browser refetches the new VTT;
     * the dependency on `captionLang` / `resolvedCaptionsUrl` re-runs this effect against the
     * fresh `TextTrack` instance after that remount.
     */
    useEffect(() => {
        const video = videoRef.current;
        if (!video || !video.textTracks.length) {
            setActiveCueText('');
            return;
        }
        const track = video.textTracks[0];
        if (!captionsOn) {
            track.mode = 'disabled';
            setActiveCueText('');
            return;
        }
        track.mode = 'hidden';
        const updateCue = () => {
            const cues = track.activeCues;
            if (!cues || cues.length === 0) {
                setActiveCueText('');
                return;
            }
            const text = Array.from(cues)
                .map((c) => (c as VTTCue).text || '')
                .join('\n')
                .replace(/<[^>]+>/g, '')
                .trim();
            setActiveCueText(text);
        };
        updateCue();
        track.addEventListener('cuechange', updateCue);
        return () => {
            track.removeEventListener('cuechange', updateCue);
        };
    }, [captionsOn, captionLang, resolvedCaptionsUrl]);

    /**
     * Open the Video Book settings panel via the parent overlay (so the panel can also be
     * opened from the chapter menu). Falls back to a no-op if the parent didn't pass a handler,
     * which keeps the button defensive against props omissions.
     */
    const handleOpenSettings = useCallback((e: React.MouseEvent<HTMLButtonElement>) => {
        e.stopPropagation();
        onOpenSettings?.();
    }, [onOpenSettings]);

    /** Segment mode: pause at every boundary. Menu chapter pick: hard stop on the next dot (second marker). */
    const enforceSegmentPause = useCallback(
        (video: HTMLVideoElement) => {
            if (fullVideoModeRef.current || !Number.isFinite(duration) || duration <= 0) return;
            const t0 = video.currentTime;
            const resolved = resolveSegmentPauseState(
                t0,
                duration,
                chapterBoundaries,
                pickedChapterSegment,
                pickedSecondDotPausedRef.current,
            );
            if (resolved == null) return;

            const { t, segmentEnd } = resolved;
            if (t !== t0) {
                video.currentTime = t;
            }

            const effectiveT = t;

            if (
                playToSegmentEndAfterAutoplayOffRef.current
                && effectiveT < segmentEnd - SEGMENT_END_EPS
            ) {
                return;
            }
            if (
                playToSegmentEndAfterAutoplayOffRef.current
                && effectiveT >= segmentEnd - SEGMENT_END_EPS
            ) {
                playToSegmentEndAfterAutoplayOffRef.current = false;
            }

            if (effectiveT >= segmentEnd - SEGMENT_END_EPS) {
                const clamped = Math.min(segmentEnd, duration);
                video.currentTime = clamped;
                video.pause();
                if (
                    pickedChapterSegment?.endExclusiveSeconds != null
                    && !pickedSecondDotPausedRef.current
                    && Math.abs(clamped - Math.min(pickedChapterSegment.endExclusiveSeconds, duration)) < 0.05
                ) {
                    pickedSecondDotPausedRef.current = true;
                }
            }
        },
        [duration, chapterBoundaries, pickedChapterSegment],
    );

    const handleTimeUpdate = useCallback(() => {
        if (isSeeking) return;
        const video = videoRef.current;
        if (!video) return;
        enforceSegmentPause(video);
        setCurrentTime(video.currentTime);
    }, [isSeeking, enforceSegmentPause]);

    const handleSeeked = useCallback(() => {
        const video = videoRef.current;
        if (!video) return;
        enforceSegmentPause(video);
        setCurrentTime(video.currentTime);
    }, [enforceSegmentPause]);

    /** Segment mode on: enforce boundaries (deferred until next dot if user just turned autoplay off while playing). */
    useEffect(() => {
        if (fullVideoMode) return;
        const video = videoRef.current;
        if (!video || !Number.isFinite(duration) || duration <= 0) return;
        enforceSegmentPause(video);
        setCurrentTime(video.currentTime);
    }, [fullVideoMode, duration, chapterBoundaries, enforceSegmentPause]);

    const handleLoadedMetadata = useCallback(() => {
        const video = videoRef.current;
        if (video && Number.isFinite(video.duration)) setDuration(video.duration);
    }, []);

    const handlePlaying = useCallback(() => {
        const video = videoRef.current;
        if (!video) return;
        enforceSegmentPause(video);
        setCurrentTime(video.currentTime);
    }, [enforceSegmentPause]);

    const handleVideoEnded = useCallback(() => {
        playToSegmentEndAfterAutoplayOffRef.current = false;
        setIsPlaying(false);
        setShowControls(true);
    }, []);

    const handleSeekBarInteraction = useCallback((clientX: number) => {
        const bar = seekBarRef.current;
        const video = videoRef.current;
        if (!bar || !video || !duration) return;
        const rect = bar.getBoundingClientRect();
        const ratio = Math.max(0, Math.min(1, (clientX - rect.left) / rect.width));
        const time = ratio * duration;
        playToSegmentEndAfterAutoplayOffRef.current = false;
        video.currentTime = time;
        setCurrentTime(time);
    }, [duration]);

    const handleSeekPointerDown = useCallback((e: React.PointerEvent) => {
        setIsSeeking(true);
        handleSeekBarInteraction(e.clientX);
        const onMove = (ev: PointerEvent) => handleSeekBarInteraction(ev.clientX);
        const onUp = () => {
            setIsSeeking(false);
            window.removeEventListener('pointermove', onMove);
            window.removeEventListener('pointerup', onUp);
        };
        window.addEventListener('pointermove', onMove);
        window.addEventListener('pointerup', onUp);
    }, [handleSeekBarInteraction]);

    const progress = duration > 0 ? (currentTime / duration) * 100 : 0;

    return (
        <div className="vbp-overlay" onMouseMove={resetControlsTimer}>
            <div className="vbp-video-area" onClick={handleVideoAreaTap}>
                <video
                    ref={videoRef}
                    src={resolvedSource}
                    autoPlay={initialFullVideoAutoplay}
                    muted={muted}
                    onVolumeChange={(e) => setMuted((e.currentTarget as HTMLVideoElement).muted)}
                    onPlay={() => { setIsPlaying(true); resetControlsTimer(); }}
                    onPlaying={handlePlaying}
                    onPause={() => { setIsPlaying(false); resetControlsTimer(); }}
                    onEnded={handleVideoEnded}
                    onTimeUpdate={handleTimeUpdate}
                    onSeeked={handleSeeked}
                    onLoadedMetadata={handleLoadedMetadata}
                    playsInline
                    crossOrigin="anonymous"
                >
                    {hasCaptions && (
                        <track
                            key={`${captionLang}:${resolvedCaptionsUrl}`}
                            kind="subtitles"
                            src={resolvedCaptionsUrl}
                            srcLang={captionLang}
                            label={captionLang.toUpperCase()}
                        />
                    )}
                </video>

                {captionsOn && activeCueText && (
                    <div
                        className={`vbp-captions${showControls ? ' vbp-captions--with-controls' : ''}`}
                        data-caption-size={captionSizeIndex}
                        aria-live="polite"
                        aria-atomic="true"
                    >
                        <div className="vbp-caption-chip">
                            {activeCueText.split('\n').map((line, i) => (
                                <span key={i} className="vbp-caption-line">{line}</span>
                            ))}
                        </div>
                    </div>
                )}

                {!isPlaying && (
                    <div className="vbp-big-play" aria-hidden>
                        <svg viewBox="0 0 48 48" width="48" height="48" fill="none">
                            <polygon points="16,10 38,24 16,38" fill="white" />
                        </svg>
                    </div>
                )}
            </div>

            {/* Top bar */}
            <div className={`vbp-top-bar ${showControls && !topBarHidden ? 'vbp-visible' : ''}`} aria-hidden={topBarHidden || undefined}>
                <div className="vbp-top-bar-right">
                    <PanelCloseButton
                        className="vbp-close-btn vbp-top-bar-close"
                        onClick={(e) => { e.stopPropagation(); onClose(); }}
                    />
                    <button
                        type="button"
                        className="cu-icon-btn vbp-top-people-btn"
                        onClick={handleOpenSettings}
                        title={t('videobook.openSettings', 'Open Video Book settings')}
                        aria-label={t('videobook.openSettings', 'Open Video Book settings')}
                    >
                        <VbpPeopleGroupsIcon />
                    </button>
                    <button
                        type="button"
                        className="vbp-chapters-btn"
                        onClick={(e) => { e.stopPropagation(); onBack(); }}
                        aria-label={t('videobook.showChapters', 'Show chapters')}
                    >
                        <VbpChaptersVideobookIcon />
                    </button>
                </div>
            </div>

            {/* Bottom controls */}
            <div className={`vbp-controls ${showControls ? 'vbp-visible' : ''}`} onClick={(e) => e.stopPropagation()}>
                {/* Seek bar */}
                <div className="vbp-seek-row">
                    <div className="vbp-seek-dot-left" aria-hidden />
                    <div
                        className="vbp-seek-bar"
                        ref={seekBarRef}
                        onPointerDown={handleSeekPointerDown}
                        role="slider"
                        aria-valuemin={0}
                        aria-valuemax={duration}
                        aria-valuenow={currentTime}
                        aria-label="Seek"
                        tabIndex={0}
                    >
                        <div className="vbp-seek-track" />
                        <div className="vbp-seek-fill" style={{ width: `${progress}%` }} />
                        <div className="vbp-seek-thumb" style={{ left: `${progress}%` }} />
                        {duration > 0 && entry.chapters.map((ch) => {
                            const pos = (ch.timestampSeconds / duration) * 100;
                            return (
                                <div
                                    key={ch.id}
                                    className={`vbp-chapter-dot${sortedChapters[activeChapterIndex]?.id === ch.id ? ' vbp-chapter-dot--active' : ''}`}
                                    style={{ left: `${pos}%` }}
                                    title={ch.label}
                                />
                            );
                        })}
                    </div>
                </div>

                <div className="vbp-time-row">
                    <span className="vbp-time">{formatTime(currentTime)}</span>
                    <span className="vbp-time">{formatTime(duration)}</span>
                </div>

                {/* Transport buttons */}
                <div className="vbp-transport">
                    <button
                        type="button"
                        className={`vbp-ctrl-btn vbp-ctrl-btn--mute${muted ? ' vbp-ctrl-btn--active' : ''}`}
                        onClick={(e) => {
                            e.stopPropagation();
                            toggleMuted();
                        }}
                        aria-label={muted ? t('videobook.unmute') : t('videobook.mute')}
                        title={muted ? t('videobook.unmute') : t('videobook.mute')}
                        aria-pressed={muted}
                    >
                        {muted ? <VbpMuteIcon /> : <VbpVolumeOnIcon />}
                    </button>

                    <button type="button" className="vbp-ctrl-btn vbp-ctrl-btn--md" onClick={skipPrev} aria-label="Previous chapter" title="Previous chapter">
                        <svg viewBox="0 0 24 24" width="26" height="26" fill="none" aria-hidden>
                            <path d="M19 20L9 12l10-8v16z" fill="currentColor" />
                            <rect x="5" y="5" width="2.5" height="14" rx="1" fill="currentColor" />
                        </svg>
                    </button>

                    <button type="button" className="vbp-ctrl-btn vbp-ctrl-btn--lg" onClick={togglePlayPause} aria-label={isPlaying ? 'Pause' : 'Play'}>
                        {isPlaying ? (
                            <svg viewBox="0 0 24 24" width="30" height="30" fill="none" aria-hidden>
                                <rect x="6" y="4" width="4" height="16" rx="1" fill="currentColor" />
                                <rect x="14" y="4" width="4" height="16" rx="1" fill="currentColor" />
                            </svg>
                        ) : (
                            <svg viewBox="0 0 24 24" width="30" height="30" fill="none" aria-hidden>
                                <polygon points="6,3 20,12 6,21" fill="currentColor" />
                            </svg>
                        )}
                    </button>

                    <button type="button" className="vbp-ctrl-btn vbp-ctrl-btn--md" onClick={skipNext} aria-label="Next chapter" title="Next chapter">
                        <svg viewBox="0 0 24 24" width="26" height="26" fill="none" aria-hidden>
                            <path d="M5 4l10 8-10 8V4z" fill="currentColor" />
                            <rect x="16.5" y="5" width="2.5" height="14" rx="1" fill="currentColor" />
                        </svg>
                    </button>

                    <button
                        type="button"
                        className={`vbp-ctrl-btn vbp-ctrl-btn--cc${captionsOn ? ' vbp-ctrl-btn--active' : ''}${!hasCaptions ? ' vbp-ctrl-btn--disabled' : ''}`}
                        onClick={hasCaptions ? toggleCaptions : undefined}
                        aria-label={captionsOn ? t('videobook.captionsHide') : t('videobook.captionsShow')}
                        title={t('videobook.captionsLabel')}
                        aria-pressed={captionsOn}
                        disabled={!hasCaptions}
                    >
                        <span className="vbp-cc-icon" aria-hidden />
                    </button>
                </div>
            </div>
        </div>
    );
};

export default VideoBookPlayer;
