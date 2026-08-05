#!/usr/bin/env node
/**
 * Capture a screenshot of the current CU UI using the real SPA (no Kit/stream).
 *
 * Opens index.html with ?visualCapture=1 — same components/CSS as production.
 * Agent compares the PNG visually to a Figma/reference image from chat.
 */
import { spawn } from 'node:child_process';
import fs from 'node:fs';
import http from 'node:http';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { chromium } from 'playwright';
import harnessViews from './harness-views.json' with { type: 'json' };

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const repoRoot = path.resolve(__dirname, '../..');
const webRoot = path.join(repoRoot, 'web-viewer-sample-main');
const defaultOutDir = path.join(__dirname, 'output', 'current');
const defaultViewport = harnessViews.defaultViewport;
const READY_SELECTOR = '[data-visual-capture-ready="true"]';

function printHelp() {
    console.log(`Goteverse visual UI capture (real SPA shell, offline, no Kit)

Required:
  --name <label>         Output filename (output/current/<name>.png)
  --view <panel>         Which CU panel to open (see --list-views)
  --selector <css>       Element to screenshot (or use --region)

Optional:
  --anchor <id>          Sub-section, e.g. settings: general | world3d
  --region <id>          Known selector from --list-views
  --theme dark|light     Default dark
  --lang en|sv|fr|es     Default en
  --width, --height      Viewport (default ${defaultViewport.width}x${defaultViewport.height})
  --full-page            Capture viewport instead of element
  --out <dir>
  --keep-server
  --list-views

Agent workflow:
  1. User pastes Figma/reference PNG in chat
  2. capture --name LABEL --view settings --region panel --theme light
  3. Agent reads capture + reference and compares visually (no pixel-diff tool)
`);
}

function parseArgs(argv) {
    const flags = {};
    for (let i = 0; i < argv.length; i += 1) {
        const arg = argv[i];
        if (arg === '--help' || arg === '-h') flags.help = true;
        else if (arg.startsWith('--')) {
            const key = arg.slice(2);
            const next = argv[i + 1];
            if (next && !next.startsWith('--')) {
                flags[key] = next;
                i += 1;
            } else flags[key] = true;
        }
    }
    return { flags };
}

function listViews() {
    const lines = ['Available CU panels (real SPA, visualCapture mode):\n'];
    for (const [id, def] of Object.entries(harnessViews.views)) {
        lines.push(`${id}: ${def.description}`);
        if (def.anchors) lines.push(`  anchors: ${Object.keys(def.anchors).join(', ')}`);
        lines.push('  selectors:');
        for (const [k, sel] of Object.entries(def.selectors)) {
            lines.push(`    ${k}: ${sel}`);
        }
        lines.push('');
    }
    lines.push('Example:');
    lines.push('  capture --name settings-light --view settings --anchor general --region panel --theme light');
    console.log(lines.join('\n'));
}

function resolveSelector(view, flags) {
    if (flags.selector) return flags.selector;
    if (flags.region) {
        const def = harnessViews.views[view];
        const sel = def?.selectors?.[flags.region];
        if (sel) return sel;
        console.error(`Unknown region "${flags.region}" for view "${view}".`);
        process.exit(1);
    }
    return null;
}

function buildAppUrl(baseUrl, view, flags, viewport) {
    const params = new URLSearchParams({
        visualCapture: '1',
        view,
        theme: flags.theme || 'dark',
        lang: flags.lang || 'en',
        width: String(viewport.width),
        height: String(viewport.height),
    });
    if (flags.anchor) params.set('anchor', flags.anchor);
    return `${baseUrl.replace(/\/$/, '')}/?${params}`;
}

async function waitForServer(url, timeoutMs = 120_000) {
    const started = Date.now();
    while (Date.now() - started < timeoutMs) {
        try {
            await new Promise((resolve, reject) => {
                const req = http.get(url, (res) => {
                    res.resume();
                    if (res.statusCode && res.statusCode < 500) resolve(undefined);
                    else reject(new Error(`HTTP ${res.statusCode}`));
                });
                req.on('error', reject);
                req.setTimeout(3000, () => req.destroy(new Error('timeout')));
            });
            return;
        } catch {
            await new Promise((r) => setTimeout(r, 500));
        }
    }
    throw new Error(`Dev server did not respond at ${url} within ${timeoutMs}ms`);
}

function startDevServer() {
    return spawn('npm', ['run', 'dev', '--', '--host', '127.0.0.1', '--port', '5173', '--strictPort'], {
        cwd: webRoot,
        shell: true,
        stdio: ['ignore', 'pipe', 'pipe'],
        env: { ...process.env, BROWSER: 'none' },
    });
}

async function main() {
    const { flags } = parseArgs(process.argv.slice(2));

    if (flags.help) {
        printHelp();
        return;
    }
    if (flags['list-views']) {
        listViews();
        return;
    }

    const name = flags.name;
    const view = flags.view;
    if (!name || !view) {
        console.error('Required: --name and --view');
        printHelp();
        process.exit(1);
    }

    if (!harnessViews.views[view]) {
        console.error(`Unknown view "${view}". Run --list-views.`);
        process.exit(1);
    }

    const fullPage = Boolean(flags['full-page']);
    const selector = resolveSelector(view, flags);
    if (!fullPage && !selector) {
        console.error('Required: --selector (or --region from --list-views) or --full-page');
        printHelp();
        process.exit(1);
    }

    const outDir = path.resolve(flags.out || defaultOutDir);
    fs.mkdirSync(outDir, { recursive: true });

    const viewport = {
        width: Number(flags.width || defaultViewport.width),
        height: Number(flags.height || defaultViewport.height),
    };

    const baseUrl = process.env.VISUAL_UI_BASE_URL || 'http://127.0.0.1:5173';
    const appUrl = buildAppUrl(baseUrl, view, flags, viewport);

    let devProcess = null;
    let startedServer = false;

    try {
        await waitForServer(`${baseUrl}/`, 2500);
        console.log(`Using dev server at ${baseUrl}`);
    } catch {
        console.log('Starting Vite dev server…');
        devProcess = startDevServer();
        startedServer = true;
        await waitForServer(`${baseUrl}/`);
        console.log(`Dev server ready at ${baseUrl}`);
    }

    const outPath = path.join(outDir, `${name}.png`);
    const browser = await chromium.launch({ headless: true });
    const page = await browser.newPage();

    try {
        console.log(`Capturing "${name}" (view=${view}, real SPA)…`);
        if (!fullPage) console.log(`  Selector: ${selector}`);

        await page.setViewportSize(viewport);
        await page.goto(appUrl, { waitUntil: 'domcontentloaded', timeout: 60_000 });
        await page.waitForSelector(READY_SELECTOR, { timeout: 45_000 });
        await page.waitForTimeout(400);

        if (fullPage) {
            await page.screenshot({ path: outPath });
        } else {
            const locator = page.locator(selector);
            await locator.waitFor({ state: 'visible', timeout: 15_000 });
            await locator.screenshot({ path: outPath });
        }

        console.log(`  → ${outPath}`);
    } finally {
        await browser.close();
        if (devProcess && startedServer && !flags['keep-server']) {
            devProcess.kill('SIGTERM');
        }
    }

    const manifest = {
        capturedAt: new Date().toISOString(),
        name,
        view,
        anchor: flags.anchor || null,
        selector: selector || null,
        fullPage,
        viewport,
        appUrl,
        outPath,
        mode: 'real-spa',
    };
    fs.writeFileSync(path.join(outDir, 'last-capture.json'), JSON.stringify(manifest, null, 2));
}

main().catch((err) => {
    console.error(err);
    process.exit(1);
});
