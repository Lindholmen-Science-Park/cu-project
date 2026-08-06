/** Teal ramp — matches legend + Kit density_cloud (low → high). */
const DENSITY_COLORS: ReadonlyArray<readonly [number, number, number]> = [
    [0.52, 0.72, 0.66],
    [0.18, 0.50, 0.44],
    [0.03, 0.16, 0.13],
];

/** >1 keeps fringe light; only top values reach dark green. */
const COLOR_GAMMA = 1.35;

export interface HeatmapScale {
    low: number;
    high: number;
}

function lerp(a: number, b: number, t: number): number {
    return a + (b - a) * t;
}

function interpolateRgb(
    a: readonly [number, number, number],
    b: readonly [number, number, number],
    t: number,
): [number, number, number] {
    return [lerp(a[0], b[0], t), lerp(a[1], b[1], t), lerp(a[2], b[2], t)];
}

export function percentile(samples: number[], p: number): number {
    if (samples.length === 0) return 1;
    const sorted = [...samples].sort((a, b) => a - b);
    const idx = Math.min(sorted.length - 1, Math.floor(p * (sorted.length - 1)));
    return sorted[idx];
}

/** Percentile stretch for a 2D heatmap: light fringe, dark only at peaks. */
export function buildHeatmapScale(samples: number[]): HeatmapScale {
    if (samples.length === 0) return { low: 0, high: 1 };
    const low = percentile(samples, 0.08);
    const high = percentile(samples, 0.92);
    return { low, high: Math.max(high, low + 0.001) };
}

export function normToHeatmapIntensity(norm: number, scale: HeatmapScale): number {
    const t = (norm - scale.low) / (scale.high - scale.low);
    return Math.max(0, Math.min(1, t));
}

export function heatmapIntensityToRgba(intensity: number): string {
    const t = Math.pow(Math.max(0, Math.min(1, intensity)), COLOR_GAMMA);
    let rgb: readonly [number, number, number];
    if (t < 0.5) {
        rgb = interpolateRgb(DENSITY_COLORS[0], DENSITY_COLORS[1], t * 2);
    } else {
        rgb = interpolateRgb(DENSITY_COLORS[1], DENSITY_COLORS[2], (t - 0.5) * 2);
    }
    const alpha = 0.16 + t * 0.68;
    const r = Math.round(rgb[0] * 255);
    const g = Math.round(rgb[1] * 255);
    const b = Math.round(rgb[2] * 255);
    return `rgba(${r}, ${g}, ${b}, ${alpha})`;
}

/** Spreads activity into neighbouring cells (buffer zone). */
export function blurNormGrid(
    norms: Float32Array,
    gridW: number,
    gridH: number,
    passes = 2,
): Float32Array {
    const bufA = new Float32Array(norms);
    const bufB = new Float32Array(norms.length);
    let src = bufA;
    let dst = bufB;

    const tap = (row: number, col: number, read: Float32Array): number => {
        let sum = 0;
        let weight = 0;
        for (let dr = -2; dr <= 2; dr += 1) {
            for (let dc = -2; dc <= 2; dc += 1) {
                const r = row + dr;
                const c = col + dc;
                if (r < 0 || c < 0 || r >= gridH || c >= gridW) continue;
                const w = dr === 0 && dc === 0 ? 4 : dr === 0 || dc === 0 ? 2 : 1;
                sum += read[r * gridW + c] * w;
                weight += w;
            }
        }
        return weight > 0 ? sum / weight : 0;
    };

    for (let pass = 0; pass < passes; pass += 1) {
        for (let row = 0; row < gridH; row += 1) {
            for (let col = 0; col < gridW; col += 1) {
                dst[row * gridW + col] = tap(row, col, src);
            }
        }
        const next = src === bufA ? bufB : bufA;
        src = dst;
        dst = next;
    }

    return src;
}
