// Packs the page, its data and the live feeds into one Pages Worker: node tools/bundle.mjs <out.js> <tiles base url>
// The building tiles (24 MB) are too big for a Worker, so the published page reads them from <tiles base url>.
import { readFileSync, writeFileSync } from 'node:fs'; import { gzipSync } from 'node:zlib';
const [out, tiles] = process.argv.slice(2), at = p => new URL('../' + p, import.meta.url);
const TYPES = { html: 'text/html; charset=utf-8', js: 'text/javascript; charset=utf-8', mjs: 'text/javascript; charset=utf-8', css: 'text/css; charset=utf-8', json: 'application/json; charset=utf-8', txt: 'text/plain; charset=utf-8' };
const files = {}; for (const f of ['index.html', 'app.js', 'style.css', 'layers.json', 'data/buildings.json', 'data/transit.json', 'vendor/maplibre-gl.mjs', 'vendor/maplibre-gl-worker.mjs', 'vendor/maplibre-gl.css', 'vendor/maplibre-LICENSE.txt']) {
  let body = readFileSync(at('public/' + f), 'utf8'); if (f === 'index.html') body = body.replace('<link rel="icon"', `<meta name="tiles" content="${tiles}">\n<link rel="icon"`);
  files['/' + f] = [TYPES[f.split('.').pop()], body, f.startsWith('vendor/') ? 604800 : 300];
}
const schedule = readFileSync(at('src/schedule.js'), 'utf8').replace(/export default/, 'const goraleighSchedule =');
const feeds = readFileSync(at('src/feeds.js'), 'utf8').replace(/^import goraleighSchedule.*$/m, '').replace(/^export /gm, '');
const code = `${schedule}\n${feeds}\nconst FILES = ${JSON.stringify(files)};
export default { fetch(request, env, ctx) {
  const { pathname } = new URL(request.url);
  if (pathname.startsWith('/api/')) return handleRequest(request, { waitUntil: (p) => ctx.waitUntil(p), adsbLolKey: env.ADSB_LOL_KEY });
  const file = Object.hasOwn(FILES, pathname) ? FILES[pathname] : pathname === '/' ? FILES['/index.html'] : null;
  const headers = { 'X-Robots-Tag': 'noindex', 'X-Content-Type-Options': 'nosniff', 'Referrer-Policy': 'strict-origin-when-cross-origin' };
  if (!file) return new Response('Not found', { status: 404, headers });
  if (request.method !== 'GET' && request.method !== 'HEAD') return new Response('Use GET', { status: 405, headers });
  return new Response(request.method === 'HEAD' ? null : file[1], { headers: { ...headers, 'Content-Type': file[0], 'Cache-Control': 'public, max-age=' + file[2] } });
} };\n`;
writeFileSync(out, code); const kb = gzipSync(code).length / 1024; console.log(`bundled ${Object.keys(files).length} files, ${Math.round(kb)} KB compressed`); if (kb > 2900) throw Error('Too big for a free Worker (3 MB)');
