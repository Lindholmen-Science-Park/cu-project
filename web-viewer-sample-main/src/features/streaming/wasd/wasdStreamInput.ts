/**
 * Dev WASD / fly on the stream: keep keyboard focus on `#remote-video`.
 *
 * Kit `carb.input` only sees keys while the video has focus. Look in WASD is the
 * same hold-and-drag gesture as point-and-click.
 */
import { useEffect } from 'react';

export function useWasdStreamInput(streamReady: boolean, wasd: boolean, flyKeys: boolean): void {
    useEffect(() => {
        if (!streamReady || (!wasd && !flyKeys)) return;
        const video = document.getElementById('remote-video') as HTMLVideoElement | null;
        if (!video) return;

        video.tabIndex = 0;
        video.focus();
        const refocus = (e: FocusEvent) => {
            // Tab/Shift+Tab sets relatedTarget to the next focusable — never steal focus back to the stream.
            if (e.relatedTarget) return;
            requestAnimationFrame(() => video.focus());
        };
        video.addEventListener('blur', refocus);
        return () => video.removeEventListener('blur', refocus);
    }, [streamReady, wasd, flyKeys]);
}
