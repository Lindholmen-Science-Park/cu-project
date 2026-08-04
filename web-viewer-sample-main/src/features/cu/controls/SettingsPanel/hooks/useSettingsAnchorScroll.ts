import { useCallback, useEffect, useRef, useState, type KeyboardEvent } from 'react';
import type { SettingsAnchor } from '../types';

const ANCHOR_ORDER: SettingsAnchor[] = ['general', 'world3d'];

export function useSettingsAnchorScroll() {
    const [activeAnchor, setActiveAnchor] = useState<SettingsAnchor>('general');
    const scrollRef = useRef<HTMLDivElement>(null);
    const generalSectionRef = useRef<HTMLElement>(null);
    const world3dSectionRef = useRef<HTMLElement>(null);
    const generalPillRef = useRef<HTMLButtonElement>(null);
    const world3dPillRef = useRef<HTMLButtonElement>(null);
    const scrollLockRef = useRef(false);

    const scrollToAnchor = useCallback((anchor: SettingsAnchor) => {
        const target = anchor === 'general' ? generalSectionRef.current : world3dSectionRef.current;
        if (!target) return;
        scrollLockRef.current = true;
        setActiveAnchor(anchor);
        target.scrollIntoView({ behavior: 'smooth', block: 'start' });
        window.setTimeout(() => {
            scrollLockRef.current = false;
        }, 500);
    }, []);

    useEffect(() => {
        const scroller = scrollRef.current;
        const world3d = world3dSectionRef.current;
        if (!scroller || !world3d) return;

        const syncActiveFromScroll = () => {
            if (scrollLockRef.current) return;
            const rootRect = scroller.getBoundingClientRect();
            const mid = rootRect.top + rootRect.height * 0.35;
            const worldTop = world3d.getBoundingClientRect().top;
            setActiveAnchor(worldTop <= mid ? 'world3d' : 'general');
        };

        scroller.addEventListener('scroll', syncActiveFromScroll, { passive: true });
        syncActiveFromScroll();
        return () => scroller.removeEventListener('scroll', syncActiveFromScroll);
    }, []);

    const onSettingsAnchorNavKeyDown = useCallback(
        (e: KeyboardEvent<HTMLElement>) => {
            const idx = ANCHOR_ORDER.indexOf(activeAnchor);
            if (idx < 0) return;

            let next: SettingsAnchor | null = null;
            if (e.key === 'ArrowRight') next = ANCHOR_ORDER[(idx + 1) % ANCHOR_ORDER.length];
            else if (e.key === 'ArrowLeft') next = ANCHOR_ORDER[(idx - 1 + ANCHOR_ORDER.length) % ANCHOR_ORDER.length];
            else if (e.key === 'Home') next = ANCHOR_ORDER[0];
            else if (e.key === 'End') next = ANCHOR_ORDER[ANCHOR_ORDER.length - 1];
            else return;

            e.preventDefault();
            scrollToAnchor(next);
            (next === 'general' ? generalPillRef : world3dPillRef).current?.focus({ preventScroll: true });
        },
        [activeAnchor, scrollToAnchor],
    );

    return {
        activeAnchor,
        scrollRef,
        generalSectionRef,
        world3dSectionRef,
        generalPillRef,
        world3dPillRef,
        scrollToAnchor,
        onSettingsAnchorNavKeyDown,
    };
}
