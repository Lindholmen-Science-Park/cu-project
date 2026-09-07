import { VENUE_MAP_CONFIG } from '../venueMapConfig';
import type { VenueMapOriginXz } from '../venueMapTypes';
import { worldXzToMapFraction } from '../worldToVenueMap';
import {
    blurNormGrid,
    buildHeatmapScale,
    heatmapIntensityToRgba,
    normToHeatmapIntensity,
} from './heatmapField';
import type { VenueMapDensityField } from './types';

/** Skip only the faintest fringe after percentile stretch. */
const RENDER_MIN_INTENSITY = 0.04;

function worldCellQuad(
    minX: number,
    maxX: number,
    minZ: number,
    maxZ: number,
    col: number,
    row: number,
    gridW: number,
    gridH: number,
    canvasW: number,
    canvasH: number,
    originXz: VenueMapOriginXz | null,
): [number, number][] | null {
    const spanX = Math.max(maxX - minX, 1);
    const spanZ = Math.max(maxZ - minZ, 1);

    const wx0 = minX + (col / gridW) * spanX;
    const wx1 = minX + ((col + 1) / gridW) * spanX;
    const wz0 = minZ + (row / gridH) * spanZ;
    const wz1 = minZ + ((row + 1) / gridH) * spanZ;

    const tl = worldXzToMapFraction(wx0, wz0, VENUE_MAP_CONFIG, originXz);
    const tr = worldXzToMapFraction(wx1, wz0, VENUE_MAP_CONFIG, originXz);
    const br = worldXzToMapFraction(wx1, wz1, VENUE_MAP_CONFIG, originXz);
    const bl = worldXzToMapFraction(wx0, wz1, VENUE_MAP_CONFIG, originXz);
    if (!tl || !tr || !br || !bl) return null;

    const pts: [number, number][] = [
        [tl.xFrac * canvasW, tl.yFrac * canvasH],
        [tr.xFrac * canvasW, tr.yFrac * canvasH],
        [br.xFrac * canvasW, br.yFrac * canvasH],
        [bl.xFrac * canvasW, bl.yFrac * canvasH],
    ];

    if (pts.some(([x, y]) => !Number.isFinite(x) || !Number.isFinite(y))) return null;
    return pts;
}

/** Pure canvas draw — no React deps; safe to call from ResizeObserver. */
export function drawDensityFieldOverlay(
    canvas: HTMLCanvasElement,
    layer: VenueMapDensityField,
    originXz: VenueMapOriginXz | null,
): void {
    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    const dpr = window.devicePixelRatio || 1;
    const rect = canvas.getBoundingClientRect();
    const displayW = Math.max(1, Math.round(rect.width));
    const displayH = Math.max(1, Math.round(rect.height));

    if (canvas.width !== Math.round(displayW * dpr) || canvas.height !== Math.round(displayH * dpr)) {
        canvas.width = Math.round(displayW * dpr);
        canvas.height = Math.round(displayH * dpr);
    }

    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, displayW, displayH);
    if (!originXz) return;

    const { bbox, values, gridW, gridH } = layer;
    if (values.length !== gridW * gridH) return;

    const [minX, maxX, minZ, maxZ] = bbox;

    const rawNorms = new Float32Array(values.length);
    for (let i = 0; i < values.length; i += 1) {
        rawNorms[i] = values[i] / 255;
    }

    const blurred = blurNormGrid(rawNorms, gridW, gridH, 2);

    const samples: number[] = [];
    for (let i = 0; i < blurred.length; i += 1) {
        if (blurred[i] > 0) samples.push(blurred[i]);
    }
    if (samples.length === 0) return;

    const scale = buildHeatmapScale(samples);

    ctx.save();
    if (layer.hullXz.length >= 3) {
        ctx.beginPath();
        layer.hullXz.forEach(([wx, wz], i) => {
            const frac = worldXzToMapFraction(wx, wz, VENUE_MAP_CONFIG, originXz);
            if (!frac) return;
            const px = frac.xFrac * displayW;
            const py = frac.yFrac * displayH;
            if (i === 0) ctx.moveTo(px, py);
            else ctx.lineTo(px, py);
        });
        ctx.closePath();
        ctx.clip();
    }

    const cells: { row: number; col: number; intensity: number }[] = [];
    for (let row = 0; row < gridH; row += 1) {
        for (let col = 0; col < gridW; col += 1) {
            const intensity = normToHeatmapIntensity(blurred[row * gridW + col], scale);
            if (intensity < RENDER_MIN_INTENSITY) continue;
            cells.push({ row, col, intensity });
        }
    }
    cells.sort((a, b) => a.intensity - b.intensity);

    for (const { row, col, intensity } of cells) {
        const quad = worldCellQuad(
            minX, maxX, minZ, maxZ, col, row, gridW, gridH, displayW, displayH, originXz,
        );
        if (!quad) continue;

        ctx.fillStyle = heatmapIntensityToRgba(intensity);
        ctx.beginPath();
        ctx.moveTo(quad[0][0], quad[0][1]);
        ctx.lineTo(quad[1][0], quad[1][1]);
        ctx.lineTo(quad[2][0], quad[2][1]);
        ctx.lineTo(quad[3][0], quad[3][1]);
        ctx.closePath();
        ctx.fill();
    }

    ctx.restore();
}
