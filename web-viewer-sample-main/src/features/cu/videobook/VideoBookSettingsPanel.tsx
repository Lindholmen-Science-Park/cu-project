import React, { useCallback, useEffect, useRef } from 'react';
import { useTranslation } from 'react-i18next';
import {
    FontSizeBigIcon,
    FontSizeSmallIcon,
    PlaybackSpeedRabbitIcon,
    PlaybackSpeedTurtleIcon,
} from '@icons/FigmaIcons';
import PanelCloseButton from '../controls/PanelCloseButton';
import { useVideoBookSettings } from '../../streaming/contexts';
import { useModalAccessibility } from '../../streaming/hooks/useModalAccessibility';
import {
    CAPTION_SIZE_STEPS,
    PLAYBACK_SPEED_STEPS,
    type CaptionSizeIndex,
    type PlaybackSpeedIndex,
} from './videoBookSettings';
import { stopRangeSliderKeyPropagation } from '../../streaming/utils/immersiveMediaKeyboard';
import './VideoBookSettingsPanel.css';

/**
 * Shared media player settings panel — used by the videobook (`VideoBookOverlay`),
 * the 360° video overlay (`Video360Overlay`), and the spatial sound overlay
 * (`SpatialSoundOverlay`). Every control is bound to `VideoBookSettingsContext` so
 * the choices survive view transitions, panel re-mounts, player close/reopen, and page
 * refresh (`captionSizeIndex`, `playbackSpeedIndex`, `mediaMuted`, `mediaCaptionsOn` in
 * `goteverse.cu.userPrefs.v1`; videobook chapter autoplay is session-only).
 *
 * Cards per Figma:
 *   1. Captions font size — Aa↔Aa range slider, bound to `captionSizeIndex`. Each player
 *      reflects the value via a `data-caption-size` attribute on its caption strip.
 *      **Always rendered** — captions exist on every surface that uses this panel.
     *   2. Playback autoplay  — ON/OFF PillSwitch bound to `autoplayEnabled`; flips the
     *      videobook's "play continuously through every chapter" mode mid-playback.
     *      **Hidden when `showAutoplay={false}`** — 360° video and spatial sound always
     *      start after the intro swipe; that toggle is videobook-only.
 *   3. Playback speed     — slow↔fast range slider bound to `playbackSpeedIndex`; each
 *      player applies it to `HTMLMediaElement.playbackRate`.
 *      **Hidden when `showPlaybackSpeed={false}`** — spatial sound is non-time-scrubbed
 *      audio where rate-changing isn't a designed-for affordance.
 *
 * Renders as a top-aligned modal floating over the host overlay. Backdrop click and
 * Escape key both dismiss.
 */
export interface VideoBookSettingsPanelProps {
    onClose: () => void;
    /**
     * Whether to render the "Playback autoplay" card. Defaults to `true` (videobook
     * usage). Set `false` for 360° video and spatial sound — they always start after
     * the intro swipe and do not use chapter-boundary autoplay.
     */
    showAutoplay?: boolean;
    /**
     * Whether to render the "Playback speed" card. Defaults to `true`. Set `false` for
     * the spatial sound overlay where playback-rate isn't an exposed control.
     */
    showPlaybackSpeed?: boolean;
    /**
     * i18n key for the panel header title. Defaults to the videobook label
     * (`'videobook.videoSettings.title'`); 360° video and spatial sound pass
     * their own keys so the header reads "360° Video settings" /
     * "Spatial sound settings" instead of "Video Book settings".
     */
    titleKey?: string;
}

/**
 * Range slider wrapped with purple dots that mark the discrete stop positions (per Figma).
 * `tickCount` controls how many dots are rendered along the track:
 *   - 2 → dots at the min/max endpoints only ("from / to" feel; used by playback-speed)
 *   - 3 → dots at min, midpoint, and max (used by captions size: small / default / large)
 * Each dot lines up with where the thumb rests at that stop, so the thumb passes over them.
 */
