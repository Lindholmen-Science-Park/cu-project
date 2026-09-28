import React, { useState, useCallback, useEffect, useRef, useMemo } from 'react';
import { sendMessage, FIXED_CAMERAS, isEditableFixedCameraId, isPlacedCameraId } from '../../../streaming/messaging';
import { useEnvironment, useControl, useAppUI } from '../../../streaming/contexts';
import { LENS_PRESETS, ZOOM_STEP } from './types';

type NudgeDirection = 'up' | 'down' | 'left' | 'right';
type RotateNudge = 'yawLeft' | 'yawRight' | 'pitchUp' | 'pitchDown';

const ROTATE_NUDGE_DEG = 2;

const fmtScene = (v: number) => (Number.isFinite(v) ? v.toFixed(1) : '—');
const fmtGeo = (v: number | undefined) => (v != null && Number.isFinite(v) ? v.toFixed(6) : '—');
const fmtDeg = (v: number | undefined) => (v != null && Number.isFinite(v) ? v.toFixed(1) : '—');

interface Props {
    fixedCameras?: { id: string; label: string }[];
}

const FixedCameraBar: React.FC<Props> = ({ fixedCameras: fixedCamerasProp }) => {
    const env = useEnvironment();
    const ctrl = useControl();
    const appUI = useAppUI();
    const viewportCaptureStatus = appUI.viewportCaptureStatus;
    const computedFixedCameras = useMemo(() => [...FIXED_CAMERAS, ...env.placedCameras], [env.placedCameras]);
    const fixedCameras = fixedCamerasProp ?? computedFixedCameras;

    const activeFixedCamera = env.activeFixedCamera;
    const placedCameras = env.placedCameras ?? [];
    const placedCameraPosition = env.placedCameraPosition;
    const onRemovePlacedCamera = env.handleRemovePlacedCamera;
    const cameraAreaCubesVisible = env.cameraAreaCubesVisible;
    const onCameraAreaCubesToggle = env.handleCameraAreaCubesToggle;

    const onFixedCameraChange = useCallback(
        (cameraId: string | null) => env.handleFixedCameraChange(cameraId, ctrl.controlMode),
        [env.handleFixedCameraChange, ctrl.controlMode],
    );

    const isPlacedCamera = isPlacedCameraId(activeFixedCamera);
    const isEditableFixedCamera = isEditableFixedCameraId(activeFixedCamera);
    const [capturePopupOpen, setCapturePopupOpen] = useState(false);
    const [adjustPanelOpen, setAdjustPanelOpen] = useState(false);
    const [coordsOpen, setCoordsOpen] = useState(false);
    const [currentFocalLength, setCurrentFocalLength] = useState(12);
    const prevCameraRef = useRef(activeFixedCamera);

    useEffect(() => {
        if (activeFixedCamera !== prevCameraRef.current) {
            prevCameraRef.current = activeFixedCamera;
            if (activeFixedCamera && isPlacedCameraId(activeFixedCamera)) {
                setCurrentFocalLength(12);
            }
            setAdjustPanelOpen(false);
            setCoordsOpen(false);
        }
    }, [activeFixedCamera]);

    useEffect(() => {
        if (!isEditableFixedCameraId(activeFixedCamera)) return;
        sendMessage('placedCameraPositionRequest', { cameraId: activeFixedCamera });
    }, [activeFixedCamera]);

    const handleNudge = useCallback((direction: NudgeDirection) => {
        if (!activeFixedCamera) return;
        sendMessage('placedCameraNudge', { cameraId: activeFixedCamera, direction });
    }, [activeFixedCamera]);

    const positionForActive =
        placedCameraPosition?.cameraId === activeFixedCamera ? placedCameraPosition : null;

    useEffect(() => {
        if (positionForActive?.focalLength != null) {
            setCurrentFocalLength(positionForActive.focalLength);
        }
    }, [positionForActive?.focalLength, positionForActive?.cameraId]);

    const handleRotateNudge = useCallback((kind: RotateNudge) => {
        if (!activeFixedCamera) return;
        const deltas: Record<RotateNudge, { deltaYaw: number; deltaPitch: number }> = {
            yawLeft: { deltaYaw: -ROTATE_NUDGE_DEG, deltaPitch: 0 },
            yawRight: { deltaYaw: ROTATE_NUDGE_DEG, deltaPitch: 0 },
            pitchUp: { deltaYaw: 0, deltaPitch: ROTATE_NUDGE_DEG },
            pitchDown: { deltaYaw: 0, deltaPitch: -ROTATE_NUDGE_DEG },
        };
        sendMessage('placedCameraRotate', { cameraId: activeFixedCamera, ...deltas[kind] });
    }, [activeFixedCamera]);

    const handleLensChange = useCallback((focalLength: number) => {
        const clamped = Math.max(4, Math.min(200, focalLength));
        setCurrentFocalLength(clamped);
        if (activeFixedCamera) {
            sendMessage('placedCameraLens', { cameraId: activeFixedCamera, focalLength: clamped });
        }
    }, [activeFixedCamera]);

    const doSnapshotCapture = useCallback((filePrefix = 'snapshot') => {
        const video = document.getElementById('remote-video') as HTMLVideoElement | null;
        if (!video || video.readyState < 2) return;
        const canvas = document.createElement('canvas');
        canvas.width = video.videoWidth;
        canvas.height = video.videoHeight;
        const ctx = canvas.getContext('2d');
        if (!ctx) return;
        ctx.drawImage(video, 0, 0);
        const link = document.createElement('a');
        link.download = `${filePrefix}_${new Date().toISOString().replace(/[:.]/g, '-')}.png`;
        link.href = canvas.toDataURL('image/png');
        link.click();
    }, []);

    const doRenderedCapture = useCallback(() => {
        sendMessage('viewportCaptureRequest', { format: 'jpeg' });
    }, []);

    useEffect(() => {
        if (!capturePopupOpen) return;
        const close = () => setCapturePopupOpen(false);
        const timer = setTimeout(() => document.addEventListener('pointerdown', close, { once: true }), 0);
        return () => { clearTimeout(timer); document.removeEventListener('pointerdown', close); };
    }, [capturePopupOpen]);

    if (!activeFixedCamera || activeFixedCamera === '') return null;

    return (
        <>
            {/* Prev / Next / Back bar */}
            {fixedCameras.length > 0 && (
                <div className="fixed-camera-bar">
                    <button
                        type="button"
                        className="fixed-camera-bar-btn"
                        onClick={() => {
                            const idx = fixedCameras.findIndex((c) => c.id === activeFixedCamera);
                            const prevIdx = idx <= 0 ? fixedCameras.length - 1 : idx - 1;
                            onFixedCameraChange(fixedCameras[prevIdx].id);
                        }}
                        title="Previous camera"
                    >
                        ‹ Prev
                    </button>
                    <span className="fixed-camera-bar-label">
                        {fixedCameras.find((c) => c.id === activeFixedCamera)?.label ?? activeFixedCamera}
                    </span>
                    <button
                        type="button"
                        className="fixed-camera-bar-btn"
                        onClick={() => {
                            const idx = fixedCameras.findIndex((c) => c.id === activeFixedCamera);
                            const nextIdx = idx < 0 || idx >= fixedCameras.length - 1 ? 0 : idx + 1;
                            onFixedCameraChange(fixedCameras[nextIdx].id);
                        }}
                        title="Next camera"
                    >
                        Next ›
                    </button>
                    {onCameraAreaCubesToggle && (
                        <button
                            type="button"
                            className={`fixed-camera-bar-btn ${cameraAreaCubesVisible ? 'active' : ''}`}
                            onClick={onCameraAreaCubesToggle}
                            title={cameraAreaCubesVisible ? 'Hide camera coverage areas' : 'Show camera coverage areas'}
                        >
                            {cameraAreaCubesVisible ? 'Hide areas' : 'Show areas'}
                        </button>
                    )}
                    <button
                        type="button"
                        className="fixed-camera-bar-btn fixed-camera-bar-back"
                        onClick={() => onFixedCameraChange(null)}
                        title="Back to first person"
                    >
                        Back to first person
                    </button>
                </div>
            )}

            {isEditableFixedCamera && (
                <div className="fixed-camera-adjust-dock">
                    <button
                        type="button"
                        className={`fixed-camera-bar-btn fixed-camera-adjust-toggle ${adjustPanelOpen ? 'active' : ''}`}
                        onClick={() => setAdjustPanelOpen((open) => !open)}
                        aria-expanded={adjustPanelOpen}
                        aria-controls="fixed-camera-adjust-panel"
                    >
                        {adjustPanelOpen ? 'Hide adjust ▾' : 'Adjust camera ▸'}
                    </button>
                    {adjustPanelOpen && (
                        <div id="fixed-camera-adjust-panel" className="fixed-camera-adjust-panel">
                            <div className="fixed-camera-adjust-row">
                                <span className="fixed-camera-adjust-label">Move</span>
                                <div className="fixed-camera-adjust-btns">
                                    <button type="button" className="fixed-camera-bar-btn fixed-camera-mini-btn" onClick={() => handleNudge('up')} title="Up 10 cm" aria-label="Move up">↑</button>
                                    <button type="button" className="fixed-camera-bar-btn fixed-camera-mini-btn" onClick={() => handleNudge('left')} title="Left 10 cm" aria-label="Move left">←</button>
                                    <button type="button" className="fixed-camera-bar-btn fixed-camera-mini-btn" onClick={() => handleNudge('right')} title="Right 10 cm" aria-label="Move right">→</button>
                                    <button type="button" className="fixed-camera-bar-btn fixed-camera-mini-btn" onClick={() => handleNudge('down')} title="Down 10 cm" aria-label="Move down">↓</button>
                                </div>
                            </div>
                            <div className="fixed-camera-adjust-row">
                                <span className="fixed-camera-adjust-label">Pan</span>
                                <div className="fixed-camera-adjust-btns">
                                    <button type="button" className="fixed-camera-bar-btn fixed-camera-mini-btn" onClick={() => handleRotateNudge('yawLeft')} title="Pan left 2°" aria-label="Pan left">◀</button>
                                    <button type="button" className="fixed-camera-bar-btn fixed-camera-mini-btn" onClick={() => handleRotateNudge('yawRight')} title="Pan right 2°" aria-label="Pan right">▶</button>
                                </div>
                            </div>
                            <div className="fixed-camera-adjust-row">
                                <span className="fixed-camera-adjust-label">Tilt</span>
                                <div className="fixed-camera-adjust-btns">
                                    <button type="button" className="fixed-camera-bar-btn fixed-camera-mini-btn" onClick={() => handleRotateNudge('pitchUp')} title="Tilt up 2° (nose up)" aria-label="Tilt up">▲</button>
                                    <button type="button" className="fixed-camera-bar-btn fixed-camera-mini-btn" onClick={() => handleRotateNudge('pitchDown')} title="Tilt down 2° (nose down)" aria-label="Tilt down">▼</button>
                                </div>
                            </div>
                            <div className="fixed-camera-adjust-row fixed-camera-lens-row">
                                <span className="fixed-camera-adjust-label">Lens</span>
                                <div className="fixed-camera-adjust-btns fixed-camera-lens-btns">
                                    <button type="button" className="fixed-camera-bar-btn fixed-camera-mini-btn" onClick={() => handleLensChange(currentFocalLength - ZOOM_STEP)} title="Wider">&minus;</button>
                                    <span className="fixed-camera-lens-mm">{Math.round(currentFocalLength)}mm</span>
                                    <button type="button" className="fixed-camera-bar-btn fixed-camera-mini-btn" onClick={() => handleLensChange(currentFocalLength + ZOOM_STEP)} title="Tighter">+</button>
                                    {LENS_PRESETS.map((p) => (
                                        <button
                                            key={p.label}
                                            type="button"
                                            className={`fixed-camera-bar-btn fixed-camera-mini-btn ${currentFocalLength === p.focalLength ? 'active' : ''}`}
                                            onClick={() => handleLensChange(p.focalLength)}
                                            title={`${p.focalLength}mm`}
                                        >
                                            {p.label}
                                        </button>
                                    ))}
                                </div>
                            </div>
                            <div className="fixed-camera-adjust-row">
                                <button
                                    type="button"
                                    className="fixed-camera-bar-btn fixed-camera-coords-toggle"
                                    onClick={() => setCoordsOpen((v) => !v)}
                                    aria-expanded={coordsOpen}
                                >
                                    {coordsOpen ? 'Hide coords ▴' : 'Show coords ▾'}
                                </button>
                                <div className="fixed-camera-capture-wrap">
                                    <button
                                        type="button"
                                        className={`fixed-camera-bar-btn fixed-camera-mini-btn ${capturePopupOpen ? 'active' : ''}`}
                                        onClick={() => setCapturePopupOpen((prev) => !prev)}
                                        title="Capture"
                                    >
                                        📸
                                    </button>
                                    {capturePopupOpen && (
                                        <div className="fixed-camera-capture-popup" onPointerDown={(e) => e.stopPropagation()}>
                                            <button type="button" className="fixed-camera-bar-btn fixed-camera-capture-option" onClick={() => {
                                                const camLabel = placedCameras.find(c => c.id === activeFixedCamera)?.label
                                                    ?? fixedCameras.find(c => c.id === activeFixedCamera)?.label ?? 'camera';
                                                doSnapshotCapture(`${camLabel}_${currentFocalLength}mm`);
                                                setCapturePopupOpen(false);
                                            }}>Snapshot</button>
                                            <button type="button" className="fixed-camera-bar-btn fixed-camera-capture-option" disabled={viewportCaptureStatus === 'capturing'} onClick={() => { doRenderedCapture(); setCapturePopupOpen(false); }}>Rendered</button>
                                        </div>
                                    )}
                                </div>
                                {isPlacedCamera && onRemovePlacedCamera && activeFixedCamera && (
                                    <button type="button" className="fixed-camera-bar-btn fixed-camera-remove-btn fixed-camera-mini-btn" onClick={() => { onRemovePlacedCamera(activeFixedCamera); onFixedCameraChange(null); }} title="Remove">✕</button>
                                )}
                            </div>
                            {coordsOpen && (
                                <div className="placed-camera-coords" aria-live="polite">
                                    <div className="placed-camera-coords-row">
                                        <span className="placed-camera-coords-label">OV</span>
                                        <span>{fmtScene(positionForActive?.x ?? NaN)}, {fmtScene(positionForActive?.y ?? NaN)}, {fmtScene(positionForActive?.z ?? NaN)}</span>
                                    </div>
                                    <div className="placed-camera-coords-row">
                                        <span className="placed-camera-coords-label">Look</span>
                                        <span>yaw {fmtDeg(positionForActive?.yaw)}° · pitch {fmtDeg(positionForActive?.pitch)}°</span>
                                    </div>
                                    {positionForActive?.geoReady ? (
                                        <div className="placed-camera-coords-row">
                                            <span className="placed-camera-coords-label">WGS84</span>
                                            <span>{fmtGeo(positionForActive.lat)}, {fmtGeo(positionForActive.lon)}</span>
                                        </div>
                                    ) : null}
                                    {!isPlacedCamera && (
                                        <div className="placed-camera-coords-row placed-camera-coords-muted">Session edits — copy to camera_layer.usda to persist.</div>
                                    )}
                                </div>
                            )}
                        </div>
                    )}
                </div>
            )}
        </>
    );
};

export default FixedCameraBar;
