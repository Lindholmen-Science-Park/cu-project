import https from 'node:https';
import type { IncomingMessage, ServerResponse } from 'node:http';
import type { Plugin } from 'vite';

const PREFIX = '/media-proxy';

function isAllowedMediaHost(hostname: string): boolean {
  return hostname.endsWith('.cloudfront.net') || hostname.endsWith('.amazonaws.com');
}

function proxyMedia(req: IncomingMessage, res: ServerResponse): void {
  const host = req.headers.host || '127.0.0.1';
  const incoming = new URL(req.url || PREFIX, `http://${host}`);
  const target = incoming.searchParams.get('u')?.trim() || '';
  let parsed: URL;
  try {
    parsed = new URL(target);
  } catch {
    res.statusCode = 400;
    res.end('invalid media url');
    return;
  }
  if (parsed.protocol !== 'https:' || !isAllowedMediaHost(parsed.hostname)) {
    res.statusCode = 403;
    res.end('media host not allowed');
    return;
  }

  if (req.method === 'OPTIONS') {
    res.statusCode = 204;
    res.setHeader('access-control-allow-origin', '*');
    res.setHeader('access-control-allow-headers', 'range,content-type');
    res.setHeader('access-control-allow-methods', 'GET,HEAD,OPTIONS');
    res.end();
    return;
  }

  const headers: Record<string, string> = { host: parsed.host };
  if (req.headers.range) headers.range = String(req.headers.range);
  if (req.headers['user-agent']) headers['user-agent'] = String(req.headers['user-agent']);

  const upstream = https.request(
    parsed,
    { method: req.method === 'HEAD' ? 'HEAD' : 'GET', headers },
    (up) => {
      res.statusCode = up.statusCode || 502;
      for (const [key, value] of Object.entries(up.headers)) {
        if (value == null || key.toLowerCase() === 'access-control-allow-origin') continue;
        res.setHeader(key, value);
      }
      res.setHeader('access-control-allow-origin', '*');
      res.setHeader('access-control-expose-headers', 'content-length,content-range,accept-ranges');
      up.pipe(res);
    },
  );
  upstream.on('error', () => {
    if (!res.headersSent) res.statusCode = 502;
    res.end();
  });
  upstream.end();
}

export function cmsMediaProxyPlugin(): Plugin {
  return {
    name: 'web-twin-cms-media-proxy',
    configureServer(server) {
      server.middlewares.use((req, res, next) => {
        if (!req.url?.startsWith(`${PREFIX}?`) && req.url !== PREFIX) {
          next();
          return;
        }
        proxyMedia(req, res);
      });
    },
  };
}
