// Builds the 3D building tiles in public/tiles/b/{z}/{x}/{y}.pbf.
//   node tools/build_buildings.mjs <folder from download_buildings.py> <osm tile cache folder>
// Needs: npm i --no-save geojson-vt vt-pbf @mapbox/vector-tile pbf
//
// Two sources, merged per zoom-14 tile:
//  - City of Raleigh COR_Buildings_Height: footprints with heights measured from 2024 LiDAR.
//    One height per footprint, so a tower on a wide podium reads as the podium.
//  - OpenStreetMap (OpenFreeMap tiles): kept outside the city's footprints, and inside them only
//    where a mapped tower stands well above the city's height (PNC Plaza is the reason).
import fs from 'node:fs'; import path from 'node:path';
import GeoJSONVT from 'geojson-vt'; import vtpbf from 'vt-pbf';
import { VectorTile } from '@mapbox/vector-tile'; import { PbfReader } from 'pbf';
const [src, cache] = process.argv.slice(2), OUT = new URL('../public/tiles/b/', import.meta.url).pathname;
const BBOX = [-78.95, 35.56, -78.38, 36.06], Z = 14, FT = 3.28084, E = 4096;
const TYPES = { RESIDENTIAL: 1, COMMERCIAL: 2, CANOPY: 3, 'MOBILE HOME': 4, GREENHOUSE: 5, 'UNDER CONSTRUCTION': 6, SILO: 7 };
const ROOF = { Flat: 0, Gable: 1, Hip: 2 };
const tx = (lon, z) => Math.floor((lon + 180) / 360 * 2 ** z);
const ty = (lat, z) => { const s = Math.sin(lat * Math.PI / 180); return Math.floor((0.5 - Math.log((1 + s) / (1 - s)) / (4 * Math.PI)) * 2 ** z); };
const ringArea = r => { let a = 0; for (let i = 0, j = r.length - 1; i < r.length; j = i++) a += (r[j][0] - r[i][0]) * (r[j][1] + r[i][1]); return a / 2; };
const inRing = (r, x, y) => { let c = false; for (let i = 0, j = r.length - 1; i < r.length; j = i++) if ((r[i][1] > y) !== (r[j][1] > y) && x < (r[j][0] - r[i][0]) * (y - r[i][1]) / (r[j][1] - r[i][1]) + r[i][0]) c = !c; return c; };

// ---- city footprints
const feats = []; const drop = { tiny: 0, low: 0, spike: 0 };
for (const f of fs.readdirSync(src).filter(f => /^p\d+\.json$/.test(f)).sort())
  for (const { attributes: a, geometry: g } of JSON.parse(fs.readFileSync(path.join(src, f)))) {
    if (!g?.rings?.length) continue;
    const m2 = a.Shape__Area * 0.658;
    let h = a.BLDGHEIGHT;
    if (m2 < 8) { drop.tiny++; continue; }
    if (h > 60 && m2 < 60 && a.DESCRIPTION !== 'SILO') { drop.spike++; h = 12; }      // tree or crane returns on a shed
    if (a.DESCRIPTION === 'RESIDENTIAL' && h > 60 && m2 < 500) { drop.spike++; h = 30; } // house under tall pines
    if (h < 7) { drop.low++; h = 9; }                                                // built after, or missed by, the flight
    const pitched = a.ROOFFORM !== 'Flat' && a.EAVEHEIGHT > 6 && a.EAVEHEIGHT < h;
    feats.push({ type: 'Feature', geometry: { type: 'Polygon', coordinates: g.rings }, properties: {
      h: Math.round(h), e: Math.round(pitched ? (a.EAVEHEIGHT + h) / 2 : h), r: ROOF[a.ROOFFORM] ?? 0, t: TYPES[a.DESCRIPTION] ?? 0, s: 1, a: Math.round(m2 * 10.764) } });
  }
console.log('city buildings', feats.length, drop);

const opts = { maxZoom: Z, indexMaxZoom: 5, indexMaxPoints: 0, tolerance: 1.5, extent: E, buffer: 32 };
const full = new GeoJSONVT({ type: 'FeatureCollection', features: feats }, opts);

// ---- OSM tiles
const x0 = tx(BBOX[0], Z), x1 = tx(BBOX[2], Z), y0 = ty(BBOX[3], Z), y1 = ty(BBOX[1], Z), jobs = [];
for (let x = x0; x <= x1; x++) for (let y = y0; y <= y1; y++) jobs.push([x, y]);
fs.mkdirSync(cache, { recursive: true });
const tpl = (await (await fetch('https://tiles.openfreemap.org/planet')).json()).tiles[0];
const q = [...jobs]; await Promise.all(Array.from({ length: 12 }, async () => { for (let j; (j = q.pop());) {
  const [x, y] = j, p = `${cache}/${x}-${y}.pbf`; if (fs.existsSync(p)) continue;
  for (let k = 0; ; k++) { try { const r = await fetch(tpl.replace('{z}', Z).replace('{x}', x).replace('{y}', y), { signal: AbortSignal.timeout(20000) }); if (!r.ok) throw Error(r.status); fs.writeFileSync(p, Buffer.from(await r.arrayBuffer())); break; } catch (e) { if (k > 3) throw e; } }
} }));

