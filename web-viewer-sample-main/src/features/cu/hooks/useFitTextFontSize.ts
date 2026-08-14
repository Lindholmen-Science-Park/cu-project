import { useCallback, useLayoutEffect, useState } from 'react';

type FitTextFontSizeOptions = {
    maxFontSizePx?: number;
    minFontSizePx?: number;
    maxLines?: number;
};

const FIT_EPSILON_PX = 1;

function getAvailableLabelHeight(node: HTMLSpanElement): number | null {
    const button = node.closest('.cu-view-toggle-btn');
    if (!(button instanceof HTMLElement)) return null;

    const buttonStyles = getComputedStyle(button);
    const padTop = parseFloat(buttonStyles.paddingTop) || 0;
    const padBottom = parseFloat(buttonStyles.paddingBottom) || 0;
    const gap = parseFloat(buttonStyles.rowGap) || parseFloat(buttonStyles.gap) || 0;

    const icon = button.querySelector(
        '.cu-view-toggle-icon--overview, .cu-view-toggle-icon--explore, .cu-view-toggle-icon',
    );
    const iconHeight = icon instanceof HTMLElement ? icon.getBoundingClientRect().height : 24;

    return button.clientHeight - padTop - padBottom - iconHeight - gap;
}

/** Shrink font size so text fits its container width and line count (layout box unchanged). */
export function useFitTextFontSize(text: string, options: FitTextFontSizeOptions = {}) {
    const { maxFontSizePx = 9, minFontSizePx = 5, maxLines = 2 } = options;
    const [node, setNode] = useState<HTMLSpanElement | null>(null);
    const [fontSizePx, setFontSizePx] = useState(maxFontSizePx);

    const ref = useCallback((el: HTMLSpanElement | null) => {
        setNode(el);
    }, []);

    useLayoutEffect(() => {
        if (!node) return;

        let size = maxFontSizePx;

        while (size >= minFontSizePx) {
            node.style.fontSize = `${size}px`;
            const lineHeight = parseFloat(getComputedStyle(node).lineHeight) || size;
            const lineCap = lineHeight * maxLines;
            const availableHeight = getAvailableLabelHeight(node);
            const maxHeight =
                availableHeight != null ? Math.min(lineCap, availableHeight) : lineCap;
            node.style.maxHeight = `${maxHeight}px`;

            const fitsWidth = node.scrollWidth <= node.clientWidth + FIT_EPSILON_PX;
            const fitsHeight = node.scrollHeight <= maxHeight + FIT_EPSILON_PX;

            if (fitsWidth && fitsHeight) break;
            size -= 0.25;
        }

        setFontSizePx(size);
    }, [text, node, maxFontSizePx, minFontSizePx, maxLines]);

    return { ref, fontSizePx };
}
