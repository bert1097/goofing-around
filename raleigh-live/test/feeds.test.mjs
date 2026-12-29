// Run with: npm test. Uses saved replies in fixtures/ and never touches the network.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import http from 'node:http';
import { test } from 'node:test';
import { fileURLToPath } from 'node:url';

import { createDevServer } from '../dev.mjs';
import { FEEDS, createApi, decodeGtfsRealtime, decodeTripUpdate, flightsTtl, serviceDayStart } from '../src/feeds.js';

const fixture = (name) => readFileSync(new URL(`./fixtures/${name}`, import.meta.url));
const json = (name) => JSON.parse(fixture(name));
const SAVED_AT = Date.parse('2026-12-29T18:08:50Z'); // when the fixtures were taken

// Which saved reply answers which address.
const REPLIES = {
  'gtfsrt/vehicles': () => fixture('goraleigh-vehicles.pb'),
  'gtfsrt/trips': () => fixture('goraleigh-trips.pb'),
  tripsparkhost: () => fixture('gotriangle-vehicles.pb'),
  amtraker: () => fixture('trains.json'),
  'adsb.fi': () => fixture('flights.json'),
  'adsb.lol': () => fixture('flights.json'),
  'alerts/active': () => fixture('alerts.json'),
  observations: () => fixture('observations.json'),
  forecast: () => fixture('forecast.json'),
  waterservices: () => fixture('gauges.json'),
};

// An API over the fixtures. `replies` overrides them by address; a value may be a
// function returning a body or a Response, or throwing.
function setup({ replies = {}, cache = null, at = SAVED_AT, adsbLolKey = null } = {}) {
  const calls = [];
  const clock = { now: at };
  const table = { ...REPLIES, ...replies };
  const fetch = async (url, options) => {
    calls.push({ url, options });
    const key = Object.keys(table).find((k) => url.includes(k));
    assert.ok(key, `unexpected request to ${url}`);
    const reply = await table[key]();
    return reply instanceof Response ? reply : new Response(reply);
  };
  const api = createApi({ fetch, cache, now: () => clock.now, schedule: json('schedule.json'), adsbLolKey });
  const background = [];
  const ask = async (feed, options = {}) => {
    const request = new Request(`https://map.example/api/${feed}`, options);
    const response = await api(request, { waitUntil: (p) => background.push(p) });
    const body = await response.text();
    return { response, status: response.status, body: body && JSON.parse(body) };
  };
  return { ask, calls, clock, background, settle: () => Promise.all(background), table };
}

const byId = (body) => Object.fromEntries(body.features.map((f) => [f.id, f]));
const fail = (status, headers) => () => new Response('nope', { status, headers });
const timeout = () => { throw new DOMException('too slow', 'TimeoutError'); };

function assertShape(body) {
  assert.equal(body.type, 'FeatureCollection');
  for (const key of ['updated', 'fetched', 'source', 'stale', 'error', 'features']) assert.ok(key in body, key);
  assert.equal(typeof body.stale, 'boolean');
  for (const f of body.features) {
    assert.equal(f.type, 'Feature');
    if (!f.geometry) continue;
    if (f.geometry.type !== 'Point') continue;
    const [lon, lat] = f.geometry.coordinates;
    assert.ok(lon > -180 && lon < -60 && lat > 20 && lat < 60, `${f.id} at ${lon},${lat}`);
  }
}

// ------------------------------------------------------------------------ feeds

test('every feed answers with the agreed shape', async () => {
  const { ask, calls } = setup();
  for (const feed of Object.keys(FEEDS)) {
    const { status, body, response } = await ask(feed);
    assert.equal(status, 200, feed);
    assertShape(body);
    assert.equal(body.error, null, feed);
    assert.equal(body.stale, false, feed);
    assert.ok(body.features.length > 0, feed);
    assert.match(response.headers.get('content-type'), /json/);
    assert.match(response.headers.get('cache-control'), /^public, max-age=\d+(, stale-while-revalidate=\d+)?$/);
  }
  for (const { options } of calls) {
    assert.equal(options.headers['User-Agent'], 'raleigh-live/0.1');
    assert.ok(options.signal instanceof AbortSignal, 'every upstream call has a timeout');
  }
});

