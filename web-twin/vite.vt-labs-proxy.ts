import https from 'node:https';
import type { IncomingMessage, ServerResponse } from 'node:http';
import type { Plugin } from 'vite';

const STREAM_PREFIX = '/vt-labs/stream';
const LINES_PATH = '/vt-labs/lines';
const STREAM_ORIGIN = 'https://labs-api.vasttrafik.se';
const LINES_URL = 'https://labs.vasttrafik.se/api/vehicle-positions-map/lines';
const MAX_SPAN_DEG = 1;

function readBounds(search: string): URLSearchParams | null {
  const incoming = new URLSearchParams(search);
  const north = Number(incoming.get('north'));
  const south = Number(incoming.get('south'));
  const east = Number(incoming.get('east'));
  const west = Number(incoming.get('west'));
  if (![north, south, east, west].every(Number.isFinite)) return null;
  if (south < -90 || north > 90 || south > north) return null;
  if (west < -180 || east > 180 || west > east) return null;
  if (north - south > MAX_SPAN_DEG || east - west > MAX_SPAN_DEG) return null;
  const params = new URLSearchParams();
  params.set('north', String(north));
  params.set('south', String(south));
  params.set('east', String(east));
  params.set('west', String(west));
  return params;
}

function pipeGet(target: URL, req: IncomingMessage, res: ServerResponse, stream: boolean): void {
  const upstream = https.request(
    target,
    {
      method: 'GET',
      headers: {
        accept: stream ? 'text/event-stream' : 'application/json',
        host: target.host,
      },
    },
    (up) => {
      res.statusCode = up.statusCode || 502;
      res.setHeader('Content-Type', stream ? 'text/event-stream' : up.headers['content-type'] || 'application/json');
      res.setHeader('Cache-Control', stream ? 'no-cache' : 'public, max-age=600');
      if (stream) res.setHeader('X-Accel-Buffering', 'no');
      up.pipe(res);
    },
  );
  upstream.on('error', () => {
    if (!res.headersSent) res.statusCode = 502;
    res.end();
  });
  req.on('close', () => upstream.destroy());
  upstream.end();
}

function handle(req: IncomingMessage, res: ServerResponse, next: () => void): void {
  const url = req.url || '';
  const path = url.split('?')[0];
  if (path !== STREAM_PREFIX && path !== LINES_PATH) {
    next();
    return;
  }
  if (req.method !== 'GET') {
    res.statusCode = 405;
    res.end();
    return;
  }
  if (path === LINES_PATH) {
    pipeGet(new URL(LINES_URL), req, res, false);
    return;
  }
  const query = url.includes('?') ? url.slice(url.indexOf('?') + 1) : '';
  const bounds = readBounds(query);
  if (!bounds) {
    res.statusCode = 400;
    res.end('invalid bounds');
    return;
  }
  const target = new URL('/api/vehicle-positions/stream', STREAM_ORIGIN);
  target.search = bounds.toString();
  pipeGet(target, req, res, true);
}

export function vtLabsProxyPlugin(): Plugin {
  return {
    name: 'web-twin-vt-labs-proxy',
    configureServer(server) {
      server.middlewares.use(handle);
    },
    configurePreviewServer(server) {
      server.middlewares.use(handle);
    },
  };
}
