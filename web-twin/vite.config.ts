import { defineConfig, loadEnv } from 'vite';
import { resolve } from 'path';
import react from '@vitejs/plugin-react';

import { cmsMediaProxyPlugin } from './vite.media-proxy';
import { vtLabsProxyPlugin } from './vite.vt-labs-proxy';

const DEFAULT_GATE_ROUTE_URL = 'https://citylab.gate-ai.eu/wayfinding/api/route';

function aiChatProxy(env: Record<string, string>) {
  const apiUrl = String(env.AI_AGENT_API_URL || '').trim();
  if (!apiUrl) return {};
  let parsed: URL;
  try {
    parsed = new URL(apiUrl);
  } catch {
    return {};
  }
  const username = String(env.AI_AGENT_USERNAME || '').trim();
  const password = String(env.AI_AGENT_PASSWORD || '').trim();
  const auth =
    username && password ? Buffer.from(`${username}:${password}`).toString('base64') : '';
  return {
    '/ai-chat': {
      target: parsed.origin,
      changeOrigin: true,
      timeout: 35_000,
      proxyTimeout: 35_000,
      rewrite: () => `${parsed.pathname}${parsed.search}`,
      configure: (proxy: {
        on: (event: string, fn: (proxyReq: { setHeader: (name: string, value: string) => void }) => void) => void;
      }) => {
        proxy.on('proxyReq', (proxyReq) => {
          if (auth) proxyReq.setHeader('Authorization', `Basic ${auth}`);
        });
      },
    },
  };
}

function gateProxy(env: Record<string, string>) {
  const routeUrl = String(env.GATE_WAYFINDING_API_URL || env.VITE_GATE_WAYFINDING_API_URL || DEFAULT_GATE_ROUTE_URL).replace(
    /\/+$/,
    '',
  );
  let parsed: URL;
  try {
    parsed = new URL(routeUrl);
  } catch {
    return {};
  }
  const key = String(env.GATE_WAYFINDING_API_KEY || env.VITE_GATE_WAYFINDING_API_KEY || '').trim();
  return {
    '/gate-wayfinding': {
      target: parsed.origin,
      changeOrigin: true,
      rewrite: (path: string) => path.replace(/^\/gate-wayfinding/, '/wayfinding/api'),
      configure: (proxy: { on: (event: string, fn: (proxyReq: { setHeader: (name: string, value: string) => void }) => void) => void }) => {
        proxy.on('proxyReq', (proxyReq) => {
          if (key) proxyReq.setHeader('X-API-Key', key);
        });
      },
    },
  };
}

export default defineConfig(({ command, mode }) => {
  const env = loadEnv(mode, resolve(__dirname, '..'), ['VITE_', 'CMS_API', 'GATE_', 'AI_AGENT_']);
  const cmsBase = String(env.VITE_CMS_API_BASE_URL || env.CMS_API_BASE_URL || '').replace(/\/+$/, '');

  return {
    plugins: [react(), cmsMediaProxyPlugin(), vtLabsProxyPlugin()],
    // Production (and Terraform S3 prefix) is /web-twin on the landing-page CloudFront.
    // Local `npm run dev` stays at / for a shorter URL.
    base: command === 'build' ? '/web-twin/' : '/',
    envDir: resolve(__dirname, '..'),
    envPrefix: ['VITE_', 'CMS_API', 'CESIUM_'],
    server: {
      host: true,
      proxy: {
        ...(cmsBase
          ? {
              '/cms-api': {
                target: cmsBase,
                changeOrigin: true,
                rewrite: (path) => path.replace(/^\/cms-api/, ''),
              },
            }
          : {}),
        ...gateProxy(env),
        ...aiChatProxy(env),
      },
    },
  };
});