test('buses: GoRaleigh joins the schedule for name, colour, headsign and delay', async () => {
  const { body } = await setup().ask('buses');
  const bus = byId(body)['GoRaleigh-2111'];
  assert.deepEqual(bus.geometry, { type: 'Point', coordinates: [-78.594467, 35.916241] });
  assert.deepEqual(bus.properties, {
    id: 'GoRaleigh-2111', agency: 'GoRaleigh', route: '25L', routeId: '25L', routeName: 'Triangle Town Link',
    color: '#563582', headsign: 'CARLOS DR', bearing: 19, speedMph: 21, delayMin: 3,
    vehicle: '2111', ts: '2026-12-29T18:08:40.000Z',
  });
  assert.equal(body.updated, '2026-12-29T18:08:45.000Z');
});

test('buses: no delay when the trip has no usable prediction', async () => {
  const buses = Object.values(byId((await setup().ask('buses')).body)).map((f) => f.properties);
  // 1920 is listed with stops marked "no data".
  assert.equal(buses.find((b) => b.vehicle === '1920').delayMin, null);
  assert.ok(buses.filter((b) => b.agency === 'GoTriangle').every((b) => b.delayMin === null));
});

test('buses: GoTriangle keeps its internal route id apart from the route number', async () => {
  const { body } = await setup().ask('buses');
  const bus = byId(body)['GoTriangle-2123'].properties;
  assert.equal(bus.route, null);
  assert.equal(bus.routeId, '3632');
  assert.equal(bus.speedMph, 62);
  assert.equal(bus.vehicle, '2123');
});

test('buses: positions over ten minutes old are dropped and counted', async () => {
  const now = await setup().ask('buses');
  assert.equal(now.body.dropped, 1); // one GoTriangle bus last heard from 11 minutes before
  assert.equal(now.body.features.length, 7);
  const later = await setup({ at: SAVED_AT + 11 * 60_000 }).ask('buses');
  assert.equal(later.body.features.length, 0);
  assert.equal(later.body.dropped, 8);
  assert.equal(later.body.stale, true);
  assert.match(later.body.error, /GoRaleigh data is 11 minutes old/);
});

test('buses: a new schedule with other trip ids still leaves route and position', async () => {
  const schedule = { routes: json('schedule.json').routes, patterns: [] };
  const api = createApi({ now: () => SAVED_AT, cache: null, schedule,
    fetch: async (url) => new Response(REPLIES[Object.keys(REPLIES).find((k) => url.includes(k))]()) });
  const body = await (await api(new Request('https://map.example/api/buses'))).json();
  const bus = byId(body)['GoRaleigh-2111'].properties;
  assert.deepEqual([bus.route, bus.routeName, bus.headsign, bus.delayMin], ['25L', 'Triangle Town Link', null, null]);
});

test('buses: one agency failing leaves the other, with the failure named', async () => {
  const { body, status } = await setup({ replies: { 'gtfsrt/vehicles': fail(503) } }).ask('buses');
  assert.equal(status, 200);
  assert.equal(body.error, 'GoRaleigh answered HTTP 503');
  assert.ok(body.features.length > 0 && body.features.every((f) => f.properties.agency === 'GoTriangle'));
});

test('buses: losing the trip feed only loses delays', async () => {
  const { body } = await setup({ replies: { 'gtfsrt/trips': timeout } }).ask('buses');
  assert.equal(body.error, 'GoRaleigh trip delays timed out');
  assert.equal(byId(body)['GoRaleigh-2111'].properties.delayMin, null);
  assert.equal(byId(body)['GoRaleigh-2111'].properties.headsign, 'CARLOS DR');
});

test('GTFS-realtime reader refuses web pages, empty and cut-off replies', () => {
  assert.throws(() => decodeGtfsRealtime(new TextEncoder().encode('<!DOCTYPE html><html></html>')));
  assert.throws(() => decodeGtfsRealtime(new Uint8Array()));
  const whole = new Uint8Array(fixture('goraleigh-vehicles.pb'));
  assert.equal(decodeGtfsRealtime(whole).entities.length, 5);
  assert.throws(() => decodeGtfsRealtime(whole.subarray(0, whole.length - 3)), /cut-off/);
});

