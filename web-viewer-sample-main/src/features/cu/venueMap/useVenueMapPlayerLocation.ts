import { useEffect, useState } from 'react';
import {
    getLastPlayerPoseSnapshot,
    type PlayerPoseSnapshot,
} from '../bookmarks/lastPlayerPose';

function snapshotNearEqual(a: PlayerPoseSnapshot, b: PlayerPoseSnapshot): boolean {
    const posEps = 0.05;
    const fwdEps = 0.02;
    return (
        Math.abs(a.pos.x - b.pos.x) < posEps &&
        Math.abs(a.pos.z - b.pos.z) < posEps &&
        Math.abs(a.forward.x - b.forward.x) < fwdEps &&
        Math.abs(a.forward.z - b.forward.z) < fwdEps
    );
}

/** Live player XZ + forward from Kit ``playerPose`` while the venue map is open. */
export function useVenueMapPlayerLocation(enabled: boolean): PlayerPoseSnapshot | null {
    const [pose, setPose] = useState<PlayerPoseSnapshot | null>(() =>
        enabled ? getLastPlayerPoseSnapshot() ?? null : null,
    );

    useEffect(() => {
        if (!enabled) {
            setPose(null);
            return;
        }

        let frame = 0;
        let last = getLastPlayerPoseSnapshot() ?? null;
        setPose(last);

        const tick = () => {
            const next = getLastPlayerPoseSnapshot() ?? null;
            if (!next) {
                if (last !== null) {
                    last = null;
                    setPose(null);
                }
            } else if (!last || !snapshotNearEqual(next, last)) {
                last = next;
                setPose(next);
            }
            frame = requestAnimationFrame(tick);
        };

        frame = requestAnimationFrame(tick);
        return () => cancelAnimationFrame(frame);
    }, [enabled]);

    return pose;
}
