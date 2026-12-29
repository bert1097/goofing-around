// Local server: the files in public/ plus /api/<feed>, using the same src/feeds.js
// as the live site. Run with: npm run dev (PORT defaults to 8788).
import { spawn } from 'node:child_process';
import { createReadStream } from 'node:fs';
import { realpath, stat } from 'node:fs/promises';
import { createServer } from 'node:http';
import path from 'node:path';
import { Readable } from 'node:stream';
import { pipeline } from 'node:stream/promises';
import { fileURLToPath } from 'node:url';

const TYPES = {
  '.css': 'text/css; charset=utf-8',
  '.geojson': 'application/geo+json',
  '.html': 'text/html; charset=utf-8',
  '.ico': 'image/x-icon',
  '.jpg': 'image/jpeg',
  '.js': 'text/javascript; charset=utf-8',
  '.json': 'application/json; charset=utf-8',
  '.map': 'application/json',
  '.mjs': 'text/javascript; charset=utf-8',
  '.pbf': 'application/x-protobuf',
  '.png': 'image/png',
  '.svg': 'image/svg+xml',
  '.txt': 'text/plain; charset=utf-8',
  '.webp': 'image/webp',
  '.woff2': 'font/woff2',
};

// Turn a request path into a file inside root, or null if there is none.
export async function resolveFile(root, pathname) {
  let decoded;
  try {
    decoded = decodeURIComponent(pathname);
  } catch {
    return null;
  }
  if (decoded.includes('\0')) return null;
  const base = await realpath(root);
  const inside = (file) => file === base || file.startsWith(base + path.sep);
  let file = path.resolve(base, `.${path.sep}${decoded}`);
  if (!inside(file)) return null;
  try {
    if ((await stat(file)).isDirectory()) file = path.join(file, 'index.html');
    file = await realpath(file); // a symlink must not lead outside either
    const info = await stat(file);
    return inside(file) && info.isFile() ? { file, size: info.size } : null;
  } catch {
    return null;
  }
}

export function createDevServer({ root, handleRequest }) {
  return createServer(async (req, res) => {
    try {
      // Split by hand: new URL() would quietly tidy away "/../" before we can refuse it.
      const pathname = req.url.split(/[?#]/)[0];
      if (pathname.startsWith('/api/')) {
        const request = new Request(new URL(req.url, 'http://localhost'), { method: req.method });
        const response = await handleRequest(request);
        res.writeHead(response.status, Object.fromEntries(response.headers));
        if (response.body) await pipeline(Readable.fromWeb(response.body), res);
        else res.end();
        return;
      }
      if (req.method !== 'GET' && req.method !== 'HEAD') {
        res.writeHead(405, { Allow: 'GET, HEAD' }).end();
        return;
      }
      const found = await resolveFile(root, pathname);
      if (!found) {
        res.writeHead(404, { 'Content-Type': 'text/plain' }).end('Not found\n');
        return;
      }
      res.writeHead(200, {
        'Content-Type': TYPES[path.extname(found.file).toLowerCase()] ?? 'application/octet-stream',
        'Content-Length': found.size,
        'Cache-Control': 'no-cache',
      });
      if (req.method === 'HEAD') res.end();
      else await pipeline(createReadStream(found.file), res);
    } catch (error) {
      if (error.code === 'ERR_STREAM_PREMATURE_CLOSE') return; // the browser went away
      console.error(error);
      if (!res.headersSent) res.writeHead(500);
      res.end();
    }
  });
}

if (process.argv[1] && fileURLToPath(import.meta.url) === await realpath(process.argv[1])) {
  if (process.env.HTTPS_PROXY && !process.env.NODE_USE_ENV_PROXY) {
    // Node only reads the proxy setting at startup, so start again with it switched on.
    const child = spawn(process.execPath, process.argv.slice(1), {
      stdio: 'inherit', env: { ...process.env, NODE_USE_ENV_PROXY: '1' },
    });
    for (const signal of ['SIGINT', 'SIGTERM']) process.on(signal, () => child.kill(signal));
    child.on('exit', (code) => process.exit(code ?? 0));
  } else {
    const { handleRequest } = await import('./src/feeds.js');
    const port = Number(process.env.PORT) || 8788;
    const root = fileURLToPath(new URL('./public/', import.meta.url));
    createDevServer({ root, handleRequest }).listen(port, '127.0.0.1', () => {
      console.log(`Raleigh live map: http://localhost:${port}`);
    });
  }
}
