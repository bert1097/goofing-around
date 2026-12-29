import * as maplibregl from './vendor/maplibre-gl.mjs';

const $ = s => document.querySelector(s);
const el = (tag, props = {}, ...kids) => { const n = Object.assign(document.createElement(tag), props); n.append(...kids.filter(k => k != null)); return n; };
const TZ = 'America/New_York', OFM = 'https://tiles.openfreemap.org';
const BOUNDS = [[-79.5, 35.2], [-77.8, 36.45]];
const EMPTY = { type: 'FeatureCollection', features: [] };
const reduced = matchMedia('(prefers-reduced-motion: reduce)').matches;
const phone = matchMedia('(max-width: 820px)');

/* ---------- what's on, kept in the address so a view can be shared ---------- */
const params = () => new URLSearchParams(location.hash.slice(1));
const setParam = (k, v) => { const p = params(); v ? p.set(k, v) : p.delete(k); history.replaceState(null, '', '#' + p.toString().replaceAll('%2C', ',').replaceAll('%2F', '/')); };
const start = params();

/* ---------- sun: the map is lit from where the sun really is ---------- */
const HOME = [-78.6391, 35.7766];
function sun(date = new Date()) {
  const r = Math.PI / 180, d = date / 864e5 - 10957.5, g = (357.529 + 0.98560028 * d) * r, q = 280.459 + 0.98564736 * d;
  const L = (q + 1.915 * Math.sin(g) + 0.02 * Math.sin(2 * g)) * r, e = 23.439 * r;
  const ra = Math.atan2(Math.cos(e) * Math.sin(L), Math.cos(L)), dec = Math.asin(Math.sin(e) * Math.sin(L));
  const H = (280.46061837 + 360.98564736629 * d + HOME[0]) * r - ra, lat = HOME[1] * r;
  return { alt: Math.asin(Math.sin(lat) * Math.sin(dec) + Math.cos(lat) * Math.cos(dec) * Math.cos(H)) / r,
    az: (Math.atan2(-Math.sin(H), Math.tan(dec) * Math.cos(lat) - Math.sin(lat) * Math.cos(H)) / r + 360) % 360 };
}

const LOOK = {
  day: { ground: '#dde4db', wood: '#bcd0b1', grass: '#cddcc3', park: '#c0d6b2', built: '#e2e4dc', water: '#8db8c9', road: '#ffffff', major: '#fff3d3', casing: '#b9c2b8', rail: '#8a938c', path: '#a9b7a4', text: '#24352d', halo: '#f4f7f2', sky: '#a9cde0', horizon: '#eef3ee', fog: '#dfe8e4', low: '#e9ddd0', mid: '#dcb79c', high: '#b8674a', top: '#7d3325', light: .42 },
  night: { ground: '#0f1a17', wood: '#12241d', grass: '#13261f', park: '#163026', built: '#14211d', water: '#0b2836', road: '#33463f', major: '#8d6c30', casing: '#0c1512', rail: '#5b6b64', path: '#26392f', text: '#d6e3dc', halo: '#0f1a17', sky: '#081317', horizon: '#24392f', fog: '#13221c', low: '#2b3f38', mid: '#4d5f4f', high: '#c79a4a', top: '#ffe0a0', light: .28 },
};
const TYPE = [['Homes', 1, '#5f9e78'], ['Commercial', 2, '#d08a3c'], ['Mobile homes', 4, '#4f8fb5'], ['Being built (2024)', 6, '#c4517a'], ['Everything else', 0, '#9aa5a0']];
let lightMode = start.get('light') || 'auto', paintMode = start.get('paint') || 'height', look = 'day';
const pickLook = () => lightMode === 'auto' ? (sun().alt > -3 ? 'day' : 'night') : lightMode;

const heightPaint = c => ['interpolate', ['linear'], ['get', 'h'], 12, c.low, 60, c.mid, 180, c.high, 420, c.top];
const typePaint = ['match', ['get', 't'], ...TYPE.slice(0, 4).flatMap(([, id, c]) => [id, c]), TYPE[4][2]];
const buildingPaint = () => paintMode === 'type' ? typePaint : paintMode === 'plain' ? LOOK[look].low : heightPaint(LOOK[look]);
const M = 0.3048;

