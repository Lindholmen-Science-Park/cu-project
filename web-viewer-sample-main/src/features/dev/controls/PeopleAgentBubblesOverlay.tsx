import React, { useEffect, useMemo, useRef, useState } from 'react';
import { useAppUI, useControl } from '../../streaming/contexts';
import { computeVideoContentRect, type ContentRect } from '../../streaming/overlays/overlayUtils';
import { useSmoothedOverlayPosition } from '../../streaming/overlays/useSmoothedOverlayPosition';
import './PeopleAgentBubblesOverlay.css';

export type PeopleAgentBubbleItem = {
    id: string;
    speaker?: string;
    listener?: string;
    text: string;
    screen: { x: number; y: number } | null;
    inView?: boolean;
};

export type PeopleAgentBubblesUpdate = {
    timestampMs: number;
    viewport: { width: number; height: number } | null;
    items: PeopleAgentBubbleItem[];
};

const PeopleAgentBubble: React.FC<{
    bubble: PeopleAgentBubbleItem;
    x: number;
    y: number;
}> = ({ bubble, x, y }) => {
    const pos = useSmoothedOverlayPosition(x, y);
    const to = bubble.listener && bubble.listener !== 'User' ? ` to ${bubble.listener}` : '';
    return (
        <div
            className="people-agent-bubble"
            style={{ left: pos.x, top: pos.y }}
            role="status"
        >
            <p className="people-agent-bubble__meta">{bubble.speaker || bubble.id}{to}</p>
            <p className="people-agent-bubble__text">{bubble.text}</p>
        </div>
    );
};

const PeopleAgentBubblesOverlay: React.FC = () => {
    const appUI = useAppUI();
    const ctrl = useControl();
    const rootRef = useRef<HTMLDivElement | null>(null);
    const [contentRect, setContentRect] = useState<ContentRect | null>(null);
    const update = ctrl.peopleAgentsBubbles;

    useEffect(() => {
        const video = document.getElementById('remote-video') as HTMLVideoElement | null;
        if (!video) return;
        const sync = () => {
            try {
                setContentRect(computeVideoContentRect(video));
            } catch {
                /* ignore */
            }
        };
        sync();
        video.addEventListener('resize', sync);
        window.addEventListener('resize', sync);
        return () => {
            video.removeEventListener('resize', sync);
            window.removeEventListener('resize', sync);
        };
    }, [update?.timestampMs]);

    const cards = useMemo(() => {
        const viewport = update?.viewport;
        if (!update || !viewport || !contentRect || viewport.width <= 0 || viewport.height <= 0) {
            return [];
        }
        const rootRect = rootRef.current?.getBoundingClientRect() ?? { left: 0, top: 0 };
        return update.items
            .filter((item) => item.inView !== false && item.screen)
            .map((item) => {
                const scr = item.screen as { x: number; y: number };
                return {
                    ...item,
                    x: contentRect.left + (scr.x / viewport.width) * contentRect.width - rootRect.left,
                    y: contentRect.top + (scr.y / viewport.height) * contentRect.height - rootRect.top,
                };
            });
    }, [update, contentRect]);

    if (appUI.isViewer) return null;
    if (!ctrl.peopleAgentsActive || ctrl.peopleAgentsSimulate || !update?.viewport || cards.length === 0) {
        return null;
    }

    return (
        <div ref={rootRef} className="people-agent-bubbles" aria-live="polite">
            {cards.map((card) => (
                <PeopleAgentBubble key={card.id} bubble={card} x={card.x} y={card.y} />
            ))}
        </div>
    );
};

export default PeopleAgentBubblesOverlay;
