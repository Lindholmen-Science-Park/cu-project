import { VENUE_MAP_DENSITY_CONFIG } from '../venueMapConfig';
import type { VenueMapOriginXz } from '../venueMapTypes';
import { worldXzToMapFraction } from '../worldToVenueMap';
import { fieldValueToRgba } from './heatmapField';
import type { VenueMapDensityField, VenueMapDensityFieldKind } from './types';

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

    const tl = worldXzToMapFraction(wx0, wz0, VENUE_MAP_DENSITY_CONFIG, originXz);
    const tr = worldXzToMapFraction(wx1, wz0, VENUE_MAP_DENSITY_CONFIG, originXz);
    const br = worldXzToMapFraction(wx1, wz1, VENUE_MAP_DENSITY_CONFIG, originXz);
    const bl = worldXzToMapFraction(wx0, wz1, VENUE_MAP_DENSITY_CONFIG, originXz);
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

interface PaintedCell {
    quad: [number, number][];
    density: number;
    kind: VenueMapDensityFieldKind;
}

/** Pure canvas draw — no React deps; safe to call from ResizeObserver. */
export function drawDensityFieldOverlay(
    canvas: HTMLCanvasElement,
    layers: VenueMapDensityField[],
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

    const byCell = new Map<string, PaintedCell>();
    for (const layer of layers) {
        const { bbox, values, gridW, gridH } = layer;
        if (values.length !== gridW * gridH) continue;
        const [minX, maxX, minZ, maxZ] = bbox;
        const spanX = Math.max(maxX - minX, 1);
        const spanZ = Math.max(maxZ - minZ, 1);

        for (let row = 0; row < gridH; row += 1) {
            for (let col = 0; col < gridW; col += 1) {
                const density = values[row * gridW + col];
                if (density <= 0) continue;
                const wx = minX + ((col + 0.5) / gridW) * spanX;
                const wz = minZ + ((row + 0.5) / gridH) * spanZ;
                const key = `${layer.kind}|${Math.round(wx)}|${Math.round(wz)}`;
                const existing = byCell.get(key);
                if (existing && existing.density >= density) continue;
                const quad = worldCellQuad(
                    minX, maxX, minZ, maxZ, col, row, gridW, gridH, displayW, displayH, originXz,
                );
                if (!quad) continue;
                byCell.set(key, { quad, density, kind: layer.kind });
            }
        }
    }

    const cells = [...byCell.values()].sort((a, b) => a.density - b.density);
    for (const { quad, density, kind } of cells) {
        const fill = fieldValueToRgba(kind, density);
        if (!fill) continue;
        ctx.fillStyle = fill;
        ctx.beginPath();
        ctx.moveTo(quad[0][0], quad[0][1]);
        ctx.lineTo(quad[1][0], quad[1][1]);
        ctx.lineTo(quad[2][0], quad[2][1]);
        ctx.lineTo(quad[3][0], quad[3][1]);
        ctx.closePath();
        ctx.fill();
    }
}