test('GTFS-realtime reader handles negative delays', () => {
  // header { version "2.0" }, entity { trip_update { stop_time_update { arrival { delay: -60 } } } }
  const minus60 = [0xc4, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0x01];
  const wrap = (tag, body) => [tag, body.length, ...body];
  const update = wrap(0x12, wrap(0x1a, wrap(0x12, wrap(0x12, [0x08, ...minus60]))));
  const bytes = new Uint8Array([...wrap(0x0a, wrap(0x0a, [0x32, 0x2e, 0x30])), ...update]);
  assert.equal(decodeTripUpdate(decodeGtfsRealtime(bytes).entities[0].tripUpdate).stops[0].arrival.delay, -60);
});

test('service days start at local midnight, or noon minus 12 hours when clocks change', () => {
  assert.equal(new Date(serviceDayStart('20261229')).toISOString(), '2026-12-29T05:00:00.000Z');
  assert.equal(new Date(serviceDayStart('20260704')).toISOString(), '2026-07-04T04:00:00.000Z');
  assert.equal(new Date(serviceDayStart('20261101')).toISOString(), '2026-11-01T05:00:00.000Z');
  assert.equal(serviceDayStart('tomorrow'), null);
});

test('trains: keeps the ones that serve the Triangle, whatever other trains share the feed', async () => {
  const { body } = await setup().ask('trains');
  // Left out: Sunset Limited, Palmetto, a finished train, and a VIA train with a stop coded RGH.
  assert.deepEqual(Object.keys(byId(body)).sort(), ['40-29', '72-29', '75-29']);
  assert.deepEqual(byId(body)['72-29'].properties, {
    id: '72-29', number: '72', route: 'Piedmont', from: 'Charlotte', to: 'Raleigh Union', status: 'On time',
    state: 'Active', delayMin: 0, speedMph: 30, heading: 'SE', bearing: 135, nextStop: 'Cary', atStop: false,
    eta: '2026-12-29T13:26:00-05:00', raleighTime: '2026-12-29T13:39:00-05:00', raleighDeparted: false,
    ts: '2026-12-29T18:03:13.000Z',
  });
  const floridian = byId(body)['40-29'].properties;
  assert.equal(floridian.route, 'Floridian');
  assert.ok(floridian.raleighTime, 'the Floridian stops in Raleigh');
  assert.equal(byId(body)['75-29'].properties.raleighDeparted, true);
});

test('trains: one that has not reported for over two hours is dropped and counted', async () => {
  const saved = json('trains.json');
  saved['72'][0].lastValTS = '2026-12-29T10:00:00-05:00';
  const { body } = await setup({ replies: { amtraker: () => JSON.stringify(saved) } }).ask('trains');
  assert.equal(body.dropped, 1);
  assert.ok(!byId(body)['72-29']);
});

test('flights: military and privacy-flagged aircraft never appear', async () => {
  const { response, body } = await setup().ask('flights');
  assert.equal(body.hidden, 3);
  assert.equal(body.features.length, 4);
  const sent = JSON.stringify(body) + JSON.stringify([...response.headers]);
  for (const secret of ['ae0001', 'a00002', 'a00003', 'TEST01', 'TEST02', 'TEST03', 'N00002', 'N00003']) {
    assert.ok(!sent.includes(secret), secret);
  }
});

test('flights: values pass through, and gaps stay null', async () => {
  const planes = byId((await setup().ask('flights')).body);
  const [landing] = Object.values(planes).filter((f) => f.properties.callsign === 'RPA3523');
  assert.deepEqual(landing.properties, {
    id: landing.id, callsign: 'RPA3523', reg: 'N771YX', type: 'E75L', altFt: 825, speedKt: 133, track: 225,
    vertRate: -768, onGround: false, ts: '2026-12-29T18:08:53.500Z',
  });
  assert.deepEqual([planes.a00001.properties.callsign, planes.a00001.properties.track, planes.a00001.properties.vertRate],
    [null, null, -64]);
  assert.deepEqual([planes.a00004.properties.onGround, planes.a00004.properties.altFt], [true, null]);
});

