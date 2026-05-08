import React, { useCallback, useEffect, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useVideo360, useVideoBookSettings } from '../../contexts';
import { sendMessage } from '../../messaging';
import { subscribeXformViewCameraReady } from '../xformViewCameraChannel';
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
import onboardingGestureIcon from '@icons/onboarding/onboarding-gesture.svg';
import './Video360Overlay.css';

/** Resolves a filename to its Vite-bundled URL via `@nucleus-videos`. */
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

/** Degrees per CSS pixel — calibrated to match SpatialSoundOverlay's feel. */
const DRAG_SENSITIVITY = 0.15;

/** Title overlay hold before fade. */
const TITLE_OVERLAY_HOLD_MS = 3000;

/** Chrome auto-hide timeout — matches videobook + spatial sound. */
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

    // Session-scoped prefs shared with videobook. Ignores autoplay (no chapters).
    const {
        muted, setMuted,
        captionsOn, setCaptionsOn,
        captionSizeIndex,
        playbackSpeedIndex,
    } = useVideoBookSettings();

    // Skip onboarding on re-opens within the same session.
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

    // Preload so the sphere can mount the moment we hit player phase.
    // `isReady` gates the sphere div so VideoTexture binds against a
    // populated <video> (see useVideoSphere header).
    useEffect(() => {
        load(resolvedSource, resolvedCaptions).catch((err) => {
            console.warn('[Video360Overlay] load failed:', err);
        });
    }, [resolvedSource, resolvedCaptions, load]);

    const sphereHostRef = useCallback((node: HTMLDivElement | null) => {
        sphereContainerRef.current = node;
        if (node) mount(node);
    }, [mount]);

    useEffect(() => {
        setVideoMuted(muted);
    }, [muted, resolvedSource, setVideoMuted]);

    useEffect(() => {
        const rate = PLAYBACK_SPEED_STEPS[playbackSpeedIndex]?.rate ?? 1;
        setPlaybackRate(rate);
    }, [playbackSpeedIndex, resolvedSource, setPlaybackRate]);

    /** Wake chrome + arm auto-hide. Runs in both play and pause states. */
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

    /** Sphere tap wakes the chrome. Play/pause is the play button. */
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

    // Device orientation drives the sphere only, never Kit.
    const orientationSupported = isDeviceOrientationSupported();
    useDeviceOrientation(
        phase === 'player',
        (dYaw, dPitch) => addRotation(dYaw, dPitch),
        { suppressKitDispatch: true },
    );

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
            // Negate dx for "grab the world and pull it" feel.
            addRotation(-dx * DRAG_SENSITIVITY, dy * DRAG_SENSITIVITY);
        }
    }, [addRotation]);

    const handleDragUp = useCallback(() => {
        dragActive.current = false;
    }, []);

    // Lock Kit movement so a stray WASD step doesn't corrupt the saved
    // pose restored on close. The sphere owns all rotation client-side.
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

        // Teleport + wait for ack before revealing player phase. (For
        // 360° the sphere covers the viewport once mounted so a missed
        // ack is benign; gating just keeps lifecycle parallel to spatial sound.)
        if (entry.primPath) {
            await new Promise<void>((resolve) => {
                let settled = false;
                const finish = () => {
                    if (settled) return;
                    settled = true;
                    unsubscribe();
                    window.clearTimeout(timeoutId);
                    resolve();
                };
                const unsubscribe = subscribeXformViewCameraReady((payload) => {
                    if (payload.primPath !== entry.primPath) return;
                    finish();
                });
                const timeoutId = window.setTimeout(finish, 1200);
                sendMessage('playerEnterXformView', { primPath: entry.primPath });
            });
        }

        setPhase('player');
    }, [orientationSupported, video360, entry.primPath]);

    // Auto-play + show title once player phase + video are both ready.
    // Gating on isReady covers second-open (waits for VideoTexture to
    // bind against a populated <video>).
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

    // Teleport ownership: enter via context.open() (skip-onboarding) or
    // handleStartExperience (first-open). Exit on unmount. Mirrors
    // SpatialSoundOverlay.
    useEffect(() => {
        return () => {
            sendMessage('playerExitXformView', {});
        };
    }, []);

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

    // Hide chrome while settings is open so the panel reads as a true modal.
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
                        {/* Sphere gated on isReady (see useVideoSphere header). */}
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
                        {/* Transient intro title — fades out after a few seconds. */}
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

            {/* Autoplay card hidden — no chapters in 360°. */}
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
