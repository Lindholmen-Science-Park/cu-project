import React, { useState, useRef, useCallback } from 'react';
import { SettingsLanguageId } from '../../types';
import { SETTINGS_LANGUAGES } from '../../constants';
import LanguageDropdown from '../../controls/LanguageDropdown';
import aLetterSvg from '../../figma-export-icons/a_letter.svg';
import { useTranslation } from 'react-i18next';
import { sendMessage } from '../../../streaming/messaging';
import { useAppUI } from '../../../streaming/contexts';
import './OnboardingOverlay.css';

import screen1Url from '../../../streaming/overlays/avatarChat/backgrounds/screen1.png';
import screen2Url from '../../../streaming/overlays/avatarChat/backgrounds/screen2.png';
import screen3Url from '../../../streaming/overlays/avatarChat/backgrounds/screen3.png';

const SLIDE_AVATARS: { src: string; mirrored?: boolean }[] = [
    { src: screen1Url },
    { src: screen2Url },
    { src: screen3Url, mirrored: true },
];

const SLIDE_COUNT = 3;
const SWIPE_THRESHOLD = 50;

const OnboardingOverlay: React.FC = () => {
    const appUI = useAppUI();
    const onDone = appUI.handleOnboardingDone;
    const { t, i18n } = useTranslation();
    const [slide, setSlide] = useState(0);
    const [language, setLanguage] = useState<SettingsLanguageId>(
        () => SETTINGS_LANGUAGES.find((o) => o.i18nCode === i18n.language)?.id ?? 'english',
    );
    const [dragOffset, setDragOffset] = useState(0);
    const [dragging, setDragging] = useState(false);
    const dragStartX = useRef(0);
    const dragStartSlide = useRef(0);

    const handleLanguageChange = useCallback((id: SettingsLanguageId) => {
        setLanguage(id);
        const lang = SETTINGS_LANGUAGES.find((o) => o.id === id);
        const AI_SUPPORTED_LANGS = ['en', 'sv'];
        const aiLang = lang?.i18nCode && AI_SUPPORTED_LANGS.includes(lang.i18nCode) ? lang.code.toLowerCase() : 'en';
        sendMessage('ai.agent.setLanguage', { language: aiLang });
        if (lang?.i18nCode) i18n.changeLanguage(lang.i18nCode);
    }, [i18n]);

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
        <div className="onboarding-overlay" aria-label={t('onboarding.ariaLabel')}>
            <div
                className={`onboarding-track${dragging ? ' onboarding-track--dragging' : ''}`}
                style={{ transform: trackTransform }}
                onPointerDown={onPointerDown}
                onPointerMove={onPointerMove}
                onPointerUp={onPointerUp}
                onPointerCancel={onPointerUp}
            >
                {/* Slide 1: Language */}
                <div className="onboarding-slide">
                    <div className="onboarding-avatar-bg" aria-hidden="true">
                        <img className="onboarding-avatar-img" src={SLIDE_AVATARS[0].src} alt="" draggable={false} />
                    </div>
                    <div className="onboarding-panel">
                        <div className="onboarding-panel-content">
                            <h2 className="onboarding-heading">{t('onboarding.selectLanguage')}</h2>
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

                {/* Slide 2: Welcome */}
                <div className="onboarding-slide">
                    <div className="onboarding-avatar-bg" aria-hidden="true">
                        <img className="onboarding-avatar-img" src={SLIDE_AVATARS[1].src} alt="" draggable={false} />
                    </div>
                    <div className="onboarding-panel">
                        <div className="onboarding-panel-content">
                            <h2 className="onboarding-heading">
                                {t('onboarding.welcomeHeading')}
                            </h2>
                            <p className="onboarding-body">
                                {t('onboarding.welcomeBody')}
                            </p>
                        </div>
                        <Dots current={slide} onDotClick={goTo} />
                    </div>
                </div>

                {/* Slide 3: Start exploring */}
                <div className="onboarding-slide">
                    <div className="onboarding-avatar-bg" aria-hidden="true">
                        <img className="onboarding-avatar-img onboarding-avatar-img--mirrored" src={SLIDE_AVATARS[2].src} alt="" draggable={false} />
                    </div>
                    <div className="onboarding-panel">
                        <div className="onboarding-panel-content">
                            <h2 className="onboarding-heading">{t('onboarding.allSet')}</h2>
                            <button
                                type="button"
                                className="onboarding-cta"
                                onClick={handleDone}
                            >
                                <img className="onboarding-cta-logo" src={aLetterSvg} alt="" aria-hidden="true" draggable={false} />
                                <span className="onboarding-cta-label">{t('onboarding.startExploring')}</span>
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
}) => {
    const { t } = useTranslation();
    return (
        <div className="onboarding-dots" role="tablist" aria-label={t('onboarding.slidesAriaLabel')}>
            {Array.from({ length: SLIDE_COUNT }, (_, i) => (
                <button
                    key={i}
                    type="button"
                    role="tab"
                    aria-selected={current === i}
                    aria-label={t('onboarding.slide', { number: i + 1 })}
                    className={`onboarding-dot${current === i ? ' onboarding-dot--active' : ''}`}
                    onClick={(e) => {
                        e.stopPropagation();
                        onDotClick(i);
                    }}
                />
            ))}
        </div>
    );
};

export default OnboardingOverlay;
