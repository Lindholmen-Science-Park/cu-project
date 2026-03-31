import React, { useState, useRef, useCallback } from 'react';
import { SettingsLanguageId } from '../cu/types';
import { SETTINGS_LANGUAGES } from '../cu/constants';
import LanguageDropdown from '../cu/components/LanguageDropdown';
import aLetterSvg from '../cu/figma-export-icons/a_letter.svg';
import './OnboardingOverlay.css';

const chatBgModules: Record<string, string> = {};
const rawChatBgModules = import.meta.glob(
    '../ui/avatarChat/backgrounds/*.{png,jpg,webp,svg}',
    { eager: true, import: 'default' },
);
for (const [path, url] of Object.entries(rawChatBgModules)) {
    const filename = path.split('/').pop();
    if (filename) chatBgModules[filename] = url as string;
}

const SLIDE_COUNT = 3;
const SWIPE_THRESHOLD = 50;

interface OnboardingOverlayProps {
    onDone: () => void;
}

const OnboardingOverlay: React.FC<OnboardingOverlayProps> = ({ onDone }) => {
    const [slide, setSlide] = useState(0);
    const [language, setLanguage] = useState<SettingsLanguageId>('english');
    const [dragOffset, setDragOffset] = useState(0);
    const [dragging, setDragging] = useState(false);
    const dragStartX = useRef(0);
    const dragStartSlide = useRef(0);

    const avatarUrl = chatBgModules['red.svg'];

    const handleLanguageChange = useCallback((id: SettingsLanguageId) => {
        setLanguage(id);
        const apiCode = SETTINGS_LANGUAGES.find((o) => o.id === id)?.code?.toLowerCase();
        if (apiCode) {
            const fn = (window as any).sendCustomMessage;
            if (fn) fn('ai.agent.setLanguage', { language: apiCode });
        }
    }, []);

    const handleDone = useCallback(() => {
        onDone();
    }, [onDone]);

    const goTo = useCallback((idx: number) => {
        setSlide(Math.max(0, Math.min(SLIDE_COUNT - 1, idx)));
    }, []);

    const onPointerDown = useCallback((e: React.PointerEvent) => {
        if ((e.target as HTMLElement).closest('.onboarding-language-wrap')) return;
        if ((e.target as HTMLElement).closest('button')) return;
        dragStartX.current = e.clientX;
        dragStartSlide.current = slide;
        setDragging(true);
        (e.currentTarget as HTMLElement).setPointerCapture(e.pointerId);
    }, [slide]);

    const onPointerMove = useCallback((e: React.PointerEvent) => {
        if (!dragging) return;
        const dx = e.clientX - dragStartX.current;
        setDragOffset(dx);
    }, [dragging]);

    const onPointerUp = useCallback(() => {
        if (!dragging) return;
        setDragging(false);
        if (Math.abs(dragOffset) > SWIPE_THRESHOLD) {
            const dir = dragOffset < 0 ? 1 : -1;
            goTo(dragStartSlide.current + dir);
        }
        setDragOffset(0);
    }, [dragging, dragOffset, goTo]);

    const slidePct = 100 / SLIDE_COUNT;
    const trackPct = -(slide * slidePct);
    const dragPx = dragging ? dragOffset : 0;
    const trackTransform = dragPx
        ? `translateX(calc(${trackPct}% + ${dragPx}px))`
        : `translateX(${trackPct}%)`;

    return (
        <div className="onboarding-overlay" aria-label="Welcome onboarding">
            <div
                className={`onboarding-track${dragging ? ' onboarding-track--dragging' : ''}`}
                style={{ transform: trackTransform }}
                onPointerDown={onPointerDown}
                onPointerMove={onPointerMove}
                onPointerUp={onPointerUp}
                onPointerCancel={onPointerUp}
            >
                {/* Slide 1: Welcome */}
                <div className="onboarding-slide">
                    {avatarUrl && (
                        <div className="onboarding-avatar-bg" aria-hidden="true">
                            <img className="onboarding-avatar-img" src={avatarUrl} alt="" draggable={false} />
                        </div>
                    )}
                    <div className="onboarding-panel">
                        <div className="onboarding-panel-content">
                            <h2 className="onboarding-heading">
                                Welcome to AccessCity{'\n'}Gothenburg!
                            </h2>
                            <p className="onboarding-body">
                                Explore the city digitally. Walk around, speak with virtual citizens,
                                and get the guidance you need for a smooth real-world visit.
                            </p>
                        </div>
                        <Dots current={slide} onDotClick={goTo} />
                    </div>
                </div>

                {/* Slide 2: Language */}
                <div className="onboarding-slide">
                    {avatarUrl && (
                        <div className="onboarding-avatar-bg" aria-hidden="true">
                            <img className="onboarding-avatar-img" src={avatarUrl} alt="" draggable={false} />
                        </div>
                    )}
                    <div className="onboarding-panel">
                        <div className="onboarding-panel-content">
                            <h2 className="onboarding-heading">Select your language</h2>
                            <div className="onboarding-language-wrap">
                                <LanguageDropdown
                                    value={language}
                                    onChange={handleLanguageChange}
                                />
                            </div>
                        </div>
                        <Dots current={slide} onDotClick={goTo} />
                    </div>
                </div>

                {/* Slide 3: Start exploring */}
                <div className="onboarding-slide">
                    {avatarUrl && (
                        <div className="onboarding-avatar-bg" aria-hidden="true">
                            <img className="onboarding-avatar-img" src={avatarUrl} alt="" draggable={false} />
                        </div>
                    )}
                    <div className="onboarding-panel">
                        <div className="onboarding-panel-content">
                            <h2 className="onboarding-heading">You're all set!</h2>
                            <button
                                type="button"
                                className="onboarding-cta"
                                onClick={handleDone}
                            >
                                <img className="onboarding-cta-logo" src={aLetterSvg} alt="" aria-hidden="true" draggable={false} />
                                <span className="onboarding-cta-label">Start exploring</span>
                            </button>
                        </div>
                        <Dots current={slide} onDotClick={goTo} />
                    </div>
                </div>
            </div>
        </div>
    );
};

const Dots: React.FC<{ current: number; onDotClick: (idx: number) => void }> = ({
    current,
    onDotClick,
}) => (
    <div className="onboarding-dots" role="tablist" aria-label="Onboarding slides">
        {Array.from({ length: SLIDE_COUNT }, (_, i) => (
            <button
                key={i}
                type="button"
                role="tab"
                aria-selected={current === i}
                aria-label={`Slide ${i + 1}`}
                className={`onboarding-dot${current === i ? ' onboarding-dot--active' : ''}`}
                onClick={(e) => {
                    e.stopPropagation();
                    onDotClick(i);
                }}
            />
        ))}
    </div>
);

export default OnboardingOverlay;
