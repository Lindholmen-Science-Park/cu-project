import React, { useCallback, useEffect, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useSpatialSound, useVideoBookSettings } from '../../contexts';
import { sendMessage } from '../../messaging';
import { requestOrientationPermission, useDeviceOrientation, isDeviceOrientationSupported } from '../../hooks/useDeviceOrientation';
import PanelCloseButton from '../../../cu/controls/PanelCloseButton';
import {
    MediaSettingsButton,
    MediaMuteButton,
    MediaCaptionsButton,
    MediaPlayPauseButton,
} from '../../../cu/controls/MediaPlayerControls';
import VideoBookSettingsPanel from '../../../cu/videobook/VideoBookSettingsPanel';
import headphonesSvg from '../../../cu/figma-export-icons/headphones.svg';
import { useAmbisonicPlayer } from './useAmbisonicPlayer';
import './SpatialSoundOverlay.css';

const nucleusSoundModules: Record<string, string> = {};
const rawNucleusSounds = import.meta.glob(
    '@nucleus-sounds/**/*.{wav,mp3,ogg,flac,vtt}',
    { eager: true, import: 'default' },
);
for (const [path, url] of Object.entries(rawNucleusSounds)) {
    const filename = path.split('/').pop();
    if (filename) nucleusSoundModules[filename] = url as string;
}

function resolveSoundSource(source: string): string {
    if (!source) return source;
    if (source.startsWith('http://') || source.startsWith('https://')) return source;
    return nucleusSoundModules[source] || source;
}

function formatTime(seconds: number): string {
    const m = Math.floor(seconds / 60);
    const s = Math.floor(seconds % 60);
    return `${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}`;
}

const KIT_SENSITIVITY = 0.15;

const Phone360Icon: React.FC = () => (
    <svg className="ssp-onboarding-phone-icon" width="120" height="148" viewBox="0 0 120 148" fill="none" xmlns="http://www.w3.org/2000/svg" aria-hidden>
        <rect x="30" y="8" width="60" height="104" rx="10" stroke="#351A84" strokeWidth="2.5" fill="rgba(53,26,132,0.06)" />
        <rect x="48" y="14" width="24" height="3" rx="1.5" fill="#351A84" opacity="0.3" />
        <circle cx="60" cy="56" r="20" stroke="#351A84" strokeWidth="2" fill="none" />
        <ellipse cx="60" cy="56" rx="10" ry="20" stroke="#351A84" strokeWidth="1.2" fill="none" />
        <line x1="40" y1="56" x2="80" y2="56" stroke="#351A84" strokeWidth="1.2" />
        <path d="M44 45 Q60 42 76 45" stroke="#351A84" strokeWidth="0.8" fill="none" />
        <path d="M44 67 Q60 70 76 67" stroke="#351A84" strokeWidth="0.8" fill="none" />
        <text x="60" y="92" textAnchor="middle" fontSize="13" fontWeight="700" fontFamily="Lexend, sans-serif" fill="#351A84">360°</text>
        <path d="M22 70 C12 54 14 34 28 22" stroke="#DCFF7D" strokeWidth="3" fill="none" strokeLinecap="round" />
        <polygon points="25,18 33,22 27,28" fill="#DCFF7D" />
        <path d="M98 42 C108 58 106 78 92 90" stroke="#DCFF7D" strokeWidth="3" fill="none" strokeLinecap="round" />
        <polygon points="95,94 87,90 93,84" fill="#DCFF7D" />
    </svg>
);

/**
 * Auto-hide timeout for the spatial sound chrome — matches the videobook + 360
 * overlays so the three immersive-media surfaces all share the same fade rhythm.
 */
const SSP_CONTROLS_AUTO_HIDE_MS = 3000;