let nOsm = 0, nTower = 0, bytes = 0, files = 0; const far = [], towers = [];
const lonlat = (x, y, px, py) => { const n = 2 ** Z, lon = (x + px / E) / n * 360 - 180; return [lon, Math.atan(Math.sinh(Math.PI * (1 - 2 * (y + py / E) / n))) * 180 / Math.PI]; };
const write = (z, x, y, features) => { if (!features.length) return; const d = `${OUT}${z}/${x}`; fs.mkdirSync(d, { recursive: true });
  const b = vtpbf.fromGeojsonVt({ b: { features } }, { version: 2, extent: E }); fs.writeFileSync(`${d}/${y}.pbf`, b); bytes += b.length; files++; };
fs.rmSync(OUT, { recursive: true, force: true });
for (const [x, y] of jobs) {
  const city = full.getTile(Z, x, y)?.features ?? [], G = 1024, grid = new Uint16Array(G * G);
  for (const f of city) for (const ring of [f.geometry[0]]) {                         // height grid of city footprints
    let a = 1e9, b = 1e9, c = -1e9, d = -1e9; for (const [px, py] of ring) { a = Math.min(a, px); b = Math.min(b, py); c = Math.max(c, px); d = Math.max(d, py); }
    for (let gy = Math.max(0, b >> 2); gy <= Math.min(G - 1, d >> 2); gy++) for (let gx = Math.max(0, a >> 2); gx <= Math.min(G - 1, c >> 2); gx++)
      if (inRing(ring, gx * 4 + 2, gy * 4 + 2)) grid[gy * G + gx] = Math.max(grid[gy * G + gx], f.tags.h);
  }
  const extra = [], layer = new VectorTile(new PbfReader(fs.readFileSync(`${cache}/${x}-${y}.pbf`))).layers.building;
  for (let i = 0; i < (layer?.length ?? 0); i++) {
    const f = layer.feature(i); if (f.type !== 3 || f.properties.hide_3d) continue;
    const h = Math.round((f.properties.render_height ?? 5) * FT), base = Math.round((f.properties.render_min_height ?? 0) * FT);
    const polys = []; for (const r of f.loadGeometry().map(r => r.map(p => [p.x, p.y]))) { if (r.length < 4) continue; if (!polys.length || ringArea(r) * ringArea(polys[0][0]) > 0) polys.push([r]); else polys.at(-1).push(r); }
    for (const rings of polys) {
      const o = rings[0]; let a = 1e9, b = 1e9, c = -1e9, d = -1e9; for (const [px, py] of o) { a = Math.min(a, px); b = Math.min(b, py); c = Math.max(c, px); d = Math.max(d, py); }
      let n = 0, hit = 0, top = 0; const sx = Math.max(4, (c - a) / 12), sy = Math.max(4, (d - b) / 12);
      for (let py = b + sy / 2; py < d; py += sy) for (let px = a + sx / 2; px < c; px += sx) { if (px < 0 || py < 0 || px >= E || py >= E || !inRing(o, px, py)) continue; n++; const v = grid[(py >> 2) * G + (px >> 2)]; if (v) { hit++; top = Math.max(top, v); } }
      const home = (a + c) / 2 >= 0 && (a + c) / 2 < E && (b + d) / 2 >= 0 && (b + d) / 2 < E, covered = n && hit / n > 0.12;
      if (covered && !(h >= 100 && h > top + 30)) continue;
      if (!n && city.length) continue;                                               // sliver in the tile buffer
      const tags = { h, e: h, r: 0, t: covered ? 8 : 0, s: 2 }; if (base) tags.m = base;
      extra.push({ type: 3, geometry: rings, tags });
      if (home) { covered ? (nTower++, towers.push([h, top, ...lonlat(x, y, (a + c) / 2, (b + d) / 2).map(v => +v.toFixed(5))])) : nOsm++; 
        if (h >= 60) far.push({ type: 'Feature', properties: tags, geometry: { type: 'Polygon', coordinates: rings.map(r => r.map(([px, py]) => lonlat(x, y, px, py))) } }); }
    }
  }
  write(Z, x, y, [...city, ...extra]);
}
// ---- zoomed-out tiles: only what reads as skyline
for (const [z, keep] of [[13, p => p.h >= 38 || p.a > 9000], [12, p => p.h >= 60]]) {
  const t = new GeoJSONVT({ type: 'FeatureCollection', features: [...feats.filter(f => keep(f.properties)), ...far] }, { ...opts, maxZoom: z });
  for (let x = tx(BBOX[0], z); x <= tx(BBOX[2], z); x++) for (let y = ty(BBOX[3], z); y <= ty(BBOX[1], z); y++) write(z, x, y, t.getTile(z, x, y)?.features ?? []);
}
towers.sort((a, b) => b[0] - a[0]); console.log('osm outside city footprints', nOsm, 'towers added', nTower); console.log(towers.slice(0, 40).map(String).join('\n'));
const meta = { city: feats.length, osm: nOsm, towers: nTower, total: feats.length + nOsm, built: new Date().toISOString().slice(0, 10) };
fs.writeFileSync(new URL('../public/data/buildings.json', import.meta.url), JSON.stringify(meta)); console.log(meta, files, 'files', (bytes / 1e6).toFixed(1), 'MB');
