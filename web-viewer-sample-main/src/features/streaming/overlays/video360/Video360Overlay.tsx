import React, { useCallback, useEffect, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useVideo360, useVideoBookSettings } from '../../contexts';
import { sendMessage } from '../../messaging';
import {
    requestOrientationPermission,
    useDeviceOrientation,
    isDeviceOrientationSupported,
} from '../../hooks/useDeviceOrientation';
import { speakText, type SpeechController } from '../../../../services/speechSynthesis';
import TtsSpeakerIcon from '../TtsSpeakerIcon';
import PanelCloseButton from '../../../cu/controls/PanelCloseButton';
import {
    MediaSettingsButton,
    MediaMuteButton,
    MediaCaptionsButton,
    MediaPlayPauseButton,
} from '../../../cu/controls/MediaPlayerControls';
import VideoBookSettingsPanel from '../../../cu/videobook/VideoBookSettingsPanel';
import { PLAYBACK_SPEED_STEPS } from '../../../cu/videobook/videoBookSettings';
import { useVideoSphere } from './useVideoSphere';
import onboardingGestureIcon from './onboarding-gesture.svg';
import './Video360Overlay.css';

/**
 * Resolve a 360° video filename to a Vite-bundled URL via the
 * `@nucleus-videos` alias (configured in `vite.config.ts`). Filenames are
 * authored in `interactions.json` (`videoUrl`) without a path; absolute URLs
 * pass through untouched in case a future asset is hosted externally.
 */
const nucleusVideoModules: Record<string, string> = {};
const rawNucleusVideos = import.meta.glob(
    '@nucleus-videos/*.{mp4,webm,mov,vtt}',
    { eager: true, import: 'default' },
);
for (const [path, url] of Object.entries(rawNucleusVideos)) {
    const filename = path.split('/').pop();
    if (filename) nucleusVideoModules[filename] = url as string;
}

function resolveVideoSource(source: string): string {
    if (!source) return source;
    if (source.startsWith('http://') || source.startsWith('https://')) return source;
    return nucleusVideoModules[source] || source;
}

function formatTime(seconds: number): string {
    const m = Math.floor(seconds / 60);
    const s = Math.floor(seconds % 60);
    return `${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}`;
}

/**
 * Drag sensitivity converting CSS pixels to camera degrees. Calibrated to
 * roughly match the Spatial Sound Overlay's listener rotation feel so users
 * who switch between the two experiences don't have to relearn the gesture.
 */
const DRAG_SENSITIVITY = 0.15;

/**
 * How long the brief "360° VIDEO / <title>" overlay lingers on top of the
 * playing sphere before fading out. The CSS opacity transition (~0.6s)
 * runs after this hold completes, so the user sees: hold → fade → gone.
 */
const TITLE_OVERLAY_HOLD_MS = 3000;

/**
 * How long the bottom controls + top bar stay visible after the last interaction
 * before fading out. Matches the videobook player so the two video experiences
 * share the same auto-hide rhythm.
 */
const V360_CONTROLS_AUTO_HIDE_MS = 3000;

type Phase = 'onboarding' | 'player';