test('flights: the cache time follows the requests left today', async () => {
  const ttl = (remaining, reset) => flightsTtl(new Headers({ 'x-ratelimit-remaining': remaining, 'x-ratelimit-reset': reset }));
  assert.equal(ttl(499, 86400), 180); // steady use all day stays under 500
  assert.equal(ttl(300, 21067), 75);
  assert.equal(ttl(400, 600), 60);
  assert.equal(ttl(3, 40000), 900);
  assert.equal(flightsTtl(new Headers()), 240);
  // Someone watching all day, with the count going down on each call, never runs out.
  let calls = 0;
  for (let t = 0; t < 86400; calls++) t += ttl(500 - calls, 86400 - t);
  assert.ok(calls < 500, `${calls} calls`);
});

test('alerts: only real Wake County alerts, and those without a shape are kept', async () => {
  const { body } = await setup().ask('alerts');
  assert.equal(body.features.length, 2);
  assert.equal(body.features[0].geometry, null);
  assert.equal(body.features[0].properties.event, 'Special Weather Statement');
  assert.equal(body.features[1].geometry.type, 'Polygon');
  assert.ok(body.features[1].properties.headline);
});

test('alerts: none active is a normal empty answer', async () => {
  const quiet = JSON.stringify({ updated: '2026-12-29T18:08:00+00:00', features: [] });
  const { status, body } = await setup({ replies: { 'alerts/active': () => quiet } }).ask('alerts');
  assert.deepEqual([status, body.error, body.stale, body.features], [200, null, false, []]);
});

test('weather: skips a blank report and converts units', async () => {
  const { body } = await setup().ask('weather');
  assert.equal(body.features.length, 1);
  const p = body.features[0].properties;
  assert.equal(p.ts, '2026-12-29T17:20:00.000Z');
  assert.deepEqual([p.tempF, p.windMph, p.windDir, p.windDeg, p.text, p.cloudCover, p.precip],
    [50, 11, 'SW', 220, 'Mostly Clear', 0.19, null]);
  assert.deepEqual([p.forecastName, p.forecastText, p.forecastTempF], ['This Afternoon', 'Mostly Sunny', 54]);
});

test('weather: precipitation type and full cloud cover', async () => {
  const cases = [
    [[{ intensity: 'light', modifier: null, weather: 'rain', rawString: '-RA' }], 'Light Rain', 'rain'],
    [[{ intensity: null, modifier: 'freezing', weather: 'rain', rawString: 'FZRA' }], 'Freezing Rain', 'freezing rain'],
    [[{ weather: 'snow' }, { weather: 'fog_mist' }], 'Snow Fog/Mist', 'snow'],
    [[{ weather: 'fog_mist' }], 'Fog/Mist', null],
    [[], 'Thunderstorms and Rain', 'thunderstorm'],
    [[], 'Thunderstorm in Vicinity', null],
  ];
  for (const [presentWeather, textDescription, expected] of cases) {
    const saved = json('observations.json');
    Object.assign(saved.features[1].properties, { presentWeather, textDescription,
      cloudLayers: [{ amount: 'FEW' }, { amount: 'OVC' }] });
    const { body } = await setup({ replies: { observations: () => JSON.stringify(saved) } }).ask('weather');
    assert.equal(body.features[0].properties.precip, expected, textDescription);
    assert.equal(body.features[0].properties.cloudCover, 1);
  }
});

test('weather: without observations the forecast remains and nothing is made up', async () => {
  const { status, body } = await setup({ replies: { observations: fail(500) } }).ask('weather');
  assert.equal(status, 200);
  assert.equal(body.error, 'RDU observations answered HTTP 500');
  assert.equal(body.updated, null);
  assert.equal(body.stale, true);
  const p = body.features[0].properties;
  assert.deepEqual([p.tempF, p.windMph, p.text, p.cloudCover, p.precip], [null, null, null, null, null]);
  assert.equal(p.forecastText, 'Mostly Sunny');
});

