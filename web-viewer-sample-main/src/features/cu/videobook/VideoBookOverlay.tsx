import React, { useCallback, useMemo } from 'react';
import videobookData from './videobook-data.json';
import PanelCloseButton from '../controls/PanelCloseButton';
import { useControl } from '../../streaming/contexts';
import './VideoBookOverlay.css';

export interface VideoBookEntry {
    id: string;
    iconId: string;
    title: string;
    subtitle: string;
    videoUrl: string;
    chapters: Array<{ id: string; label: string; timestampSeconds: number }>;
}

function PlayIcon() {
    return (
        <svg className="vbook-hero-icon" viewBox="0 0 48 48" fill="none" xmlns="http://www.w3.org/2000/svg" aria-hidden>
            <rect x="8" y="4" width="32" height="40" rx="4" stroke="currentColor" strokeWidth="2.5" fill="none" />
            <path d="M20 17L30 24L20 31Z" fill="currentColor" />
        </svg>
    );
}

function SettingsIcon() {
    return (
        <svg className="vbook-action-icon" width="20" height="20" viewBox="0 0 20 20" fill="none" xmlns="http://www.w3.org/2000/svg" aria-hidden>
            <circle cx="10" cy="10" r="3" stroke="currentColor" strokeWidth="1.6" fill="none" />
            <path d="M10 1.5V4M10 16V18.5M1.5 10H4M16 10H18.5M3.4 3.4L5.2 5.2M14.8 14.8L16.6 16.6M16.6 3.4L14.8 5.2M5.2 14.8L3.4 16.6" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" />
        </svg>
    );
}

function AutoplayIcon() {
    return (
        <svg className="vbook-action-icon" width="20" height="20" viewBox="0 0 20 20" fill="none" xmlns="http://www.w3.org/2000/svg" aria-hidden>
            <circle cx="10" cy="10" r="8" stroke="currentColor" strokeWidth="1.6" fill="none" />
            <path d="M8 6.5L14 10L8 13.5Z" fill="currentColor" />
        </svg>
    );
}

const VideoBookOverlayInner: React.FC = () => {
    const ctrl = useControl();
    const iconId = ctrl.videobookIconId!;
    const dismiss = useCallback(() => {
        ctrl.setVideobookOpen(false);
        ctrl.setVideobookIconId(null);
    }, [ctrl]);

    const entry: VideoBookEntry | null = useMemo(() => {
        const match = (videobookData as { videobooks: VideoBookEntry[] }).videobooks.find(
            (v) => v.iconId === iconId,
        );
        return match ?? null;
    }, [iconId]);

    if (!entry) return null;

    return (
        <div className="vbook-overlay" role="dialog" aria-modal="true" aria-label={entry.title}>
            <div className="vbook-backdrop" onClick={dismiss} />

            <button
                type="button"
                className="vbook-back-btn"
                onClick={dismiss}
                aria-label="Back"
                title="Back"
            >
                <svg width={18} height={18} viewBox="0 0 18 18" fill="none" xmlns="http://www.w3.org/2000/svg" aria-hidden>
                    <path d="M11.25 4.5L6.75 9L11.25 13.5" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
                </svg>
            </button>

            <PanelCloseButton
                className="vbook-close-btn"
                onClick={dismiss}
            />

            <div className="vbook-content" onClick={(e) => e.stopPropagation()}>
                <div className="vbook-hero">
                    <PlayIcon />
                </div>

                <h1 className="vbook-title">{entry.title}</h1>
                <p className="vbook-subtitle">{entry.subtitle}</p>

                <div className="vbook-chapters" role="group" aria-label="Chapters">
                    {entry.chapters.map((ch) => (
                        <button
                            key={ch.id}
                            type="button"
                            className="vbook-chapter-btn"
                            onClick={() => {
                                /* chapter click — will dispatch playback in future */
                            }}
                        >
                            {ch.label}
                        </button>
                    ))}
                </div>

                <div className="vbook-bottom-actions">
                    <button type="button" className="vbook-action-btn" onClick={() => {}}>
                        <AutoplayIcon />
                        <span>Autoplay</span>
                    </button>
                    <button type="button" className="vbook-action-btn" onClick={() => {}}>
                        <SettingsIcon />
                        <span>Settings</span>
                    </button>
                </div>
            </div>
        </div>
    );
};

const VideoBookOverlay: React.FC = () => {
    const ctrl = useControl();
    if (!ctrl.videobookOpen || !ctrl.videobookIconId) return null;
    return <VideoBookOverlayInner />;
};

export default VideoBookOverlay;