function baseStyle() {
  const c = LOOK[look], src = { source: 'osm' }, w = (a, b, d) => ['interpolate', ['exponential', 1.6], ['zoom'], 10, a, 14, b, 18, d];
  const cls = (...k) => ['match', ['get', 'class'], k, true, false];
  const road = (id, classes, a, b, d, color, minzoom = 5) => [
    { id: id + '-case', type: 'line', ...src, 'source-layer': 'transportation', minzoom: Math.max(minzoom, 12), filter: cls(...classes), layout: { 'line-cap': 'round', 'line-join': 'round' }, paint: { 'line-color': c.casing, 'line-width': w(a + .6, b + 1.6, d + 4) } },
    { id, type: 'line', ...src, 'source-layer': 'transportation', minzoom, filter: cls(...classes), layout: { 'line-cap': 'round', 'line-join': 'round' }, paint: { 'line-color': color, 'line-width': w(a, b, d) } }];
  const label = { 'text-color': c.text, 'text-halo-color': c.halo, 'text-halo-width': 1.5 }, font = ['Noto Sans Regular'];
  return [
    { id: 'ground', type: 'background', paint: { 'background-color': c.ground } },
    { id: 'built', type: 'fill', ...src, 'source-layer': 'landuse', filter: cls('residential', 'commercial', 'industrial', 'retail', 'school', 'university', 'hospital'), paint: { 'fill-color': c.built } },
    { id: 'cover', type: 'fill', ...src, 'source-layer': 'landcover', paint: { 'fill-color': ['match', ['get', 'class'], 'wood', c.wood, c.grass], 'fill-opacity': .8 } },
    { id: 'park', type: 'fill', ...src, 'source-layer': 'park', paint: { 'fill-color': c.park, 'fill-opacity': .7 } },
    { id: 'stream', type: 'line', ...src, 'source-layer': 'waterway', paint: { 'line-color': c.water, 'line-width': w(.5, 1.6, 6) } },
    { id: 'water', type: 'fill', ...src, 'source-layer': 'water', paint: { 'fill-color': c.water } },
    { id: 'runway', type: 'line', ...src, 'source-layer': 'aeroway', filter: cls('runway', 'taxiway'), paint: { 'line-color': c.rail, 'line-width': ['interpolate', ['exponential', 1.8], ['zoom'], 10, ['match', ['get', 'class'], 'runway', 2, .5], 15, ['match', ['get', 'class'], 'runway', 26, 7]] } },
    { id: 'path', type: 'line', ...src, 'source-layer': 'transportation', minzoom: 14, filter: cls('path', 'track'), paint: { 'line-color': c.path, 'line-width': w(.3, 1, 4), 'line-dasharray': [2, 1] } },
    ...road('service', ['service'], 0, .8, 8, c.road, 14),
    ...road('street', ['minor', 'tertiary'], .3, 2, 20, c.road, 11),
    ...road('avenue', ['secondary', 'primary'], .8, 3.6, 28, c.road, 9),
    ...road('highway', ['trunk', 'motorway'], 1.6, 5, 34, c.major),
    { id: 'rail', type: 'line', ...src, 'source-layer': 'transportation', minzoom: 11, filter: cls('rail', 'transit'), paint: { 'line-color': c.rail, 'line-width': w(.6, 1.6, 5), 'line-dasharray': [4, 1.5] } },
    { id: 'under', type: 'background', layout: { visibility: 'none' } },
    { id: 'street-name', type: 'symbol', ...src, 'source-layer': 'transportation_name', minzoom: 14, layout: { 'symbol-placement': 'line', 'text-field': ['get', 'name'], 'text-font': font, 'text-size': 12 }, paint: label },
    { id: 'buildings', type: 'fill-extrusion', source: 'bld', 'source-layer': 'b', minzoom: 12, paint: {
      'fill-extrusion-color': buildingPaint(), 'fill-extrusion-height': ['interpolate', ['linear'], ['zoom'], 12, 0, 13, ['*', ['coalesce', ['get', 'e'], ['get', 'h']], M]],
      'fill-extrusion-base': ['*', ['coalesce', ['get', 'm'], 0], M], 'fill-extrusion-opacity': 1, 'fill-extrusion-vertical-gradient': true } },
    { id: 'place', type: 'symbol', ...src, 'source-layer': 'place', maxzoom: 15, filter: cls('city', 'town', 'village', 'suburb', 'neighbourhood'), layout: { 'text-field': ['get', 'name'], 'text-font': font, 'text-size': ['match', ['get', 'class'], 'city', 18, 'town', 15, 12.5], 'text-max-width': 8 }, paint: label },
  ];
}
const sky = () => { const c = LOOK[look]; return { 'sky-color': c.sky, 'horizon-color': c.horizon, 'fog-color': c.fog, 'sky-horizon-blend': .6, 'horizon-fog-blend': .6, 'fog-ground-blend': .75 }; };
const light = () => { const s = sun(), up = lightMode === 'auto' || lightMode === pickLook() ? s : { az: 220, alt: 40 };
  return { anchor: 'map', position: [1.4, up.az, 90 - Math.max(12, Math.min(75, up.alt))], intensity: LOOK[look].light, color: look === 'day' ? (s.alt < 10 && lightMode === 'auto' ? '#ffd9b0' : '#ffffff') : '#cfe0ff' }; };

look = pickLook(); document.documentElement.dataset.light = look;
const map = new maplibregl.Map({
  container: 'map', hash: 'map', center: HOME, zoom: phone.matches ? 14.6 : 15.2, pitch: 62, bearing: -18, maxPitch: 80, minZoom: 9,
  maxBounds: BOUNDS, attributionControl: false, canvasContextAttributes: { antialias: true },
  style: { version: 8, glyphs: OFM + '/fonts/{fontstack}/{range}.pbf', sources: {
    osm: { type: 'vector', url: OFM + '/planet', attribution: '© OpenStreetMap, OpenFreeMap' },
    bld: { type: 'vector', tiles: [new URL($('meta[name=tiles]')?.content ?? 'tiles/b/', location.href.split('#')[0]).href + '{z}/{x}/{y}.pbf'], minzoom: 12, maxzoom: 14, bounds: [-78.96, 35.55, -78.37, 36.07], attribution: 'Buildings: City of Raleigh' },
  }, layers: baseStyle(), sky: sky(), light: light() },
});
map.addControl(new maplibregl.NavigationControl({ visualizePitch: true }), 'top-right');
map.addControl(new maplibregl.GeolocateControl({ trackUserLocation: true }), 'top-right');
map.addControl(new maplibregl.AttributionControl({ compact: true }), 'bottom-right');
if (phone.matches) map.once('load', () => $('.maplibregl-ctrl-attrib')?.classList.remove('maplibregl-compact-show'));
map.on('error', e => console.warn(e.error?.message ?? e));
window.raleigh = map;
const pad = () => map.setPadding({ left: phone.matches ? 0 : 370, top: 0, right: 0, bottom: phone.matches ? 60 : 0 }); pad(); phone.addEventListener('change', pad);

function relight() {
  const next = pickLook();
  if (next !== look) { look = next; document.documentElement.dataset.light = look;
    for (const l of baseStyle()) for (const [k, v] of Object.entries(l.paint ?? {})) map.setPaintProperty(l.id, k, v);
    map.setSky(sky()); restyleLive(); }
  map.setPaintProperty('buildings', 'fill-extrusion-color', buildingPaint()); map.setLight(light()); legend();
}