function RangeWithDots(
    props: React.InputHTMLAttributes<HTMLInputElement> & { ariaLabel: string; tickCount?: 2 | 3 },
) {
    const { ariaLabel, className, tickCount = 2, onKeyDown, ...rest } = props;
    return (
        <span className="vbsp-range-wrap">
            <span className="vbsp-range-dot vbsp-range-dot--start" aria-hidden />
            {tickCount === 3 && (
                <span className="vbsp-range-dot vbsp-range-dot--middle" aria-hidden />
            )}
            <input
                {...rest}
                type="range"
                tabIndex={0}
                className={`vbsp-range${className ? ` ${className}` : ''}`}
                aria-label={ariaLabel}
                onKeyDown={(e) => {
                    stopRangeSliderKeyPropagation(e);
                    onKeyDown?.(e);
                }}
            />
            <span className="vbsp-range-dot vbsp-range-dot--end" aria-hidden />
        </span>
    );
}

/**
 * iOS-style ON/OFF switch composed of an external uppercase text label sitting next to a
 * 45×24 pill with a sliding 18×18 knob (per Figma "Toggle container 69×24, gap 4").
 * The text label is decorative — the underlying button carries the accessible state
 * (`role=switch`, `aria-checked`) so screen-reader users get a single semantic control.
 */
function PillSwitch({
    checked,
    onChange,
    label,
}: {
    checked: boolean;
    onChange: (next: boolean) => void;
    label: string;
}) {
    const { t } = useTranslation();
    return (
        <span className="vbsp-toggle">
            <span className="vbsp-toggle__text" aria-hidden>
                {checked ? t('common.on') : t('common.off')}
            </span>
            <button
                type="button"
                role="switch"
                aria-checked={checked}
                aria-label={label}
                className={`vbsp-toggle__pill${checked ? ' vbsp-toggle__pill--on' : ''}`}
                onClick={() => onChange(!checked)}
            >
                <span className="vbsp-toggle__knob" aria-hidden />
            </button>
        </span>
    );
}

