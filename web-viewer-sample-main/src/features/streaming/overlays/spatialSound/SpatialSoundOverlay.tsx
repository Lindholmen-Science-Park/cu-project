import React, { useCallback, useEffect, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useControl } from '../../contexts';
import { sendMessage } from '../../messaging';
import { requestOrientationPermission, useDeviceOrientation, isDeviceOrientationSupported } from '../../hooks/useDeviceOrientation';
import PanelCloseButton from '../../../cu/controls/PanelCloseButton';
import closedCaptioningSvg from '../../../cu/figma-export-icons/ClosedCaptioning.svg';
import headphonesSvg from '../../../cu/figma-export-icons/headphones.svg';
import './SpatialSoundOverlay.css';

const nucleusSoundModules: Record<string, string> = {};
const rawNucleusSounds = import.meta.glob(
    '@nucleus-sounds/*.{wav,mp3,ogg,flac}',
    { eager: true, import: 'default' },
);
for (const [path, url] of Object.entries(rawNucleusSounds)) {
    const filename = path.split('/').pop();
    if (filename) nucleusSoundModules[filename] = url as string;
}

function resolveSoundSource(source: string): string {
    if (source.startsWith('http://') || source.startsWith('https://')) return source;
    return nucleusSoundModules[source] || source;
}

function formatTime(seconds: number): string {
    const m = Math.floor(seconds / 60);
    const s = Math.floor(seconds % 60);
    return `${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}`;
}

const DEG_TO_RAD = Math.PI / 180;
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