/* ---------- info card ---------- */
const esriDate = v => new Date(v).toLocaleDateString('en-US', { timeZone: TZ, month: 'short', day: 'numeric', year: 'numeric' });
const ago = t => { if (!t) return 'unknown'; const s = Math.max(0, (Date.now() - new Date(t)) / 1000); return s < 90 ? Math.round(s) + ' sec ago' : s < 5400 ? Math.round(s / 60) + ' min ago' : s < 129600 ? Math.round(s / 3600) + ' hr ago' : esriDate(new Date(t)); };
const num = v => Number(v).toLocaleString('en-US');
const closeCard = () => { $('#card').hidden = true; map.getSource('route')?.setData(EMPTY); };
function card(title, kind, rows, action) {
  const dl = el('dl'); for (const [k, v] of rows) if (v != null && v !== '' && v !== ' ') dl.append(el('dt', { textContent: k }), el('dd', {}, linkify(v)));
  const x = el('button', { className: 'x', textContent: '×', onclick: closeCard }); x.setAttribute('aria-label', 'Close');
  $('#card').replaceChildren(x, el('h3', { textContent: title }), el('p', { className: 'kind', textContent: kind }), dl, action ? el('button', { className: 'go', textContent: action[0], onclick: action[1] }) : '');
  $('#card').hidden = false;
}
const linkify = v => { const s = String(v); return /^https?:\/\/\S+$/.test(s) ? el('a', { href: s, target: '_blank', rel: 'noopener noreferrer', textContent: s.replace(/^https?:\/\/(www\.)?/, '').slice(0, 40) }) : s; };

/* ---------- live feeds ---------- */
const LIVE = {
  buses: { label: 'Buses', color: '#d9480f', every: 15, on: true, about: 'GoRaleigh and GoTriangle' },
  trains: { label: 'Trains', color: '#1c6fb8', every: 60, on: true, about: 'Amtrak through Raleigh' },
  flights: { label: 'Flights', color: '#7b4bb3', every: 20, on: true, about: 'Around RDU, at their real altitude' },
  radar: { label: 'Rain radar', color: '#2f8f5b', every: 300, on: false, about: 'NEXRAD, refreshed every 5 minutes' },
  gauges: { label: 'Stream gauges', color: '#0f8a9d', every: 600, on: false, about: 'Creek and river levels from USGS' },
};
const wanted = start.has('live') ? start.get('live').split(',') : null;
for (const [k, f] of Object.entries(LIVE)) if (wanted) f.on = wanted.includes(k);
const movers = { buses: new Map(), trains: new Map(), flights: new Map() };
let following = null;

const api = async feed => { const r = await fetch('api/' + feed, { signal: AbortSignal.timeout(20000) }); const type = r.headers.get('content-type') ?? '';
  if (!type.includes('json')) throw Error('Live feeds are not running here'); const j = await r.json(); if (!r.ok) throw Error(j.error || 'Not available'); return j; };

function liveRows() {
  $('#live').replaceChildren(...Object.entries(LIVE).map(([k, f]) => {
    f.note = el('small', { textContent: f.about }); f.num = el('b'); f.box = el('input', { type: 'checkbox', checked: f.on, onchange: e => { f.on = e.target.checked; showLive(k); setParam('live', Object.keys(LIVE).filter(n => LIVE[n].on).join(',') || 'none'); if (f.on) pull(k); else if (following?.feed === k) stopFollow(); } });
    f.box.style.setProperty('--c', f.color); return el('li', {}, el('label', { className: 'row' }, f.box, el('span', {}, f.label, f.note), f.num)); }));
}
const liveLayers = { buses: ['buses-dot', 'buses-3d', 'buses-tag'], trains: ['trains-dot', 'trains-3d', 'trains-tag'], flights: ['flights-pole', 'flights-dot', 'flights-3d', 'flights-tag'], radar: ['radar'], gauges: ['gauges', 'gauges-tag'] };
const showLive = k => liveLayers[k].forEach(id => map.getLayer(id) && map.setLayoutProperty(id, 'visibility', LIVE[k].on ? 'visible' : 'none'));

const onMap = ([x, y]) => x > BOUNDS[0][0] && x < BOUNDS[1][0] && y > BOUNDS[0][1] && y < BOUNDS[1][1];
async function pull(k) {
  const f = LIVE[k]; clearTimeout(f.timer); if (!f.on) return; f.timer = setTimeout(() => pull(k), f.every * 1000);
  if (document.hidden && f.at) return;
  if (k === 'radar') { map.getSource('radar')?.setTiles([radarUrl()]); f.at = Date.now(); return; }
  try {
    const j = await api(k); f.at = Date.now(); const all = j.features.filter(x => x.geometry), feats = all.filter(x => onMap(x.geometry.coordinates) && !(k === 'flights' && Date.now() - new Date(x.properties.ts) > 3e5));
    if (movers[k]) ingest(k, feats); else map.getSource(k)?.setData({ type: 'FeatureCollection', features: feats });
    f.num.textContent = feats.length; f.note.className = j.stale || j.error ? 'bad' : '';
    f.total = all.length; f.note.textContent = k === 'flights' && all.length && !feats.length ? 'Waiting for fresh positions' : j.stale ? `Source is behind: last update ${ago(j.updated)}` : j.error ? j.error : `${k === 'trains' && all.length > feats.length ? `${all.length - feats.length} more outside this map` : f.about}. Updated ${ago(j.updated)}`;
  } catch (e) { f.note.className = 'bad'; f.note.textContent = e.name === 'TimeoutError' ? 'No answer from the source. Trying again soon.' : k === 'flights' && /rate limit|HTTP 403/.test(e.message) ? 'No flight data right now. The free sources are at their limit.' : e.message; if (!f.at || Date.now() - f.at > 6e5) { f.num.textContent = ''; movers[k]?.clear(); } }
}