const VideoBookSettingsPanel: React.FC<VideoBookSettingsPanelProps> = ({
    onClose,
    showAutoplay = true,
    showPlaybackSpeed = true,
    titleKey = 'videobook.videoSettings.title',
}) => {
    const { t } = useTranslation();
    const {
        captionSizeIndex,
        setCaptionSizeIndex,
        autoplayEnabled,
        setAutoplayEnabled,
        playbackSpeedIndex,
        setPlaybackSpeedIndex,
    } = useVideoBookSettings();

    const captionStep = CAPTION_SIZE_STEPS[captionSizeIndex] ?? CAPTION_SIZE_STEPS[1];
    const speedStep = PLAYBACK_SPEED_STEPS[playbackSpeedIndex] ?? PLAYBACK_SPEED_STEPS[1];

    const panelRef = useRef<HTMLDivElement>(null);
    useModalAccessibility(panelRef);

    const handleBackdropClick = useCallback(() => {
        onClose();
    }, [onClose]);

    useEffect(() => {
        const onKey = (e: KeyboardEvent) => {
            if (e.key === 'Escape') {
                e.stopPropagation();
                onClose();
            }
        };
        window.addEventListener('keydown', onKey, true);
        return () => window.removeEventListener('keydown', onKey, true);
    }, [onClose]);

    return (
        <div className="vbsp-overlay" onClick={handleBackdropClick}>
            <div
                ref={panelRef}
                className="vbsp-panel"
                role="dialog"
                aria-modal="true"
                aria-labelledby="vbsp-title"
                onClick={(e) => e.stopPropagation()}
            >
                <header className="vbsp-header">
                    <h2 id="vbsp-title" className="vbsp-title">
                        {t(titleKey)}
                    </h2>
                    <PanelCloseButton
                        className="vbp-close-btn vbsp-close"
                        onClick={(e) => {
                            e.stopPropagation();
                            onClose();
                        }}
                        ariaLabel={t('common.close')}
                        title={t('common.close')}
                    />
                </header>

                {/* Card 1 — Captions font size (3 discrete steps: small / default / large;
                    only the endpoint dots are drawn — the slider still snaps to the middle). */}
                <section className="vbsp-card vbsp-card--captions">
                    <h3 className="vbsp-card-title">{t('videobook.videoSettings.captionFontSize')}</h3>
                    <div className="vbsp-slider-row">
                        <FontSizeSmallIcon className="vbsp-font-size-icon vbsp-font-size-icon--sm" fit="contain" aria-hidden />
                        <RangeWithDots
                            min={0}
                            max={CAPTION_SIZE_STEPS.length - 1}
                            step={1}
                            value={captionSizeIndex}
                            onChange={(e) =>
                                setCaptionSizeIndex(Number(e.target.value) as CaptionSizeIndex)
                            }
                            ariaLabel={t('videobook.videoSettings.captionFontSizeAria', {
                                step: t(captionStep.labelKey),
                                pct: captionStep.pct,
                            })}
                            aria-valuemin={0}
                            aria-valuemax={CAPTION_SIZE_STEPS.length - 1}
                            aria-valuenow={captionSizeIndex}
                            aria-valuetext={t(captionStep.labelKey)}
                            tickCount={3}
                        />
                        <FontSizeBigIcon className="vbsp-font-size-icon vbsp-font-size-icon--lg" fit="contain" aria-hidden />
                    </div>
                </section>

                {/* Card 2 — Playback autoplay (videobook-only; 360° videos have no chapters) */}
                {showAutoplay && (
                    <section className="vbsp-card vbsp-card--autoplay">
                        <header className="vbsp-card-header">
                            <h3 className="vbsp-card-title">
                                {t('videobook.videoSettings.playbackAutoplay')}
                            </h3>
                            <PillSwitch
                                checked={autoplayEnabled}
                                onChange={(next) => setAutoplayEnabled(next, true)}
                                label={t('videobook.videoSettings.playbackAutoplay')}
                            />
                        </header>
                        <p className="vbsp-card-hint">{t('videobook.videoSettings.playbackAutoplayHint')}</p>
                    </section>
                )}

                {/* Card 3 — Playback speed (3 discrete steps, mirrors the captions card).
                    Hidden for spatial sound where rate-changing isn't an exposed affordance. */}
                {showPlaybackSpeed && (
                    <section className="vbsp-card vbsp-card--speed">
                        <h3 className="vbsp-card-title">{t('videobook.videoSettings.playbackSpeed')}</h3>
                        <div className="vbsp-slider-row">
                            <PlaybackSpeedTurtleIcon className="vbsp-speed-icon vbsp-speed-icon--slow" width={28} height={14} fit="contain" aria-hidden />
                            <RangeWithDots
                                min={0}
                                max={PLAYBACK_SPEED_STEPS.length - 1}
                                step={1}
                                value={playbackSpeedIndex}
                                onChange={(e) =>
                                    setPlaybackSpeedIndex(Number(e.target.value) as PlaybackSpeedIndex)
                                }
                                ariaLabel={t('videobook.videoSettings.playbackSpeedAria', {
                                    step: t(speedStep.labelKey),
                                    speed: speedStep.rate.toFixed(2),
                                })}
                                aria-valuemin={0}
                                aria-valuemax={PLAYBACK_SPEED_STEPS.length - 1}
                                aria-valuenow={playbackSpeedIndex}
                                aria-valuetext={t(speedStep.labelKey)}
                            />
                            <PlaybackSpeedRabbitIcon className="vbsp-speed-icon vbsp-speed-icon--fast" width={26} height={19} fit="contain" aria-hidden />
                        </div>
                    </section>
                )}
            </div>
        </div>
    );
};

export default VideoBookSettingsPanel;
