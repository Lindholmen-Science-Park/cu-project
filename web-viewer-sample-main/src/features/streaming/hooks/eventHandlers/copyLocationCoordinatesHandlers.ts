import type { EventStateSetters } from './types';

export function handleCopyLocationCoordinatesEvents(event: any, s: EventStateSetters): void {
    if (event.event_type === 'copyLocationCoordinatesPlaced') {
        const p = event.payload || {};
        s.setCopyLocationCoordinatesPlacementArmed?.(false);
        s.setCopyLocationCoordinatesProbe?.({
            x: Number(p.x) || 0,
            y: Number(p.y) || 0,
            z: Number(p.z) || 0,
            rotX: Number(p.rotX) || 0,
            rotY: Number(p.rotY) || 0,
            rotZ: Number(p.rotZ) || 0,
        });
        return;
    }

    if (event.event_type === 'copyLocationCoordinatesUpdate') {
        const p = event.payload || {};
        if (p.error) {
            s.setCopyLocationCoordinatesStatus?.({ status: 'error', message: String(p.error) });
            return;
        }
        s.setCopyLocationCoordinatesProbe?.({
            x: Number(p.x) || 0,
            y: Number(p.y) || 0,
            z: Number(p.z) || 0,
            rotX: Number(p.rotX) || 0,
            rotY: Number(p.rotY) || 0,
            rotZ: Number(p.rotZ) || 0,
        });
        return;
    }

    if (event.event_type === 'copyLocationCoordinatesWorldTransform') {
        const p = event.payload || {};
        const err = p.error != null ? String(p.error) : '';
        if (err) {
            s.setCopyLocationCoordinatesStatus?.({ status: 'error', message: err });
            return;
        }
        const json = typeof p.clipboardJson === 'string' ? p.clipboardJson : '';
        if (!json) {
            s.setCopyLocationCoordinatesStatus?.({ status: 'error', message: 'No location data from Kit' });
            return;
        }
        void (async () => {
            try {
                await navigator.clipboard.writeText(json);
                const kind = String(p.clipKind || '');
                const msg =
                    kind === 'full'
                        ? 'Copied location JSON (full diagnostic)'
                        : kind === 'transform'
                          ? 'Copied placement (transform; geo block included when available)'
                          : kind === 'geo'
                            ? 'Copied CRS placement (paste into manifest placement)'
                            : 'Copied location coordinates';
                s.setCopyLocationCoordinatesStatus?.({ status: 'ok', message: msg });
            } catch {
                s.setCopyLocationCoordinatesStatus?.({
                    status: 'error',
                    message: 'Clipboard failed — check browser permissions or HTTPS',
                });
            }
        })();
    }
}