/* Positions glide between reported fixes. Planes and trains carry on at their reported speed for a short while; then they wait for the next fix. */
const COAST = { buses: 0, trains: 45, flights: 90 };
const moveOn = ([lon, lat], bearing, metres) => { const b = bearing * Math.PI / 180; return [lon + metres * Math.sin(b) / (111320 * Math.cos(lat * Math.PI / 180)), lat + metres * Math.cos(b) / 110540]; };
const metresBetween = (a, b) => Math.hypot((a[0] - b[0]) * 90300, (a[1] - b[1]) * 110540);
function ingest(k, feats) {
  const seen = new Set(), now = performance.now();
  for (const { geometry: { coordinates: p }, properties: q } of feats) {
    const id = String(q.id ?? q.vehicle ?? q.number ?? q.callsign); seen.add(id);
    const old = movers[k].get(id), here = old ? place(k, old, now) : p, far = metresBetween(here, p) > (k === 'flights' ? 60000 : 3000);
    const dir = q.bearing ?? q.track ?? q.heading ?? (old && metresBetween(old.to, p) > 15 ? Math.atan2((p[0] - old.to[0]) * .81, p[1] - old.to[1]) * 180 / Math.PI : old?.dir ?? 0);
    const mps = k === 'flights' ? (q.onGround ? 0 : (q.speedKt ?? 0) * .5144) : k === 'trains' ? (q.speedMph ?? 0) * .447 : 0;
    movers[k].set(id, { id, from: far ? p : here, to: p, t0: now, glide: k === 'buses' ? 12000 : 3000, mps, dir: compass(dir), props: q });
  }
  for (const id of movers[k].keys()) if (!seen.has(id)) { movers[k].delete(id); if (following?.feed === k && following.id === id) stopFollow(); }
  draw(true);
}
const COMPASS = { N: 0, NE: 45, E: 90, SE: 135, S: 180, SW: 225, W: 270, NW: 315 };
const compass = d => typeof d === 'string' ? COMPASS[d] ?? 0 : Number(d) || 0;
function place(k, v, now) {
  const t = Math.min(1, (now - v.t0) / v.glide), e = t * t * (3 - 2 * t), ahead = v.mps * Math.min(COAST[k], (now - v.t0) / 1000);
  const to = ahead ? moveOn(v.to, v.dir, ahead) : v.to; return [v.from[0] + (to[0] - v.from[0]) * e, v.from[1] + (to[1] - v.from[1]) * e];
}
const shape = (at, dir, pts) => { const r = dir * Math.PI / 180, s = Math.sin(r), c = Math.cos(r), kx = 111320 * Math.cos(at[1] * Math.PI / 180);
  return pts.map(([x, y]) => [at[0] + (x * c + y * s) / kx, at[1] + (y * c - x * s) / 110540]); };
