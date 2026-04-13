import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { sendMessage } from '../../streaming/messaging';
import type { VideoBookEntry } from './VideoBookOverlay';
import arrowClockwiseSvg from '../../cu/figma-export-icons/ArrowClockwise.svg';
import closedCaptioningSvg from '../../cu/figma-export-icons/ClosedCaptioning.svg';
import './VideoBookPlayer.css';

const nucleusVideoModules: Record<string, string> = {};
const rawNucleusVideos = import.meta.glob(
    '@nucleus-videos/*.{mp4,webm,ogg}',
    { eager: true, import: 'default' },
);
for (const [path, url] of Object.entries(rawNucleusVideos)) {
    const filename = path.split('/').pop();
    if (filename) nucleusVideoModules[filename] = url as string;
}

const kitVideoModules: Record<string, string> = {};
const rawKitVideos = import.meta.glob(
    '@kit-videos/*.{mp4,webm,ogg}',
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

interface VideoBookPlayerProps {
    entry: VideoBookEntry;
    startAtSeconds: number;
    onBack: () => void;
    onClose: () => void;
}

function formatTime(seconds: number): string {
    const m = Math.floor(seconds / 60);
    const s = Math.floor(seconds % 60);
    return `${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}`;
}

const VideoBookPlayer: React.FC<VideoBookPlayerProps> = ({ entry, startAtSeconds, onBack, onClose }) => {
    const videoRef = useRef<HTMLVideoElement>(null);
    const controlsTimerRef = useRef<number | null>(null);
    const seekBarRef = useRef<HTMLDivElement>(null);

    const resolvedSource = useMemo(() => resolveVideoSource(entry.videoUrl), [entry.videoUrl]);

    const [isPlaying, setIsPlaying] = useState(false);
    const [currentTime, setCurrentTime] = useState(0);
    const [duration, setDuration] = useState(0);
    const [showControls, setShowControls] = useState(true);
    const [autoplay, setAutoplay] = useState(false);
    const autoplayRef = useRef(false);
    const [captionsOn, setCaptionsOn] = useState(false);
    const [isSeeking, setIsSeeking] = useState(false);

    const hasCaptions = !!entry.captionsUrl;

    useEffect(() => { autoplayRef.current = autoplay; }, [autoplay]);

    useEffect(() => {
        sendMessage('movementInputControl', { enabled: false });
        return () => { sendMessage('movementInputControl', { enabled: true }); };
    }, []);

    useEffect(() => {
        const video = videoRef.current;
        if (!video) return;
        const onCanPlay = () => {
            if (startAtSeconds > 0) video.currentTime = startAtSeconds;
            video.play().catch(() => {});
        };
        if (video.readyState >= 3) {
            onCanPlay();
        } else {
            video.addEventListener('canplay', onCanPlay, { once: true });
            return () => video.removeEventListener('canplay', onCanPlay);
        }
    }, [startAtSeconds]);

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
        const chapters = entry.chapters;
        for (let i = chapters.length - 1; i >= 0; i--) {
            if (currentTime >= chapters[i].timestampSeconds) return i;
        }
        return 0;
    }, [currentTime, entry.chapters]);

    const resetControlsTimer = useCallback(() => {
        setShowControls(true);
        if (controlsTimerRef.current) window.clearTimeout(controlsTimerRef.current);
        controlsTimerRef.current = window.setTimeout(() => {
            if (isPlaying) setShowControls(false);
        }, 3000);
    }, [isPlaying]);

    const togglePlayPause = useCallback(() => {
        const video = videoRef.current;
        if (!video) return;
        if (video.paused) video.play().catch(() => {});
        else video.pause();
    }, []);

    const seekTo = useCallback((seconds: number) => {
        const video = videoRef.current;
        if (video) {
            video.currentTime = seconds;
            resetControlsTimer();
        }
    }, [resetControlsTimer]);

    const skipPrev = useCallback(() => {
        const chapters = entry.chapters;
        const target = activeChapterIndex > 0 ? activeChapterIndex - 1 : 0;
        seekTo(chapters[target].timestampSeconds);
    }, [entry.chapters, activeChapterIndex, seekTo]);

    const skipNext = useCallback(() => {
        const chapters = entry.chapters;
        const target = activeChapterIndex < chapters.length - 1 ? activeChapterIndex + 1 : activeChapterIndex;
        seekTo(chapters[target].timestampSeconds);
    }, [entry.chapters, activeChapterIndex, seekTo]);

    const toggleAutoplay = useCallback(() => {
        setAutoplay((prev) => !prev);
    }, []);

    const toggleCaptions = useCallback(() => {
        const video = videoRef.current;
        if (!video || !video.textTracks.length) return;
        const track = video.textTracks[0];
        const next = track.mode === 'showing' ? 'hidden' : 'showing';
        track.mode = next;
        setCaptionsOn(next === 'showing');
    }, []);

    const handleTimeUpdate = useCallback(() => {
        if (isSeeking) return;
        const video = videoRef.current;
        if (video) setCurrentTime(video.currentTime);
    }, [isSeeking]);

    const handleLoadedMetadata = useCallback(() => {
        const video = videoRef.current;
        if (video) setDuration(video.duration);
    }, []);

    const handleVideoEnded = useCallback(() => {
        if (autoplayRef.current) {
            const video = videoRef.current;
            if (video) {
                video.currentTime = 0;
                video.play().catch(() => {});
            }
            return;
        }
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
        <div className="vbp-overlay" onMouseMove={resetControlsTimer} onTouchStart={resetControlsTimer}>
            <div className="vbp-video-area" onClick={togglePlayPause}>
                <video
                    ref={videoRef}
                    src={resolvedSource}
                    onPlay={() => { setIsPlaying(true); resetControlsTimer(); }}
                    onPause={() => { setIsPlaying(false); setShowControls(true); }}
                    onEnded={handleVideoEnded}
                    onTimeUpdate={handleTimeUpdate}
                    onLoadedMetadata={handleLoadedMetadata}
                    playsInline
                    crossOrigin="anonymous"
                >
                    {hasCaptions && (
                        <track
                            kind="subtitles"
                            src={entry.captionsUrl}
                            srcLang="en"
                            label="English"
                            default
                        />
                    )}
                </video>

                {!isPlaying && (
                    <div className="vbp-big-play" aria-hidden>
                        <svg viewBox="0 0 48 48" width="48" height="48" fill="none">
                            <polygon points="16,10 38,24 16,38" fill="white" />
                        </svg>
                    </div>
                )}
            </div>

            {/* Top bar */}
            <div className={`vbp-top-bar ${showControls ? 'vbp-visible' : ''}`}>
                <button type="button" className="vbp-back-btn" onClick={(e) => { e.stopPropagation(); onBack(); }} aria-label="Back to chapters">
                    <svg width={18} height={18} viewBox="0 0 18 18" fill="none" aria-hidden>
                        <path d="M11.25 4.5L6.75 9L11.25 13.5" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
                    </svg>
                </button>
                <button type="button" className="vbp-chapters-btn" onClick={(e) => { e.stopPropagation(); onBack(); }} aria-label="Show chapters">
                    <svg viewBox="0 0 48 48" width="20" height="20" fill="none" aria-hidden>
                        <rect x="8" y="4" width="32" height="40" rx="4" stroke="currentColor" strokeWidth="3" fill="none" />
                        <path d="M20 17L30 24L20 31Z" fill="currentColor" />
                    </svg>
                </button>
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
                                    className={`vbp-chapter-dot${entry.chapters[activeChapterIndex]?.id === ch.id ? ' vbp-chapter-dot--active' : ''}`}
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
                        className={`vbp-ctrl-btn vbp-ctrl-btn--autoplay${autoplay ? ' vbp-ctrl-btn--active' : ''}`}
                        onClick={toggleAutoplay}
                        aria-label={autoplay ? 'Disable autoplay' : 'Enable autoplay'}
                        title="Autoplay"
                    >
                        <img src={arrowClockwiseSvg} alt="" width="20" height="20" draggable={false} aria-hidden />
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
                        aria-label={captionsOn ? 'Hide captions' : 'Show captions'}
                        title="Captions"
                        disabled={!hasCaptions}
                    >
                        <img src={closedCaptioningSvg} alt="" width="20" height="20" draggable={false} aria-hidden />
                    </button>
                </div>
            </div>
        </div>
    );
};

export default VideoBookPlayer;
