import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';

import type { CmsChapter } from '../../services/cmsRows';

type VideobookPlayerProps = {
  src: string;
  chapters: CmsChapter[];
};

function formatClock(seconds: number): string {
  if (!Number.isFinite(seconds) || seconds < 0) return '00:00';
  const m = Math.floor(seconds / 60);
  const s = Math.floor(seconds % 60);
  return `${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}`;
}

function activeChapterIndex(time: number, chapters: CmsChapter[]): number {
  let index = -1;
  for (let i = 0; i < chapters.length; i += 1) {
    if (time + 0.05 >= chapters[i].timestampSeconds) index = i;
  }
  return index;
}

export function VideobookPlayer({ src, chapters }: VideobookPlayerProps) {
  const { t } = useTranslation();
  const videoRef = useRef<HTMLVideoElement>(null);
  const seekRef = useRef<HTMLDivElement>(null);
  const [currentTime, setCurrentTime] = useState(0);
  const [duration, setDuration] = useState(0);
  const [playing, setPlaying] = useState(false);

  const sorted = useMemo(
    () => [...chapters].sort((a, b) => a.timestampSeconds - b.timestampSeconds),
    [chapters],
  );
  const activeIndex = activeChapterIndex(currentTime, sorted);
  const progress = duration > 0 ? Math.min(100, (currentTime / duration) * 100) : 0;

  const seekTo = useCallback((seconds: number, andPlay = true) => {
    const video = videoRef.current;
    if (!video || !Number.isFinite(seconds)) return;
    const next = Math.max(0, Math.min(seconds, Number.isFinite(video.duration) ? video.duration : seconds));
    video.currentTime = next;
    setCurrentTime(next);
    if (andPlay) void video.play().catch(() => undefined);
  }, []);

  const skipPrev = useCallback(() => {
    if (sorted.length === 0) {
      seekTo(Math.max(0, currentTime - 10), playing);
      return;
    }
    if (activeIndex <= 0) {
      seekTo(0);
      return;
    }
    seekTo(sorted[activeIndex - 1].timestampSeconds);
  }, [sorted, activeIndex, currentTime, playing, seekTo]);

  const skipNext = useCallback(() => {
    if (sorted.length === 0) {
      seekTo(currentTime + 10, playing);
      return;
    }
    if (activeIndex < 0) {
      seekTo(sorted[0].timestampSeconds);
      return;
    }
    const next = Math.min(sorted.length - 1, activeIndex + 1);
    seekTo(sorted[next].timestampSeconds);
  }, [sorted, activeIndex, currentTime, playing, seekTo]);

  const togglePlay = useCallback(() => {
    const video = videoRef.current;
    if (!video) return;
    if (video.paused) void video.play().catch(() => undefined);
    else video.pause();
  }, []);

  const seekFromClientX = useCallback(
    (clientX: number) => {
      const bar = seekRef.current;
      const video = videoRef.current;
      if (!bar || !video || !Number.isFinite(video.duration) || video.duration <= 0) return;
      const rect = bar.getBoundingClientRect();
      const ratio = Math.max(0, Math.min(1, (clientX - rect.left) / rect.width));
      seekTo(ratio * video.duration, !video.paused);
    },
    [seekTo],
  );

  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'ArrowLeft') {
        event.preventDefault();
        skipPrev();
      } else if (event.key === 'ArrowRight') {
        event.preventDefault();
        skipNext();
      } else if (event.key === ' ' || event.key === 'k') {
        event.preventDefault();
        togglePlay();
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [skipPrev, skipNext, togglePlay]);

  return (
    <div className="vbook-player">
      <video
        ref={videoRef}
        className="vbook-player__video"
        src={src}
        playsInline
        onTimeUpdate={(event) => setCurrentTime(event.currentTarget.currentTime)}
        onLoadedMetadata={(event) => setDuration(event.currentTarget.duration || 0)}
        onPlay={() => setPlaying(true)}
        onPause={() => setPlaying(false)}
      />

      <div className="vbook-player__chrome">
        <div
          ref={seekRef}
          className="vbook-seek"
          role="slider"
          tabIndex={0}
          aria-label={t('videobook.seek')}
          aria-valuemin={0}
          aria-valuemax={Math.floor(duration)}
          aria-valuenow={Math.floor(currentTime)}
          aria-valuetext={t('videobook.seekPosition', {
            current: formatClock(currentTime),
            total: formatClock(duration),
          })}
          onPointerDown={(event) => {
            seekFromClientX(event.clientX);
          }}
          onKeyDown={(event) => {
            if (event.key === 'ArrowLeft' || event.key === 'ArrowRight') return;
            if (event.key === 'Home') {
              event.preventDefault();
              seekTo(0, playing);
            } else if (event.key === 'End') {
              event.preventDefault();
              seekTo(duration, playing);
            }
          }}
        >
          <div className="vbook-seek__track" />
          <div className="vbook-seek__fill" style={{ width: `${progress}%` }} />
          <div className="vbook-seek__thumb" style={{ left: `${progress}%` }} />
          {duration > 0
            ? sorted.map((chapter, index) => (
                <button
                  key={chapter.id}
                  type="button"
                  className={`vbook-seek__dot${index === activeIndex ? ' vbook-seek__dot--active' : ''}`}
                  style={{ left: `${(chapter.timestampSeconds / duration) * 100}%` }}
                  aria-label={chapter.label}
                  onClick={(event) => {
                    event.stopPropagation();
                    seekTo(chapter.timestampSeconds);
                  }}
                />
              ))
            : null}
        </div>

        <div className="vbook-player__times">
          <span>{formatClock(currentTime)}</span>
          <span>{formatClock(duration)}</span>
        </div>

        <div className="vbook-player__transport">
          <button type="button" className="text-button text-button--on-dark" onClick={skipPrev} aria-label={t('videobook.previousChapter')}>
            {t('videobook.previous')}
          </button>
          <button type="button" className="text-button text-button--on-dark" onClick={togglePlay}>
            {playing ? t('videobook.pause') : t('videobook.play')}
          </button>
          <button type="button" className="text-button text-button--on-dark" onClick={skipNext} aria-label={t('videobook.nextChapter')}>
            {t('videobook.next')}
          </button>
        </div>

        {sorted.length > 0 ? (
          <div className="vbook-chapters" role="group" aria-label={t('videobook.chaptersLabel')}>
            {sorted.map((chapter, index) => (
              <button
                key={chapter.id}
                type="button"
                className={`vbook-chapter${index === activeIndex ? ' vbook-chapter--active' : ''}`}
                aria-current={index === activeIndex ? 'true' : undefined}
                onClick={() => seekTo(chapter.timestampSeconds)}
              >
                {chapter.label}
              </button>
            ))}
          </div>
        ) : null}
      </div>
    </div>
  );
}