const SpatialSoundOverlayInner: React.FC = () => {
    const { t } = useTranslation();
    const ctrl = useControl();
    const entry = ctrl.spatialSoundEntry!;
    const audioRef = useRef<HTMLAudioElement>(null);
    const seekBarRef = useRef<HTMLDivElement>(null);

    const resolvedSource = resolveSoundSource(entry.soundUrl);

    const [phase, setPhase] = useState<'onboarding' | 'player'>('onboarding');
    const [isPlaying, setIsPlaying] = useState(false);
    const [currentTime, setCurrentTime] = useState(0);
    const [duration, setDuration] = useState(0);
    const [isSeeking, setIsSeeking] = useState(false);

    // --- Spatial audio (Web Audio API) ---
    const audioCtxRef = useRef<AudioContext | null>(null);
    const listenerYawRef = useRef(0);
    const listenerPitchRef = useRef(0);

    const updateListenerOrientation = useCallback((dYaw: number, dPitch: number) => {
        listenerYawRef.current += dYaw;
        listenerPitchRef.current = Math.max(-89, Math.min(89, listenerPitchRef.current + dPitch));

        const ctx = audioCtxRef.current;
        if (!ctx) return;

        const yawRad = listenerYawRef.current * DEG_TO_RAD;
        const pitchRad = listenerPitchRef.current * DEG_TO_RAD;
        const cosPitch = Math.cos(pitchRad);
        const listener = ctx.listener;

        if (listener.forwardX !== undefined) {
            listener.forwardX.value = -Math.sin(yawRad) * cosPitch;
            listener.forwardY.value = Math.sin(pitchRad);
            listener.forwardZ.value = -Math.cos(yawRad) * cosPitch;
        } else {
            // Fallback for older browsers
            (listener as any).setOrientation(
                -Math.sin(yawRad) * cosPitch,
                Math.sin(pitchRad),
                -Math.cos(yawRad) * cosPitch,
                0, 1, 0,
            );
        }
    }, []);

    const setupSpatialAudio = useCallback(async () => {
        const audio = audioRef.current;
        if (!audio || audioCtxRef.current) return;

        const ctx = new AudioContext();
        if (ctx.state === 'suspended') await ctx.resume();
        audioCtxRef.current = ctx;

        const source = ctx.createMediaElementSource(audio);

        const panner = ctx.createPanner();
        panner.panningModel = 'HRTF';
        panner.distanceModel = 'inverse';
        panner.refDistance = 1;
        panner.maxDistance = 100;
        panner.rolloffFactor = 0;
        panner.coneInnerAngle = 360;
        panner.coneOuterAngle = 360;
        panner.positionX.value = 0;
        panner.positionY.value = 0;
        panner.positionZ.value = -1;

        source.connect(panner);
        panner.connect(ctx.destination);

        const listener = ctx.listener;
        if (listener.positionX !== undefined) {
            listener.positionX.value = 0;
            listener.positionY.value = 0;
            listener.positionZ.value = 0;
            listener.forwardX.value = 0;
            listener.forwardY.value = 0;
            listener.forwardZ.value = -1;
            listener.upX.value = 0;
            listener.upY.value = 1;
            listener.upZ.value = 0;
        } else {
            (listener as any).setPosition(0, 0, 0);
            (listener as any).setOrientation(0, 0, -1, 0, 1, 0);
        }

        listenerYawRef.current = 0;
        listenerPitchRef.current = 0;
    }, []);

    useEffect(() => {
        return () => {
            audioCtxRef.current?.close().catch(() => {});
            audioCtxRef.current = null;
        };
    }, []);

    // --- Device orientation → Kit camera + spatial audio ---
    const orientationSupported = isDeviceOrientationSupported();
    useDeviceOrientation(phase === 'player' && isPlaying, updateListenerOrientation);

    // --- Drag-to-look → Kit camera + spatial audio ---
    const dragActive = useRef(false);
    const lastPointer = useRef({ x: 0, y: 0 });

    const handleVisDragDown = useCallback((e: React.PointerEvent) => {
        if (phase !== 'player' || e.button !== 0) return;
        dragActive.current = true;
        lastPointer.current = { x: e.clientX, y: e.clientY };
        (e.target as HTMLElement).setPointerCapture?.(e.pointerId);
    }, [phase]);

    const handleVisDragMove = useCallback((e: React.PointerEvent) => {
        if (!dragActive.current) return;
        const dx = e.clientX - lastPointer.current.x;
        const dy = e.clientY - lastPointer.current.y;
        lastPointer.current = { x: e.clientX, y: e.clientY };
        if (Math.abs(dx) > 0.5 || Math.abs(dy) > 0.5) {
            sendMessage('touchLookDelta', { dx, dy });
            // Match Kit's sign convention for the audio listener
            updateListenerOrientation(-dx * KIT_SENSITIVITY, -(dy * KIT_SENSITIVITY));
        }
    }, [updateListenerOrientation]);

    const handleVisDragUp = useCallback(() => {
        dragActive.current = false;
    }, []);

    // --- Movement disabled while overlay is open ---
    useEffect(() => {
        sendMessage('movementInputControl', { enabled: false });
        return () => { sendMessage('movementInputControl', { enabled: true }); };
    }, []);

    const handleClose = useCallback(() => {
        ctrl.setSpatialSoundOpen(false);
        ctrl.setSpatialSoundEntry(null);
    }, [ctrl]);

    const handleStartExperience = useCallback(async () => {
        if (orientationSupported) {
            await requestOrientationPermission();
        }
        await setupSpatialAudio();
        setPhase('player');
        const audio = audioRef.current;
        if (audio) audio.play().catch(() => {});
    }, [orientationSupported, setupSpatialAudio]);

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

    const togglePlayPause = useCallback(() => {
        const audio = audioRef.current;
        if (!audio) return;
        if (audio.paused) {
            audioCtxRef.current?.resume();
            audio.play().catch(() => {});
        } else {
            audio.pause();
        }
    }, []);

    const handleTimeUpdate = useCallback(() => {
        if (isSeeking) return;
        const audio = audioRef.current;
        if (audio) setCurrentTime(audio.currentTime);
    }, [isSeeking]);

    const handleLoadedMetadata = useCallback(() => {
        const audio = audioRef.current;
        if (audio) setDuration(audio.duration);
    }, []);

    const handleAudioEnded = useCallback(() => {
        setIsPlaying(false);
    }, []);

    const handleSeekBarInteraction = useCallback((clientX: number) => {
        const bar = seekBarRef.current;
        const audio = audioRef.current;
        if (!bar || !audio || !duration) return;
        const rect = bar.getBoundingClientRect();
        const ratio = Math.max(0, Math.min(1, (clientX - rect.left) / rect.width));
        const time = ratio * duration;
        audio.currentTime = time;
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
        <div className="ssp-overlay">
            <audio
                ref={audioRef}
                src={resolvedSource}
                crossOrigin="anonymous"
                onPlay={() => setIsPlaying(true)}
                onPause={() => setIsPlaying(false)}
                onEnded={handleAudioEnded}
                onTimeUpdate={handleTimeUpdate}
                onLoadedMetadata={handleLoadedMetadata}
                preload="metadata"
            />

            {/* Top bar with close */}
            <div className="ssp-top-bar">
                <div className="ssp-top-bar-right">
                    <PanelCloseButton
                        className="ssp-close-btn"
                        onClick={(e) => { e.stopPropagation(); handleClose(); }}
                    />
                </div>
            </div>

            {/* Header */}
            <div className="ssp-header">
                <span className="ssp-label">{t('spatialSound.label')}</span>
                <h1 className="ssp-title">{entry.soundTitle || t(entry.title)}</h1>
            </div>

            {/* Center area — onboarding card or player visualization */}
            <div
                className={`ssp-visualization${phase === 'player' ? ' ssp-visualization--draggable' : ''}`}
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
            </div>

            {/* Bottom controls — hidden during onboarding */}
            {phase === 'player' && <div className="ssp-controls" onClick={(e) => e.stopPropagation()}>
                {/* Seek bar */}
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

                {/* Transport buttons */}
                <div className="ssp-transport">
                    <button
                        type="button"
                        className="ssp-ctrl-btn ssp-ctrl-btn--lg"
                        onClick={togglePlayPause}
                        aria-label={isPlaying ? 'Pause' : 'Play'}
                    >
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

                    <button
                        type="button"
                        className="ssp-ctrl-btn ssp-ctrl-btn--cc ssp-ctrl-btn--disabled"
                        aria-label="Captions"
                        title="Captions"
                        disabled
                    >
                        <img src={closedCaptioningSvg} alt="" width="20" height="20" draggable={false} aria-hidden />
                    </button>
                </div>
            </div>}
        </div>
    );
};

const SpatialSoundOverlay: React.FC = () => {
    const ctrl = useControl();
    if (!ctrl.spatialSoundOpen || !ctrl.spatialSoundEntry) return null;
    return <SpatialSoundOverlayInner />;
};

export default SpatialSoundOverlay;