const SpatialSoundOverlayInner: React.FC = () => {
    const { t } = useTranslation();
    const spatialSound = useSpatialSound();
    const entry = spatialSound.entry!;
    const seekBarRef = useRef<HTMLDivElement>(null);

    const resolvedSource = resolveSoundSource(entry.soundUrl);
    const resolvedCaptions = entry.captionsUrl ? resolveSoundSource(entry.captionsUrl) : undefined;

    // Session-scoped player preferences — same context the videobook + 360 overlay use
    // so toggling mute/captions/caption-size on one surface persists onto the others.
    // `autoplayEnabled` and `playbackSpeedIndex` are intentionally ignored here: the
    // spatial sound experience has no chapters and isn't designed for rate-changing.
    const {
        muted, setMuted,
        captionsOn, setCaptionsOn,
        captionSizeIndex,
    } = useVideoBookSettings();

    // Skip onboarding on subsequent opens within the same provider lifetime
    // (== one streaming session). Tracked on the SpatialSoundContext so other
    // components could read it too, and so it survives the overlay's own
    // mount/unmount cycle (close → reopen) without leaking across sessions.
    const [phase, setPhase] = useState<'onboarding' | 'player'>(() =>
        spatialSound.hasOnboarded ? 'player' : 'onboarding',
    );
    const [showControls, setShowControls] = useState(true);
    const [settingsOpen, setSettingsOpen] = useState(false);
    const controlsTimerRef = useRef<number | null>(null);

    const player = useAmbisonicPlayer();
    const {
        load, play, pause, seek, setRotation,
        setMuted: setPlayerMuted,
        isPlaying, currentTime, duration,
        hasCaptions, activeCueText,
    } = player;

    const listenerYawRef = useRef(0);
    const listenerPitchRef = useRef(0);

    // Load the sound file (and optional captions) when the overlay opens / source changes.
    useEffect(() => {
        load(resolvedSource, resolvedCaptions).catch((err) => {
            console.warn('[SpatialSoundOverlay] load failed:', err);
        });
    }, [resolvedSource, resolvedCaptions, load]);

    // Mirror the session-scoped mute preference onto the player's gain node. The
    // player keeps the value in a ref so this effect is safe to fire before the audio
    // context is ready; the gain node picks up the latest value on creation.
    useEffect(() => {
        setPlayerMuted(muted);
    }, [muted, resolvedSource, setPlayerMuted]);

    /**
     * Show the bottom controls / top bar and (re)arm the auto-hide. Called on a
     * single-tap of the visualization area and on any seek/transport interaction.
     * Same 3 s timeout as the videobook + 360° overlays — auto-hide runs in both
     * play and pause states because the user's intent is purely "do I want to see
     * the chrome right now" and not "is the audio moving".
     */
    const resetControlsTimer = useCallback(() => {
        setShowControls(true);
        if (controlsTimerRef.current) window.clearTimeout(controlsTimerRef.current);
        controlsTimerRef.current = window.setTimeout(() => {
            setShowControls(false);
        }, SSP_CONTROLS_AUTO_HIDE_MS);
    }, []);

    useEffect(() => () => {
        if (controlsTimerRef.current) window.clearTimeout(controlsTimerRef.current);
    }, []);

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

    const updateListenerOrientation = useCallback((dYaw: number, dPitch: number) => {
        listenerYawRef.current += dYaw;
        listenerPitchRef.current = Math.max(-89, Math.min(89, listenerPitchRef.current + dPitch));
        setRotation(listenerYawRef.current, listenerPitchRef.current);
    }, [setRotation]);

    // Device orientation drives listener rotation once the player phase is active
    const orientationSupported = isDeviceOrientationSupported();
    useDeviceOrientation(phase === 'player' && isPlaying, updateListenerOrientation);

    // Drag-to-look -> Kit camera + spatial audio listener
    const dragActive = useRef(false);
    const dragMoved = useRef(false);
    const lastPointer = useRef({ x: 0, y: 0 });

    const handleVisDragDown = useCallback((e: React.PointerEvent) => {
        if (phase !== 'player' || e.button !== 0) return;
        dragActive.current = true;
        dragMoved.current = false;
        lastPointer.current = { x: e.clientX, y: e.clientY };
        (e.target as HTMLElement).setPointerCapture?.(e.pointerId);
    }, [phase]);

    const handleVisDragMove = useCallback((e: React.PointerEvent) => {
        if (!dragActive.current) return;
        const dx = e.clientX - lastPointer.current.x;
        const dy = e.clientY - lastPointer.current.y;
        lastPointer.current = { x: e.clientX, y: e.clientY };
        if (Math.abs(dx) > 0.5 || Math.abs(dy) > 0.5) {
            dragMoved.current = true;
            sendMessage('touchLookDelta', { dx, dy });
            // Match Kit's sign convention for the audio listener
            updateListenerOrientation(-dx * KIT_SENSITIVITY, -(dy * KIT_SENSITIVITY));
        }
    }, [updateListenerOrientation]);

    const handleVisDragUp = useCallback(() => {
        dragActive.current = false;
    }, []);

    /**
     * Tap on the visualization (no drag happened) wakes the chrome — same gesture
     * model as the videobook + 360 overlays. Drag gestures are detected via
     * `dragMoved` and skip the wake so slow rotations don't keep flashing the UI.
     */
    const handleVisualizationTap = useCallback(() => {
        if (phase !== 'player') return;
        if (dragMoved.current) return;
        resetControlsTimer();
    }, [phase, resetControlsTimer]);

    // Movement is disabled while the overlay is open
    useEffect(() => {
        sendMessage('movementInputControl', { enabled: false });
        return () => { sendMessage('movementInputControl', { enabled: true }); };
    }, []);

    const handleClose = useCallback(() => {
        if (controlsTimerRef.current) window.clearTimeout(controlsTimerRef.current);
        pause();
        spatialSound.close();
    }, [spatialSound, pause]);

    const togglePlayPause = useCallback(() => {
        if (isPlaying) {
            pause();
        } else {
            void play();
        }
    }, [isPlaying, pause, play]);

    const handleStartExperience = useCallback(async () => {
        if (orientationSupported) {
            await requestOrientationPermission();
        }
        spatialSound.markOnboarded();
        setPhase('player');
        await play();
    }, [orientationSupported, play, spatialSound]);

    // Auto-play when we mount straight into the player phase (skipped
    // onboarding because the user already saw it earlier this session).
    // The orientation permission grant from the first onboarding persists
    // for the page lifetime, so we don't need to re-request it here.
    const skippedOnboardingRef = useRef(phase === 'player');
    useEffect(() => {
        if (!skippedOnboardingRef.current) return;
        skippedOnboardingRef.current = false;
        void play();
    }, [play]);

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
        const time = ratio * duration;
        seek(time);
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

    // While settings is open: hide the in-overlay top bar + bottom controls so the
    // panel reads as a true modal layer (matches videobook + 360 behaviour).
    const chromeVisible = phase === 'player' && showControls && !settingsOpen;

    return (
        <div className="ssp-overlay">
            {/* Top bar — close + settings. In onboarding always visible, in player phase
                fades in/out with the rest of the chrome via the `--visible` modifier. */}
            <div
                className={`ssp-top-bar${phase !== 'player' || chromeVisible ? ' ssp-top-bar--visible' : ''}`}
                aria-hidden={phase === 'player' && !chromeVisible ? true : undefined}
            >
                <div className="ssp-top-bar-right">
                    <PanelCloseButton
                        className="ssp-close-btn"
                        onClick={(e) => { e.stopPropagation(); handleClose(); }}
                    />
                    {phase === 'player' && (
                        <MediaSettingsButton
                            onClick={(e) => { e.stopPropagation(); handleOpenSettings(); }}
                            ariaLabel={t('spatialSound.openSettings', 'Open audio settings')}
                        />
                    )}
                </div>
            </div>

            {/* Header */}
            <div className="ssp-header">
                <span className="ssp-label">{t('spatialSound.label')}</span>
                <h1 className="ssp-title">{t(entry.soundTitle) || t(entry.title)}</h1>
            </div>

            {/* Center area - onboarding card or player visualization. `onClick` is the
                tap-to-toggle-chrome handler for the player phase; drag handlers stay on
                pointer events and are unaffected (a click only fires when no drag-
                distance threshold was crossed — `dragMoved` guards that case). */}
            <div
                className={`ssp-visualization${phase === 'player' ? ' ssp-visualization--draggable' : ''}`}
                onClick={handleVisualizationTap}
                onPointerDown={handleVisDragDown}
                onPointerMove={handleVisDragMove}
                onPointerUp={handleVisDragUp}
                onPointerCancel={handleVisDragUp}
            >
                {phase === 'onboarding' ? (
                    <div className="ssp-onboarding-card">
                        <h2 className="ssp-onboarding-title">{t('spatialSound.onboarding.title')}</h2>
                        <Phone360Icon />
                        <p className="ssp-onboarding-desc">
                            {orientationSupported
                                ? t('spatialSound.onboarding.description')
                                : t('spatialSound.onboarding.descriptionDesktop')}
                        </p>
                        <button
                            type="button"
                            className="ssp-onboarding-btn"
                            onClick={handleStartExperience}
                        >
                            {t('spatialSound.onboarding.startButton')}
                        </button>
                    </div>
                ) : (
                    <div className="ssp-rings">
                        <div className={`ssp-ring ssp-ring--4${isPlaying ? ' ssp-ring--playing' : ''}`} />
                        <div className={`ssp-ring ssp-ring--3${isPlaying ? ' ssp-ring--playing' : ''}`} />
                        <div className={`ssp-ring ssp-ring--2${isPlaying ? ' ssp-ring--playing' : ''}`} />
                        <div className={`ssp-ring ssp-ring--1${isPlaying ? ' ssp-ring--playing' : ''}`} />
                        <img className="ssp-icon" src={headphonesSvg} alt="" draggable={false} aria-hidden />
                    </div>
                )}

                {phase === 'player' && hasCaptions && captionsOn && activeCueText && (
                    <div
                        className={`ssp-captions${chromeVisible ? ' ssp-captions--with-controls' : ''}`}
                        role="status"
                        aria-live="polite"
                        data-caption-size={captionSizeIndex}
                    >
                        {activeCueText.split('\n').map((line, i) => (
                            <span key={i} className="ssp-caption-line">{line}</span>
                        ))}
                    </div>
                )}
            </div>

            {/* Bottom controls — hidden during onboarding, auto-fade in player phase. */}
            {phase === 'player' && <div
                className={`ssp-controls${chromeVisible ? ' ssp-controls--visible' : ''}`}
                onClick={(e) => e.stopPropagation()}
                aria-hidden={!chromeVisible}
            >
                <div className="ssp-seek-row">
                    <div className="ssp-seek-dot-left" aria-hidden />
                    <div
                        className="ssp-seek-bar"
                        ref={seekBarRef}
                        onPointerDown={handleSeekPointerDown}
                        role="slider"
                        aria-valuemin={0}
                        aria-valuemax={duration}
                        aria-valuenow={currentTime}
                        aria-label="Seek"
                        tabIndex={0}
                    >
                        <div className="ssp-seek-track" />
                        <div className="ssp-seek-fill" style={{ width: `${progress}%` }} />
                        <div className="ssp-seek-thumb" style={{ left: `${progress}%` }} />
                    </div>
                </div>

                <div className="ssp-time-row">
                    <span className="ssp-time">{formatTime(currentTime)}</span>
                    <span className="ssp-time">{formatTime(duration)}</span>
                </div>

                <div className="ssp-transport">
                    <MediaMuteButton
                        className="ssp-transport-btn"
                        muted={muted}
                        onClick={(e) => { e.stopPropagation(); toggleMuted(); resetControlsTimer(); }}
                        ariaLabel={muted ? t('spatialSound.unmute', 'Unmute') : t('spatialSound.mute', 'Mute')}
                    />

                    <MediaPlayPauseButton
                        className="ssp-transport-btn"
                        isPlaying={isPlaying}
                        onClick={togglePlayPause}
                        ariaLabel={isPlaying ? 'Pause' : 'Play'}
                    />

                    <MediaCaptionsButton
                        className="ssp-transport-btn"
                        captionsOn={captionsOn}
                        hasCaptions={hasCaptions}
                        onClick={(e) => { e.stopPropagation(); toggleCaptions(); resetControlsTimer(); }}
                        ariaLabel={captionsOn ? t('spatialSound.hideCaptions') : t('spatialSound.showCaptions')}
                        title={t('spatialSound.captions')}
                    />
                </div>
            </div>}

            {/* Shared media settings panel — captions card only (no autoplay, no speed). */}
            {settingsOpen && (
                <VideoBookSettingsPanel
                    onClose={handleCloseSettings}
                    showAutoplay={false}
                    showPlaybackSpeed={false}
                    titleKey="spatialSound.settingsTitle"
                />
            )}
        </div>
    );
};

const SpatialSoundOverlay: React.FC = () => {
    const spatialSound = useSpatialSound();
    if (!spatialSound.isOpen || !spatialSound.entry) return null;
    return <SpatialSoundOverlayInner />;
};

export default SpatialSoundOverlay;
