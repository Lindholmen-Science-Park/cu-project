import { useState, useEffect, useRef, useCallback } from 'react';

const EXPLORE_PRESSED_FLASH_MS = 220;

export function useExplorePressedFlash() {
    const [explorePressedFlash, setExplorePressedFlash] = useState(false);
    const explorePressedFlashTimerRef = useRef<number | null>(null);

    useEffect(() => {
        return () => {
            if (explorePressedFlashTimerRef.current != null) {
                window.clearTimeout(explorePressedFlashTimerRef.current);
            }
        };
    }, []);

    const flashExplorePressed = useCallback(() => {
        if (explorePressedFlashTimerRef.current != null) {
            window.clearTimeout(explorePressedFlashTimerRef.current);
        }
        setExplorePressedFlash(true);
        explorePressedFlashTimerRef.current = window.setTimeout(() => {
            setExplorePressedFlash(false);
            explorePressedFlashTimerRef.current = null;
        }, EXPLORE_PRESSED_FLASH_MS);
    }, []);

    return { explorePressedFlash, flashExplorePressed };
}