test('gauges: level and flow merge by site, and missing-value codes are ignored', async () => {
  const sites = byId((await setup().ask('gauges')).body);
  assert.equal(Object.keys(sites).length, 3);
  const crabtree = sites['0208726005'].properties;
  assert.equal(crabtree.name, 'Crabtree Creek at Ebenezer Church Rd near Raleigh');
  assert.deepEqual([crabtree.stageFt, crabtree.flowCfs, crabtree.trend, crabtree.ts],
    [6.43, 378, 'steady', '2026-12-29T16:20:00.000Z']);
  assert.equal(sites['0208721060'].properties.flowCfs, null);
  assert.equal(sites['0208721060'].properties.name, 'Perry Creek at Cynrow Blvd at Raleigh');
});

test('gauges: rising and falling', async () => {
  for (const [first, trend] of [['5.00', 'rising'], ['9.00', 'falling']]) {
    const saved = json('gauges.json');
    saved.value.timeSeries.at(-1).values[0].value[0].value = first;
    const { body } = await setup({ replies: { waterservices: () => JSON.stringify(saved) } }).ask('gauges');
    assert.equal(byId(body)['0208726005'].properties.trend, trend);
  }
});

// ------------------------------------------------------------- failures and caching

test('a feed whose sources all fail is a 502 with the same shape and no features', async () => {
  const everything = Object.fromEntries(Object.keys(REPLIES).map((k) => [k, fail(500)]));
  const { ask } = setup({ replies: everything });
  for (const feed of Object.keys(FEEDS)) {
    const { status, body, response } = await ask(feed);
    assert.equal(status, 502, feed);
    assertShape(body);
    assert.deepEqual([body.features, body.stale, body.updated], [[], true, null]);
    assert.match(body.error, /HTTP 500/);
    assert.equal(response.headers.get('cache-control'), 'no-store');
  }
});

test('replies that are not what was expected are failures, not empty maps', async () => {
  for (const [key, feed] of [['adsb', 'flights'], ['amtraker', 'trains'], ['alerts/active', 'alerts'], ['waterservices', 'gauges']]) {
    for (const junk of ['<html>maintenance</html>', 'null']) {
      const { status, body } = await setup({ replies: key === 'adsb' ? { 'adsb.fi': () => junk, 'adsb.lol': () => junk } : { [key]: () => junk } }).ask(feed);
      assert.equal(status, 502, `${feed} ${junk}`);
      assert.match(body.error, /unreadable/);
    }
  }
});

test('unknown feeds are 404 and other methods 405, without calling anyone', async () => {
  const { ask, calls } = setup();
  for (const feed of ['nope', 'constructor', '__proto__', 'buses/extra', '']) assert.equal((await ask(feed)).status, 404, feed);
  assert.equal((await ask('buses', { method: 'POST' })).status, 405);
  assert.equal(calls.length, 0);
});

test('viewers arriving together share one upstream call', async () => {
  const { ask, calls } = setup();
  const answers = await Promise.all(Array.from({ length: 20 }, () => ask('trains')));
  assert.equal(calls.length, 1);
  assert.ok(answers.every((a) => a.body.features.length === 3));
});

test('fresh copies are reused, then refreshed in the background, then waited for', async () => {
  const { ask, calls, clock, settle } = setup();
  const { ttl, swr } = FEEDS.trains;
  assert.equal((await ask('trains')).response.headers.get('x-feed-cache'), 'miss');
  clock.now += (ttl - 1) * 1000;
  const hit = await ask('trains');
  assert.equal(hit.response.headers.get('x-feed-cache'), 'hit');
  assert.match(hit.response.headers.get('cache-control'), /max-age=1,/);
  assert.equal(calls.length, 1);
  clock.now += 2000;
  assert.equal((await ask('trains')).response.headers.get('x-feed-cache'), 'stale');
  await settle();
  assert.equal(calls.length, 2);
  assert.equal((await ask('trains')).response.headers.get('x-feed-cache'), 'hit');
  clock.now += (ttl + swr + 1) * 1000;
  assert.equal((await ask('trains')).response.headers.get('x-feed-cache'), 'miss');
  assert.equal(calls.length, 3);
});