const Video360OverlayInner: React.FC = () => {
    const { t, i18n } = useTranslation();
    const video360 = useVideo360();
    const entry = video360.entry!;
    const seekBarRef = useRef<HTMLDivElement>(null);
    const sphereContainerRef = useRef<HTMLDivElement | null>(null);

    const resolvedSource = resolveVideoSource(entry.videoUrl);
    const resolvedCaptions = entry.captionsUrl ? resolveVideoSource(entry.captionsUrl) : undefined;

    // Session-scoped player preferences shared with the videobook (same context, same
    // values). The 360° overlay deliberately ignores `autoplayEnabled` because there
    // are no chapters to flow continuously through.
    const {
        muted, setMuted,
        captionsOn, setCaptionsOn,
        captionSizeIndex,
        playbackSpeedIndex,
    } = useVideoBookSettings();

    // Skip onboarding on subsequent opens within the same provider lifetime
    // (== one streaming session). Tracked on the Video360Context so other
    // components could read it too, and so it survives the overlay's own
    // mount/unmount cycle (close → reopen) without leaking across sessions.
    const [phase, setPhase] = useState<Phase>(() => (video360.hasOnboarded ? 'player' : 'onboarding'));
    const [titleOverlayVisible, setTitleOverlayVisible] = useState(false);
    const [showControls, setShowControls] = useState(true);
    const [settingsOpen, setSettingsOpen] = useState(false);
    const [onboardingTtsPlaying, setOnboardingTtsPlaying] = useState(false);
    const controlsTimerRef = useRef<number | null>(null);
    const onboardingTtsControllerRef = useRef<SpeechController | null>(null);

    const sphere = useVideoSphere();
    const {
        mount, load, play, pause, seek, addRotation,
        setMuted: setVideoMuted, setPlaybackRate,
        isPlaying, isReady, currentTime, duration,
        hasCaptions, activeCueText,
    } = sphere;

    // Preload the video as soon as the entry is set so the sphere host can
    // render the moment we hit the player phase. `isReady` flips to true
    // once metadata is available — the JSX below uses it to gate the
    // sphere div so the Three.js VideoTexture binds against a video that
    // already has frames (see `useVideoSphere` header for why this matters).
    useEffect(() => {
        load(resolvedSource, resolvedCaptions).catch((err) => {
            console.warn('[Video360Overlay] load failed:', err);
        });
    }, [resolvedSource, resolvedCaptions, load]);

    // Mount the Three.js scene the first frame the player phase is rendered.
    const sphereHostRef = useCallback((node: HTMLDivElement | null) => {
        sphereContainerRef.current = node;
        if (node) mount(node);
    }, [mount]);

    // Mirror the session-scoped mute preference onto the hidden `<video>` element.
    // Re-applied on `resolvedSource` change so reopens with a fresh element pick up
    // the user's last choice without a flash of unmuted audio.
    useEffect(() => {
        setVideoMuted(muted);
    }, [muted, resolvedSource, setVideoMuted]);

    // Same for playbackRate — captions are timed off `currentTime` so they automatically
    // follow whatever rate the video plays at.
    useEffect(() => {
        const rate = PLAYBACK_SPEED_STEPS[playbackSpeedIndex]?.rate ?? 1;
        setPlaybackRate(rate);
    }, [playbackSpeedIndex, resolvedSource, setPlaybackRate]);

    /**
     * Show the bottom controls / top bar and (re)arm the auto-hide. Called from a
     * single-tap on the sphere area and from the seek/pointer interactions. Same 3s
     * timeout as the videobook player so the two surfaces feel identical. Auto-hide
     * runs in both play and pause states — the user's intent is purely "did I want to
     * see the chrome right now" and not "is the video moving".
     */
    const resetControlsTimer = useCallback(() => {
        setShowControls(true);
        if (controlsTimerRef.current) window.clearTimeout(controlsTimerRef.current);
        controlsTimerRef.current = window.setTimeout(() => {
            setShowControls(false);
        }, V360_CONTROLS_AUTO_HIDE_MS);
    }, []);

    useEffect(() => () => {
        if (controlsTimerRef.current) window.clearTimeout(controlsTimerRef.current);
    }, []);

    useEffect(() => () => {
        onboardingTtsControllerRef.current?.cancel();
    }, []);

    /** Sphere tap = "wake the chrome". Never affects play/pause — that's the play button. */
    const handleSphereTap = useCallback(() => {
        resetControlsTimer();
    }, [resetControlsTimer]);

    const toggleMuted = useCallback(() => setMuted(!muted), [muted, setMuted]);

    const toggleCaptions = useCallback(() => {
        if (!hasCaptions) return;
        setCaptionsOn(!captionsOn);
    }, [captionsOn, hasCaptions, setCaptionsOn]);

    const handleOpenSettings = useCallback(() => {
        setSettingsOpen(true);
    }, []);

    const handleCloseSettings = useCallback(() => {
        setSettingsOpen(false);
        resetControlsTimer();
    }, [resetControlsTimer]);

    // Device orientation drives the camera locally — Kit must not move while
    // the overlay is open, hence `suppressKitDispatch: true`.
    const orientationSupported = isDeviceOrientationSupported();
    useDeviceOrientation(
        phase === 'player',
        (dYaw, dPitch) => addRotation(dYaw, dPitch),
        { suppressKitDispatch: true },
    );

    // Drag-to-look on the sphere canvas — positive dx pans the camera right,
    // matching the spatial-sound listener convention.
    const dragActive = useRef(false);
    const lastPointer = useRef({ x: 0, y: 0 });

    const handleDragDown = useCallback((e: React.PointerEvent) => {
        if (phase !== 'player' || e.button !== 0) return;
        dragActive.current = true;
        lastPointer.current = { x: e.clientX, y: e.clientY };
        (e.target as HTMLElement).setPointerCapture?.(e.pointerId);
    }, [phase]);

    const handleDragMove = useCallback((e: React.PointerEvent) => {
        if (!dragActive.current) return;
        const dx = e.clientX - lastPointer.current.x;
        const dy = e.clientY - lastPointer.current.y;
        lastPointer.current = { x: e.clientX, y: e.clientY };
        if (Math.abs(dx) > 0.5 || Math.abs(dy) > 0.5) {
            // Negate dx so dragging right rotates the world left (matches the
            // standard "grab the world and pull it" feel).
            addRotation(-dx * DRAG_SENSITIVITY, dy * DRAG_SENSITIVITY);
        }
    }, [addRotation]);

    const handleDragUp = useCallback(() => {
        dragActive.current = false;
    }, []);

    // Lock Kit-side movement & touch-look while the overlay is open. The
    // Kit camera stays exactly where the user spawned it; the 360° sphere
    // handles all rotation client-side.
    useEffect(() => {
        sendMessage('movementInputControl', { enabled: false });
        return () => { sendMessage('movementInputControl', { enabled: true }); };
    }, []);

    const handleClose = useCallback(() => {
        pause();
        video360.close();
    }, [video360, pause]);

    const togglePlayPause = useCallback(() => {
        if (isPlaying) pause();
        else void play();
    }, [isPlaying, pause, play]);

    const handleOnboardingSpeakToggle = useCallback(() => {
        const description = orientationSupported
            ? t('video360.onboarding.description')
            : t('video360.onboarding.descriptionDesktop');
        const text = `${t('video360.onboarding.title')}. ${description}`;

        if (onboardingTtsPlaying) {
            onboardingTtsControllerRef.current?.cancel();
            onboardingTtsControllerRef.current = null;
            setOnboardingTtsPlaying(false);
            return;
        }

        onboardingTtsControllerRef.current?.cancel();
        onboardingTtsControllerRef.current = speakText(text, {
            uiLang: i18n.language,
            onStart: () => setOnboardingTtsPlaying(true),
            onEnd: () => {
                onboardingTtsControllerRef.current = null;
                setOnboardingTtsPlaying(false);
            },
            onError: () => {
                onboardingTtsControllerRef.current = null;
                setOnboardingTtsPlaying(false);
            },
        });
    }, [onboardingTtsPlaying, orientationSupported, t, i18n.language]);

    const handleStartExperience = useCallback(async () => {
        if (orientationSupported) {
            await requestOrientationPermission();
        }
        video360.markOnboarded();
        setPhase('player');
    }, [orientationSupported, video360]);

    // Auto-play + show the brief title overlay once we have both `phase ===
    // 'player'` AND the video is ready (metadata loaded). Gating on
    // `isReady` covers the second-open case: when the overlay mounts
    // straight into the player phase, we wait one extra render for `load`
    // to resolve before constructing the Three.js scene, so the
    // VideoTexture binds against a populated <video> and frames flow
    // immediately. First open already had `load` complete during
    // onboarding so this fires on the same render as the phase flip.
    useEffect(() => {
        if (phase !== 'player' || !isReady) return;
        setTitleOverlayVisible(true);
        void play();
        const hideTimer = window.setTimeout(
            () => setTitleOverlayVisible(false),
            TITLE_OVERLAY_HOLD_MS,
        );
        return () => window.clearTimeout(hideTimer);
    }, [phase, isReady, play]);

    useEffect(() => {
        const handleKeyDown = (e: KeyboardEvent) => {
            if (e.key === 'Escape') handleClose();
            else if (phase === 'player' && (e.key === ' ' || e.key === 'k')) {
                e.preventDefault();
                togglePlayPause();
            }
        };
        window.addEventListener('keydown', handleKeyDown);
        return () => window.removeEventListener('keydown', handleKeyDown);
    });

    const handleSeekBarInteraction = useCallback((clientX: number) => {
        const bar = seekBarRef.current;
        if (!bar || !duration) return;
        const rect = bar.getBoundingClientRect();
        const ratio = Math.max(0, Math.min(1, (clientX - rect.left) / rect.width));
        seek(ratio * duration);
    }, [duration, seek]);

    const handleSeekPointerDown = useCallback((e: React.PointerEvent) => {
        handleSeekBarInteraction(e.clientX);
        const onMove = (ev: PointerEvent) => handleSeekBarInteraction(ev.clientX);
        const onUp = () => {
            window.removeEventListener('pointermove', onMove);
            window.removeEventListener('pointerup', onUp);
        };
        window.addEventListener('pointermove', onMove);
        window.addEventListener('pointerup', onUp);
    }, [handleSeekBarInteraction]);

    const progress = duration > 0 ? (currentTime / duration) * 100 : 0;
    const titleText = t(entry.videoTitle) || t(entry.title);

    // While settings is open: hide the in-overlay top bar + bottom controls so the
    // panel reads as a true modal layer (matches the videobook behavior).
    const chromeVisible = phase === 'player' && showControls && !settingsOpen;

    return (
        <div className={`v360-overlay v360-overlay--${phase}`}>
            <div
                className={`v360-top-bar${phase !== 'player' || chromeVisible ? ' v360-top-bar--visible' : ''}`}
                aria-hidden={phase === 'player' && !chromeVisible ? true : undefined}
            >
                <div className="v360-top-bar-right">
                    <PanelCloseButton
                        className="v360-close-btn"
                        onClick={(e) => { e.stopPropagation(); handleClose(); }}
                    />
                    {phase === 'player' && (
                        <MediaSettingsButton
                            onClick={(e) => { e.stopPropagation(); handleOpenSettings(); }}
                            ariaLabel={t('video360.openSettings', 'Open video settings')}
                        />
                    )}
                </div>
            </div>

            <div className="v360-stage">
                {phase === 'onboarding' && (
                    <>
                        <video
                            className="v360-onboarding-bg-video"
                            src={resolvedSource}
                            preload="metadata"
                            playsInline
                            muted
                            aria-hidden
                            onLoadedMetadata={(e) => {
                                const video = e.currentTarget;
                                video.pause();
                                video.currentTime = 0;
                            }}
                        />
                        <div className="v360-onboarding-bg-scrim" aria-hidden />
                        <div className="v360-onboarding-card">
                            <div className="v360-onboarding-title-row">
                                <h2 className="v360-onboarding-title">{t('video360.onboarding.title')}</h2>
                                <button
                                    type="button"
                                    className={`v360-onboarding-read-btn${onboardingTtsPlaying ? ' v360-onboarding-read-btn--playing' : ''}`}
                                    onClick={handleOnboardingSpeakToggle}
                                    aria-pressed={onboardingTtsPlaying}
                                    aria-label={onboardingTtsPlaying ? 'Stop reading text' : 'Read text aloud'}
                                    title={onboardingTtsPlaying ? 'Stop reading text' : 'Read text aloud'}
                                >
                                    <TtsSpeakerIcon className="v360-onboarding-read-btn-icon" />
                                </button>
                            </div>
                            <img
                                className="v360-onboarding-phone-icon"
                                src={onboardingGestureIcon}
                                alt=""
                                width={91}
                                height={141}
                                draggable={false}
                                aria-hidden
                            />
                            <p className="v360-onboarding-desc">
                                Swipe left right and up/down
                                <br />
                                to look around.
                            </p>
                            <button
                                type="button"
                                className="v360-onboarding-btn"
                                onClick={handleStartExperience}
                            >
                                {t('video360.onboarding.startButton')}
                            </button>
                        </div>
                    </>
                )}

                {phase === 'player' && (
                    <>
                        {/* Sphere host is gated on `isReady` — see useVideoSphere
                            header for why we mustn't construct the Three.js scene
                            against an unloaded <video>. While not ready (typically
                            <1 frame on warm reopen, longer on cold start) we show
                            a lightweight loading state.

                            `onClick` is the tap-to-toggle-chrome handler. Drag
                            handlers stay on `onPointerDown/Move/Up` and are unaffected
                            (a click only fires when no drag-distance threshold was
                            crossed). */}
                        {isReady ? (
                            <div
                                ref={sphereHostRef}
                                className="v360-sphere"
                                onClick={handleSphereTap}
                                onPointerDown={handleDragDown}
                                onPointerMove={handleDragMove}
                                onPointerUp={handleDragUp}
                                onPointerCancel={handleDragUp}
                            />
                        ) : (
                            <div className="v360-loading" role="status" aria-live="polite">
                                <span className="v360-loading-spinner" aria-hidden="true" />
                            </div>
                        )}
                        {/* Transient intro title — fades out after a few seconds.
                            Always rendered while in player phase so the CSS opacity
                            transition can fire when `titleOverlayVisible` flips. */}
                        <div
                            className={`v360-title-overlay${titleOverlayVisible ? '' : ' v360-title-overlay--hidden'}`}
                            aria-hidden={!titleOverlayVisible}
                        >
                            <span className="v360-label">{t('video360.label')}</span>
                            <h1 className="v360-title">{titleText}</h1>
                        </div>
                        {hasCaptions && captionsOn && activeCueText && (
                            <div
                                className={`v360-captions${chromeVisible ? ' v360-captions--with-controls' : ''}`}
                                role="status"
                                aria-live="polite"
                                data-caption-size={captionSizeIndex}
                            >
                                {activeCueText.split('\n').map((line, i) => (
                                    <span key={i} className="v360-caption-line">{line}</span>
                                ))}
                            </div>
                        )}
                    </>
                )}
            </div>

            {phase === 'player' && (
                <div
                    className={`v360-controls${chromeVisible ? ' v360-controls--visible' : ''}`}
                    onClick={(e) => e.stopPropagation()}
                    aria-hidden={!chromeVisible}
                >
                    <div className="v360-seek-row">
                        <div className="v360-seek-dot-left" aria-hidden />
                        <div
                            className="v360-seek-bar"
                            ref={seekBarRef}
                            onPointerDown={handleSeekPointerDown}
                            role="slider"
                            aria-valuemin={0}
                            aria-valuemax={duration}
                            aria-valuenow={currentTime}
                            aria-label="Seek"
                            tabIndex={0}
                        >
                            <div className="v360-seek-track" />
                            <div className="v360-seek-fill" style={{ width: `${progress}%` }} />
                            <div className="v360-seek-thumb" style={{ left: `${progress}%` }} />
                        </div>
                    </div>

                    <div className="v360-time-row">
                        <span className="v360-time">{formatTime(currentTime)}</span>
                        <span className="v360-time">{formatTime(duration)}</span>
                    </div>

                    <div className="v360-transport">
                        <MediaMuteButton
                            className="v360-transport-btn"
                            muted={muted}
                            onClick={(e) => { e.stopPropagation(); toggleMuted(); resetControlsTimer(); }}
                            ariaLabel={muted ? t('video360.unmute', 'Unmute') : t('video360.mute', 'Mute')}
                        />

                        <MediaPlayPauseButton
                            className="v360-transport-btn"
                            isPlaying={isPlaying}
                            onClick={togglePlayPause}
                            ariaLabel={isPlaying ? 'Pause' : 'Play'}
                        />

                        <MediaCaptionsButton
                            className="v360-transport-btn"
                            captionsOn={captionsOn}
                            hasCaptions={hasCaptions}
                            onClick={(e) => { e.stopPropagation(); toggleCaptions(); resetControlsTimer(); }}
                            ariaLabel={captionsOn ? t('video360.hideCaptions') : t('video360.showCaptions')}
                            title={t('video360.captions')}
                        />
                    </div>
                </div>
            )}

            {/* Shared video settings panel — autoplay card hidden for 360° (no chapters). */}
            {settingsOpen && (
                <VideoBookSettingsPanel
                    onClose={handleCloseSettings}
                    showAutoplay={false}
                    titleKey="video360.settingsTitle"
                />
            )}
        </div>
    );
};

const Video360Overlay: React.FC = () => {
    const video360 = useVideo360();
    if (!video360.isOpen || !video360.entry) return null;
    return <Video360OverlayInner />;
};

export default Video360Overlay;