const box = (w, l, y = 0) => [[-w / 2, y - l / 2], [w / 2, y - l / 2], [w / 2, y + l / 2], [-w / 2, y + l / 2], [-w / 2, y - l / 2]];
const PLANE = [[0, 20], [2, 14], [2, 5], [19, -4], [19, -7], [2, -3], [1.4, -13], [7, -17], [7, -19], [0, -17], [-7, -19], [-7, -17], [-1.4, -13], [-2, -3], [-19, -7], [-19, -4], [-2, 5], [-2, 14], [0, 20]];
const poly = (ring, properties) => ({ type: 'Feature', geometry: { type: 'Polygon', coordinates: [ring] }, properties });
let lastDraw = 0;
function draw(force) {
  const now = performance.now(); if (!force && now - lastDraw < (following ? 30 : 80)) return; lastDraw = now;
  const z = map.getZoom(), grow = Math.max(1, 2 ** (17 - z));
  for (const k of ['buses', 'trains', 'flights']) {
    if (!LIVE[k].on || !map.getSource(k)) continue; const pts = [], solid = [];
    for (const v of movers[k].values()) {
      const at = place(k, v, now), p = v.props, base = { fid: v.id, feed: k, color: k === 'buses' && p.color && !/^#?f[0-9a-f]f[0-9a-f]f/i.test(p.color) ? '#' + String(p.color).replace('#', '') : LIVE[k].color }; v.at = at;
      if (k === 'buses') { const g = Math.min(grow, 7); base.tag = String(p.route ?? 'GoT'); solid.push(poly(shape(at, v.dir, box(2.6 * g, 12 * g)), { ...base, b: 0, h: 3.2 * g })); }
      if (k === 'trains') { const g = Math.min(grow, 6); base.tag = `${p.route} ${p.number}`; for (let i = 0; i < 5; i++) solid.push(poly(shape(at, v.dir, box(3.2 * g, 24 * g, -i * 26 * g)), { ...base, b: 0, h: 4.6 * g })); }
      if (k === 'flights') { const g = Math.min(grow, 26), alt = p.onGround ? 0 : (p.altFt ?? 0) * M; v.alt = alt; base.tag = p.callsign || p.reg || ''; solid.push(poly(shape(at, v.dir, PLANE.map(([x, y]) => [x * g, y * g])), { ...base, b: alt, h: alt + 4 * g }));
        if (alt > 60) solid.push(poly(shape(at, 0, box(1.6 * g, 1.6 * g)), { ...base, pole: 1, b: 0, h: alt })); }
      pts.push({ type: 'Feature', geometry: { type: 'Point', coordinates: at }, properties: base });
    }
    map.getSource(k).setData({ type: 'FeatureCollection', features: pts }); map.getSource(k + '-3d').setData({ type: 'FeatureCollection', features: solid });
  }
}
let camDir = null;
function frame() {
  requestAnimationFrame(frame); if (document.hidden) return; draw();
  if (!following) return; const v = movers[following.feed].get(following.id); if (!v?.at) return;
  const turn = ((v.dir - camDir + 540) % 360) - 180; camDir = (camDir + turn * .04 + 360) % 360;
  const air = following.feed === 'flights' && v.alt > 60; if (map.getCenterClampedToGround() === air) map.setCenterClampedToGround(!air);
  map.jumpTo({ center: v.at, bearing: camDir, ...(air ? { elevation: v.alt } : {}) }, { follow: true });
}
function follow(feed, id) {
  const v = movers[feed].get(id); if (!v) return; following = null; const to = { center: v.at ?? v.to, zoom: feed === 'flights' ? 15 : feed === 'trains' ? 16 : 17.8, pitch: 70, bearing: v.dir };
  map.flyTo({ ...to, duration: reduced ? 0 : 2200 }, { follow: true }); camDir = v.dir;
  map.once('moveend', () => { following = { feed, id }; });
  $('#follow span').textContent = 'Riding along with ' + title(feed, v.props); $('#follow').hidden = false; document.body.classList.add('following'); $('#panel').classList.remove('open'); $('#grip').setAttribute('aria-expanded', 'false');
}
function stopFollow() { following = null; $('#follow').hidden = true; document.body.classList.remove('following'); if (!map.getCenterClampedToGround()) map.setCenterClampedToGround(true); }
$('#follow button').onclick = stopFollow;
for (const ev of ['dragstart', 'wheel', 'touchmove']) map.on(ev, e => { if (e.originalEvent && following) stopFollow(); });

const title = (k, p) => k === 'buses' ? `${p.agency ?? ''} ${p.route ?? 'bus'}`.trim() : k === 'trains' ? `${p.route} ${p.number}` : p.callsign || p.reg || 'aircraft';
function moverCard(k, id) {
  const v = movers[k].get(id), p = v?.props; if (!p) return; const go = ['Ride along', () => follow(k, id)];
  if (k === 'buses') { showRoute(p); card(p.route ? `Route ${p.route}${p.routeName ? ', ' + p.routeName : ''}` : `${p.agency} bus`, `${p.agency ?? ''} bus ${p.vehicle ?? ''}`, [['Route', p.route ? null : 'Not given in the live feed'], ['Toward', nice(p.headsign)], ['Speed', p.speedMph != null ? Math.round(p.speedMph) + ' mph' : null], ['Schedule', p.delayMin == null ? null : Math.abs(p.delayMin) < 1.5 ? 'On time' : `${Math.round(Math.abs(p.delayMin))} min ${p.delayMin > 0 ? 'late' : 'early'}`], ['Position from', ago(p.ts)]], go); }
  if (k === 'trains') card(`${p.route} ${p.number}`, 'Amtrak', [['From', p.from], ['To', p.to], [p.atStop ? 'At' : 'Next stop', p.nextStop], ['Arrives', clockTime(p.eta)], [p.raleighDeparted ? 'Left Raleigh' : 'Due in Raleigh', clockTime(p.raleighTime)], ['Speed', p.speedMph != null ? Math.round(p.speedMph) + ' mph' : null], ['Status', p.status], ['Position from', ago(p.ts)]], go);
  if (k === 'flights') card(p.callsign || p.reg || 'Aircraft', [p.type, p.reg].filter(Boolean).join(' '), [['Altitude', p.onGround ? 'On the ground' : num(p.altFt ?? 0) + ' ft'], ['Speed', p.speedKt != null ? Math.round(p.speedKt * 1.151) + ' mph' : null], ['Climb', p.vertRate ? `${p.vertRate > 0 ? 'Climbing' : 'Descending'} ${num(Math.abs(p.vertRate))} ft/min` : null], ['Position from', ago(p.ts)]], go);
}
let transit; const showRoute = async p => { transit ??= fetch('data/transit.json').then(r => r.json()).catch(() => null); const t = await transit, r = p.agency === 'GoRaleigh' && t?.routes.find(r => String(r.id) === String(p.routeId));
  map.getSource('route')?.setData(r ? { type: 'Feature', properties: {}, geometry: { type: 'MultiLineString', coordinates: r.shapes } } : EMPTY); if (r) map.setPaintProperty('route', 'line-color', /^#?f[0-9a-f]f[0-9a-f]f/i.test(r.color) ? LIVE.buses.color : '#' + r.color.replace('#', '')); };
const nice = t => t && t === t.toUpperCase() ? t.toLowerCase().replace(/(^|[\s\/(-])[a-z]/g, c => c.toUpperCase()) : t;
const clockTime = t => t && !isNaN(new Date(t)) ? new Date(t).toLocaleTimeString('en-US', { timeZone: TZ, hour: 'numeric', minute: '2-digit' }) : t;

const radarUrl = () => `https://mesonet.agron.iastate.edu/cache/tile.py/1.0.0/nexrad-n0q-900913/{z}/{x}/{y}.png?t=${Math.floor(Date.now() / 3e5)}`;
function addLive() {
  const c = LOOK[look], tag = (id, source, extra = {}) => ({ id, type: 'symbol', source, layout: { 'text-field': ['get', 'tag'], 'text-font': ['Noto Sans Bold'], 'text-size': 13, 'text-offset': [0, -1.5], 'text-allow-overlap': false, ...extra }, paint: { 'text-color': c.text, 'text-halo-color': c.halo, 'text-halo-width': 2 } });
  map.addSource('radar', { type: 'raster', tiles: [radarUrl()], tileSize: 256, maxzoom: 9, attribution: 'Radar: NWS via Iowa State' });
  map.addLayer({ id: 'radar', type: 'raster', source: 'radar', paint: { 'raster-opacity': .6 } }, 'buildings');
  map.addSource('route', { type: 'geojson', data: EMPTY }); map.addLayer({ id: 'route', type: 'line', source: 'route', layout: { 'line-join': 'round', 'line-cap': 'round' }, paint: { 'line-color': '#d9480f', 'line-width': 5, 'line-opacity': .8 } }, 'under');
  for (const k of ['buses', 'trains', 'flights']) {
    map.addSource(k, { type: 'geojson', data: EMPTY }); map.addSource(k + '-3d', { type: 'geojson', data: EMPTY, tolerance: 0 });
    map.addLayer({ id: k + '-dot', type: 'circle', source: k, paint: { 'circle-pitch-alignment': 'map', 'circle-color': ['get', 'color'], 'circle-stroke-color': '#fff', 'circle-stroke-width': 1.5, 'circle-radius': k === 'flights' ? 4 : ['interpolate', ['linear'], ['zoom'], 10, 4, 14, 7], 'circle-opacity': k === 'flights' ? .5 : ['interpolate', ['linear'], ['zoom'], 14, 1, 15, 0], 'circle-stroke-opacity': k === 'flights' ? .5 : ['interpolate', ['linear'], ['zoom'], 14, 1, 15, 0] } });
    const ex = { 'fill-extrusion-color': ['get', 'color'], 'fill-extrusion-base': ['get', 'b'], 'fill-extrusion-height': ['get', 'h'] };
    if (k === 'flights') map.addLayer({ id: 'flights-pole', type: 'fill-extrusion', source: 'flights-3d', filter: ['has', 'pole'], paint: { ...ex, 'fill-extrusion-opacity': .3 } });
    map.addLayer({ id: k + '-3d', type: 'fill-extrusion', source: k + '-3d', minzoom: k === 'flights' ? 9 : 13.5, filter: ['!', ['has', 'pole']], paint: ex });
    map.addLayer(tag(k + '-tag', k));
  }
  map.addSource('gauges', { type: 'geojson', data: EMPTY });
  map.addLayer({ id: 'gauges', type: 'circle', source: 'gauges', paint: { 'circle-radius': 7, 'circle-color': LIVE.gauges.color, 'circle-stroke-color': '#fff', 'circle-stroke-width': 2 } });
  map.addLayer({ ...tag('gauges-tag', 'gauges'), minzoom: 11 }); map.setLayoutProperty('gauges-tag', 'text-field', ['case', ['has', 'stageFt'], ['concat', ['to-string', ['get', 'stageFt']], ' ft'], '']);
  Object.keys(LIVE).forEach(showLive);
}
function restyleLive() { for (const id of ['buses-tag', 'trains-tag', 'flights-tag', 'gauges-tag']) if (map.getLayer(id)) { map.setPaintProperty(id, 'text-color', LOOK[look].text); map.setPaintProperty(id, 'text-halo-color', LOOK[look].halo); } }

/* ---------- weather and alerts ---------- */
async function weather() {
  setTimeout(weather, 6e5);
  try { const j = await api('weather'), p = j.features[0]?.properties; if (p) { $('#wx').textContent = [p.tempF != null ? Math.round(p.tempF) + '°' : null, p.text, p.windMph != null ? `wind ${Math.round(p.windMph)} mph` : null].filter(Boolean).join(', '); $('#wx').hidden = false; } } catch { $('#wx').hidden = true; }
  try { const j = await api('alerts'), list = j.features.map(f => f.properties);
    $('#alerts').hidden = !list.length; $('#alerts').replaceChildren(...list.map(p => el('details', {}, el('summary', { textContent: p.event ?? p.headline }), el('p', { textContent: p.headline ?? '' }), el('p', { textContent: (p.description ?? '').slice(0, 900) })))); } catch { $('#alerts').hidden = true; }
}
const tick = () => { const n = new Date(); $('#clock').textContent = n.toLocaleString('en-US', { timeZone: TZ, weekday: 'short', hour: 'numeric', minute: '2-digit' }); };

/* ---------- city layers ---------- */
const HUES = ['#c2410c', '#1d6fb8', '#2e7d4f', '#8a4fb0', '#b7791f', '#0e8a94', '#b83268', '#5b6bc0', '#6b7f2a', '#a0522d'];
let catalog = []; const loaded = new Map();
const lid = l => 'city-' + l.id;
const esriQuery = (l, extra) => `${l.url}/query?` + new URLSearchParams({ where: l.where || '1=1', outFields: [...new Set([l.titleField, ...(l.fields ?? []).map(f => f[0])].filter(Boolean))].join(','), outSR: 4326, f: 'geojson', geometryPrecision: 6, ...extra });
async function fetchLayer(l, signal) {
  const get = async extra => { const r = await fetch(esriQuery(l, extra), { signal }); const j = await r.json(); if (j.error || !j.features) throw Error('The city server returned an error'); return j; };
  if (l.minzoom) { const b = map.getBounds(), pad = .002; const j = await get({ geometry: [b.getWest() - pad, b.getSouth() - pad, b.getEast() + pad, b.getNorth() + pad].map(n => n.toFixed(5)).join(), geometryType: 'esriGeometryEnvelope', inSR: 4326, spatialRel: 'esriSpatialRelIntersects', resultRecordCount: 2000 }); return { feats: j.features, more: !!(j.properties?.exceededTransferLimit ?? j.exceededTransferLimit) }; }
  const feats = []; for (let i = 0; i < 8; i++) { const j = await get({ resultOffset: feats.length, ...(l.geom === 'point' ? {} : { maxAllowableOffset: 0.00002 }) }); feats.push(...j.features); if (!(j.properties?.exceededTransferLimit ?? j.exceededTransferLimit) || !j.features.length) return { feats, more: false }; }
  return { feats, more: true };
}
function addCity(l) {
  const id = lid(l), color = l.color; map.addSource(id, { type: 'geojson', data: EMPTY, generateId: true, attribution: l.url.includes('v400IkDOw1ad7Yad') ? 'City of Raleigh' : 'Wake County' });
  const ids = []; const add = (layer, before) => { map.addLayer({ source: id, ...layer }, before); ids.push(layer.id); };
  if (l.geom === 'polygon') { add({ id, type: 'fill', paint: { 'fill-color': color, 'fill-opacity': .22 } }, 'under'); add({ id: id + '-edge', type: 'line', paint: { 'line-color': color, 'line-width': 2 } }, 'under'); }
  else if (l.geom === 'line') add({ id, type: 'line', layout: { 'line-cap': 'round', 'line-join': 'round' }, paint: { 'line-color': color, 'line-width': ['interpolate', ['linear'], ['zoom'], 10, 2, 16, 6] } }, 'under');
  else add({ id, type: 'circle', paint: { 'circle-color': color, 'circle-stroke-color': '#fff', 'circle-stroke-width': 1.2, 'circle-radius': ['interpolate', ['linear'], ['zoom'], 10, 3, 15, 6.5, 18, 9] } }, 'buses-dot');
  loaded.set(l.id, { l, ids });
}
// Drop mis-mapped points, and round sensitive ones (police, fire) to about 100 m so a dot never marks a front door.
const tidy = (l, feats) => feats.filter(f => f.geometry && (f.geometry.type !== 'Point' || onMap(f.geometry.coordinates))).map(f => l.blur && f.geometry.type === 'Point' ? { ...f, geometry: { type: 'Point', coordinates: f.geometry.coordinates.map(n => Math.round(n * 1000) / 1000) } } : f);
async function refresh(l) {
  const s = loaded.get(l.id); if (!s) return; s.ctl?.abort(); s.ctl = new AbortController(); const say = (t, bad) => { for (const n of document.querySelectorAll(`[data-note="${l.id}"]`)) { n.textContent = t; n.className = bad ? 'bad' : ''; } };
  if (l.minzoom && map.getZoom() < l.minzoom) { map.getSource(lid(l)).setData(EMPTY); return say('Zoom in to see these'); }
  say('Loading'); try { const { feats: raw, more } = await fetchLayer(l, s.ctl.signal); if (!loaded.has(l.id)) return; const feats = tidy(l, raw); map.getSource(lid(l)).setData({ type: 'FeatureCollection', features: feats }); say(!feats.length ? (l.minzoom ? 'None in this view' : 'None right now') : `${num(feats.length)}${more ? ' shown, zoom in for the rest' : l.minzoom ? ' in this view' : ' on the map'}`); }
  catch (e) { if (e.name !== 'AbortError') say(e.message === 'Failed to fetch' ? 'Could not reach the city server' : e.message, true); }
}
function toggle(l, on) {
  if (on && !loaded.has(l.id)) { addCity(l); refresh(l); } else if (!on && loaded.has(l.id)) { const s = loaded.get(l.id); s.ctl?.abort(); s.ids.forEach(i => map.removeLayer(i)); map.removeSource(lid(l)); loaded.delete(l.id); }
  for (const b of document.querySelectorAll(`[data-layer="${l.id}"]`)) b.checked = on; setParam('on', [...loaded.keys()].join(',')); activeList();
}
const about = l => [l.count ? num(l.count) : null, l.updated ? 'updated ' + new Date(l.updated + 'T12:00').toLocaleDateString('en-US', { month: 'short', year: 'numeric' }) : null].filter(Boolean).join(', ');
function layerRow(l) { const b = el('input', { type: 'checkbox', checked: loaded.has(l.id), onchange: e => toggle(l, e.target.checked) }); b.dataset.layer = l.id; b.style.setProperty('--c', l.color); return el('label', { className: 'row' }, b, el('span', {}, l.label, el('small', { textContent: [about(l), l.note].filter(Boolean).join('. ') }))); }
function activeList() { $('#active').replaceChildren(...[...loaded.values()].map(({ l }) => { const row = layerRow(l), n = row.querySelector('small'); n.dataset.note = l.id; n.textContent = document.querySelector(`#active [data-note="${l.id}"]`)?.textContent ?? ''; return row; })); }
function groupList(q = '') {
  const hit = catalog.filter(l => !q || (l.label + ' ' + l.group + ' ' + (l.note ?? '')).toLowerCase().includes(q)), groups = Map.groupBy ? Map.groupBy(hit, l => l.group) : hit.reduce((m, l) => m.set(l.group, [...(m.get(l.group) ?? []), l]), new Map());
  $('#groups').replaceChildren(...(hit.length ? [...groups].map(([g, ls]) => el('details', { open: !!q }, el('summary', {}, g + ' ', el('small', { textContent: ls.length })), ...ls.map(layerRow))) : [el('p', { textContent: `No layer matches “${q}”.` })]));
}
async function city() {
  try { catalog = await (await fetch('layers.json')).json(); } catch { $('#groups').textContent = 'The layer list did not load. Refresh to try again.'; return; }
  const groups = [...new Set(catalog.map(l => l.group))], n = {}; for (const l of catalog) { const g = groups.indexOf(l.group); n[g] = (n[g] ?? 0) + 1; l.color = HUES[(g + n[g] - 1) % HUES.length]; }
  $('#lcount').textContent = catalog.length; groupList(); for (const id of (start.get('on') ?? '').split(',')) { const l = catalog.find(x => x.id === id); if (l) toggle(l, true); }
}
$('#find').oninput = e => groupList(e.target.value.trim().toLowerCase());
let settle; map.on('moveend', () => { if (following) return; clearTimeout(settle); settle = setTimeout(() => { for (const { l } of loaded.values()) if (l.minzoom) refresh(l); }, 350); });

/* ---------- clicks ---------- */
const val = (k, v, codes) => v == null ? null : codes?.[v] ? codes[v] : typeof v === 'number' && (v > 1e11 || (Math.abs(v) > 1e8 && /date|time|work_will|resolved_at/i.test(k))) ? esriDate(v) : typeof v === 'number' ? (/year|yr/i.test(k) ? v : num(Math.round(v * 100) / 100)) : /^\d{4}-\d\d-\d\dT/.test(v) ? esriDate(v) : v;
map.on('click', e => {
  const r = phone.matches ? 12 : 5, hits = map.queryRenderedFeatures([[e.point.x - r, e.point.y - r], [e.point.x + r, e.point.y + r]]);
  const mover = hits.find(h => h.properties.fid && movers[h.properties.feed]); if (mover) return moverCard(mover.properties.feed, mover.properties.fid);
  const g = hits.find(h => h.layer.id === 'gauges'); if (g) { const p = g.properties; return card(p.name, 'USGS stream gauge', [['Water level', p.stageFt != null ? p.stageFt + ' ft' : null], ['Flow', p.flowCfs != null ? num(p.flowCfs) + ' cubic ft/sec' : null], ['Trend', p.trend], ['Measured', ago(p.ts)]]); }
  const cities = hits.filter(h => h.source?.startsWith?.('city-')), c = cities.find(h => h.geometry.type.includes('Point')) ?? cities.find(h => h.geometry.type.includes('Line'));
  const exact = map.queryRenderedFeatures(e.point), b = exact.find(h => h.layer.id === 'buildings'), area = exact.find(h => h.source?.startsWith?.('city-'));
  const show = c ?? (b ? null : area); if (show) { const l = loaded.get(show.source.slice(5)).l, p = show.properties; return card(String((l.titleField && val(l.titleField, p[l.titleField], l.codes?.[l.titleField])) || l.label), l.label, [...(l.fields ?? []).filter(f => f[0] !== l.titleField).map(([k, name]) => [name, val(k, p[k], l.codes?.[k])]), ['Layer updated', l.updated ? esriDate(l.updated + 'T12:00') : null]]); }
  if (b) { const p = b.properties, city = p.s === 1; return card(`${num(p.h)} ft tall`, city ? 'Measured by LiDAR, 2024' : p.t === 8 ? 'Tower height from OpenStreetMap' : 'From OpenStreetMap, height may be a guess', city ? [['Type', { 1: 'Residential', 2: 'Commercial', 3: 'Canopy', 4: 'Mobile home', 5: 'Greenhouse', 6: 'Under construction in 2024', 7: 'Silo' }[p.t]], ['Roof', ['Flat', 'Gabled', 'Hipped'][p.r]], ['Footprint', num(p.a) + ' sq ft']] : []); }
  closeCard();
});

/* ---------- panel ---------- */
const PLACES = [['Downtown', HOME, 15.6, 62, -18], ['State Capitol', [-78.6391, 35.7804], 17, 60, 180], ['Dix Park', [-78.6589, 35.7713], 15.4, 66, 62], ['NC State', [-78.6677, 35.7862], 15.7, 60, 20], ['North Hills', [-78.6408, 35.8376], 15.8, 62, -30], ['Union Station', [-78.6476, 35.7776], 16.6, 62, 85], ['Lenovo Center', [-78.7219, 35.8033], 15.8, 60, 30], ['RDU Airport', [-78.7873, 35.8776], 13.8, 62, 45], ['Lake Johnson', [-78.7137, 35.7620], 15, 62, 10], ['Whole county', [-78.65, 35.80], 10.6, 35, 0]];
$('#places').append(...PLACES.map(([name, center, zoom, pitch, bearing]) => el('button', { textContent: name, onclick: () => { stopFollow(); sheet(false); map.flyTo({ center, zoom, pitch, bearing, duration: reduced ? 0 : 2600 }); } })));
const sheet = open => { $('#panel').classList.toggle('open', open); $('#grip').setAttribute('aria-expanded', open); };
$('#grip').onclick = () => sheet(!$('#panel').classList.contains('open'));
function seg(node, options, get, set) { const paint = () => [...node.children].forEach((b, i) => b.setAttribute('aria-pressed', options[i][0] === get())); node.replaceChildren(...options.map(([v, t]) => el('button', { textContent: t, onclick: () => { set(v); paint(); } }))); paint(); }
seg($('#paint'), [['height', 'Height'], ['type', 'Use'], ['plain', 'Plain']], () => paintMode, v => { paintMode = v; setParam('paint', v === 'height' ? '' : v); relight(); });
seg($('#light'), [['auto', 'Real time'], ['day', 'Day'], ['night', 'Night']], () => lightMode, v => { lightMode = v; setParam('light', v === 'auto' ? '' : v); relight(); });
function legend() { const c = LOOK[look], items = paintMode === 'type' ? TYPE.map(([n, , col]) => [n, col]) : paintMode === 'height' ? [['1 story', c.low], ['60 ft', c.mid], ['180 ft', c.high], ['400 ft and up', c.top]] : [];
  $('#legend').replaceChildren(...items.map(([n, col]) => { const i = el('i'); i.style.background = col; return el('span', {}, i, n); })); }
async function sources() {
  let b = {}; try { b = await (await fetch('data/buildings.json')).json(); } catch {}
  $('#sources').replaceChildren(...[
    `${b.city ? num(b.city) : 'City'} building shapes and heights come from the City of Raleigh, measured by aircraft LiDAR in 2024. Anything finished since then may be missing or short.`,
    `${b.osm ? 'About ' + num(Math.round(b.osm / 1000) * 1000) + ' more' : 'More'} across the surrounding towns come from OpenStreetMap, where many heights are guesses.`,
    'Buses: GoRaleigh and GoTriangle. Trains: Amtrak, via Amtraker. Flights: adsb.fi and adsb.lol, run by volunteers. Weather and alerts: National Weather Service. Streams: USGS.',
    'City layers are read straight from the City of Raleigh and Wake County open data servers when you switch them on. Each shows when its data was last updated.',
    'A hobby map. Not for emergencies or navigation.',
  ].map(t => el('p', { textContent: t })));
}

legend(); liveRows(); tick(); setInterval(tick, 1e4); setInterval(() => map.isStyleLoaded() && relight(), 12e4); sources(); weather();
map.on('load', () => { addLive(); city(); for (const k of Object.keys(LIVE)) pull(k); frame(); });
document.addEventListener('visibilitychange', () => { if (!document.hidden && map.getSource('buses')) for (const [k, f] of Object.entries(LIVE)) if (f.on && Date.now() - (f.at ?? 0) > f.every * 1000) pull(k); });