test('a cached copy becomes stale as it ages', async () => {
  const { ask, clock } = setup({ at: SAVED_AT });
  assert.equal((await ask('gauges')).body.stale, false);
  clock.now = SAVED_AT + (FEEDS.gauges.ttl - 1) * 1000;
  assert.equal((await ask('gauges')).body.stale, false);
  const late = setup({ at: Date.parse('2026-12-29T19:15:00Z') }); // newest reading is 16:20Z
  assert.equal((await late.ask('gauges')).body.stale, false);
  late.clock.now += 9 * 60_000;
  const cached = await late.ask('gauges');
  assert.equal(cached.response.headers.get('x-feed-cache'), 'hit');
  assert.equal(cached.body.stale, true);
});

test('when a source goes down, the last good copy is kept briefly and says so', async () => {
  const { ask, calls, clock, settle, table } = setup();
  await ask('trains');
  table.amtraker = fail(500);
  clock.now += (FEEDS.trains.ttl + 1) * 1000;
  await ask('trains');
  await settle();
  const kept = await ask('trains');
  assert.equal(kept.status, 200);
  assert.equal(kept.body.error, 'Amtrak via Amtraker answered HTTP 500; showing the last good copy');
  assert.equal(kept.body.features.length, 3);
  assert.equal(calls.length, 2, 'not asked again straight away');
  clock.now += FEEDS.trains.swr * 1000;
  const gone = await ask('trains');
  assert.deepEqual([gone.status, gone.body.features.length], [502, 0]);
  await ask('trains');
  assert.equal(calls.length, 3, 'a failure is remembered too');
  table.amtraker = REPLIES.amtraker;
  clock.now += FEEDS.trains.hold * 1000;
  assert.deepEqual([(await ask('trains')).status, (await ask('trains')).body.error], [200, null]);
});

test('flights: adsb.lol takes over when adsb.fi fails, and says so', async () => {
  const { ask, calls } = setup({ replies: { 'adsb.fi': fail(503) } });
  const { status, body, response } = await ask('flights');
  assert.deepEqual([status, body.source, body.error, body.features.length, body.hidden], [200, 'adsb.lol', null, 4, 3]);
  assert.match(response.headers.get('cache-control'), /max-age=240/, 'the backup is asked rarely');
  assert.equal(calls.length, 2);
  const normal = setup();
  assert.equal((await normal.ask('flights')).body.source, 'adsb.fi');
  assert.equal(normal.calls.length, 1, 'the backup is left alone while the main source works');
});

test('buses and flights: late viewers get new positions, or the last good ones if the source fails', async () => {
  const { ask, calls, clock, table } = setup();
  await ask('flights'); clock.now += 60_000;
  const next = await ask('flights');
  assert.deepEqual([calls.length, next.response.headers.get('x-feed-cache')], [2, 'miss']);
  table['adsb.fi'] = fail(500); table['adsb.lol'] = fail(500); clock.now += 30_000;
  const kept = await ask('flights');
  assert.deepEqual([kept.status, kept.body.features.length], [200, 4]);
  assert.match(kept.body.error, /last good copy/);
});

test('flights: a source that refuses us is not asked again that day', async () => {
  const { ask, calls, clock } = setup({ replies: { 'adsb.fi': fail(403) } });
  const main = () => calls.filter((c) => c.url.includes('adsb.fi')).length;
  assert.equal((await ask('flights')).body.source, 'adsb.lol');
  for (let i = 0; i < 5; i++) { clock.now += 3_600_000; assert.equal((await ask('flights')).status, 200); }
  assert.equal(main(), 1);
  clock.now += 20 * 3_600_000; await ask('flights');
  assert.equal(main(), 2);
});

test('flights: with a key, only adsb.lol is asked, and the key never leaves the server', async () => {
  const adsbLolKey = 'test-key-123', store = new Map();
  const cache = { match: async (r) => store.get(r.url)?.clone(), put: async (r, v) => { store.set(r.url, v.clone()); } };
  const { ask, calls, settle } = setup({ adsbLolKey, cache });
  const { body, response } = await ask('flights'); await settle();
  assert.deepEqual([body.source, body.features.length, calls.length], ['adsb.lol', 4, 1]);
  assert.equal(new Headers(calls[0].options.headers).get('x-api-key'), adsbLolKey);
  const kept = await Promise.all([...store.values()].map((v) => v.text()));
  assert.ok(kept.length && !JSON.stringify([body, [...response.headers], kept]).includes(adsbLolKey));
  await ask('buses'); await ask('trains');
  assert.ok(calls.slice(1).every((c) => !new Headers(c.options.headers).has('x-api-key')), 'no other source sees it');
  const refused = await setup({ adsbLolKey, replies: { 'adsb.lol': fail(401) } }).ask('flights');
  assert.deepEqual([refused.status, refused.body.error], [502, 'adsb.lol did not accept the key']);
});

test('flights: when both are rate limited, wait for whichever frees up first', async () => {
  const { ask, calls, clock } = setup({ replies: {
    'adsb.fi': fail(429, { 'Retry-After': '600' }), 'adsb.lol': fail(429, { 'x-ratelimit-reset': '20500' }) } });
  assert.equal((await ask('flights')).body.error, 'adsb.fi rate limit reached; adsb.lol rate limit reached');
  clock.now += 299_000;
  await ask('flights');
  assert.equal(calls.length, 2);
  clock.now += 2000;
  await ask('flights');
  assert.equal(calls.length, 4);
});

test('a rate limit is respected for as long as the source asks', async () => {
  const { ask, calls, clock } = setup({ replies: { amtraker: fail(429, { 'Retry-After': '600' }) } });
  await ask('trains');
  clock.now += 599_000;
  await ask('trains');
  assert.equal(calls.length, 1);
  clock.now += 2000;
  await ask('trains');
  assert.equal(calls.length, 2);
});

test('caches.default is shared between copies of the code, and can break harmlessly', async () => {
  const store = new Map();
  const cache = {
    match: async (request) => store.get(request.url)?.clone(),
    put: async (request, response) => { store.set(request.url, response); },
  };
  const first = setup({ cache });
  const original = await first.ask('buses');
  const second = setup({ cache });
  const copy = await second.ask('buses');
  assert.equal(second.calls.length, 0);
  assert.equal(copy.response.headers.get('x-feed-cache'), 'hit');
  assert.deepEqual(copy.body, original.body);
  assert.match([...store.values()][0].headers.get('cache-control'), /max-age=60/);

  const broken = { match: async () => { throw new Error('no'); }, put: async () => { throw new Error('no'); } };
  assert.equal((await setup({ cache: broken }).ask('buses')).status, 200);
});

test('HEAD gives headers and no body', async () => {
  const { response, body, status } = await setup().ask('weather', { method: 'HEAD' });
  assert.equal(status, 200);
  assert.equal(body, '');
  assert.match(response.headers.get('cache-control'), /max-age/);
});

// ------------------------------------------------------------------- dev server

test('dev server: serves public files and the API, and stays inside its folder', async (t) => {
  const root = fileURLToPath(new URL('./fixtures/', import.meta.url));
  const server = createDevServer({ root, handleRequest: async (r) => new Response(new URL(r.url).pathname) });
  await new Promise((resolve) => { server.listen(0, '127.0.0.1', resolve); });
  t.after(() => server.close());
  // http.request sends the path exactly as written; fetch would tidy "/../" away.
  const ask = (path) => new Promise((resolve, reject) => {
    http.get({ host: '127.0.0.1', port: server.address().port, path, agent: false }, (res) => {
      const chunks = [];
      res.on('data', (c) => chunks.push(c));
      res.on('end', () => resolve({ status: res.statusCode, type: res.headers['content-type'], body: Buffer.concat(chunks) }));
    }).on('error', reject);
  });
  const file = await ask('/schedule.json?v=1');
  assert.deepEqual([file.status, file.type], [200, 'application/json; charset=utf-8']);
  assert.deepEqual(file.body, fixture('schedule.json'));
  assert.equal((await ask('/api/buses')).body.toString(), '/api/buses');
  for (const path of ['/../feeds.test.mjs', '/%2e%2e/feeds.test.mjs', '/..%2ffeeds.test.mjs', '/%2e%2e%2f%2e%2e%2fpackage.json',
    '/..\\feeds.test.mjs', '//etc/passwd', '/%00', '/%', '/missing.json', '/']) {
    assert.equal((await ask(path)).status, 404, path);
  }
});
