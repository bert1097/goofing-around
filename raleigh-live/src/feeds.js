// Live feeds for the Raleigh map. GET /api/<feed> returns GeoJSON.
//
// Runs unchanged on Cloudflare Pages Functions and in Node (dev.mjs, tests): it
// uses only fetch and other Web APIs, and has no dependencies. Everything here is
// passed through from a named public source. A value the source does not give is
// null; nothing is estimated or simulated.

import goraleighSchedule from './schedule.js';

const USER_AGENT = 'raleigh-live/0.1';
const SECOND = 1000;
const MINUTE = 60 * SECOND;
const HOUR = 60 * MINUTE;

const URLS = {
  goraleighVehicles: 'https://goraleighlive.org/gtfsrt/vehicles',
  goraleighTrips: 'https://goraleighlive.org/gtfsrt/trips',
  gotriangleVehicles: 'https://gotriangle.tripsparkhost.com/gtfs/Realtime/GTFS_VehiclePositions.pb',
  trains: 'https://api-v3.amtraker.com/v3/trains',
  flightsMain: 'https://opendata.adsb.fi/api/v3/lat/35.8776/lon/-78.7875/dist/40',
  flightsBackup: 'https://api.adsb.lol/v2/point/35.8776/-78.7875/40',
  alerts: 'https://api.weather.gov/alerts/active?area=NC',
  observations: 'https://api.weather.gov/stations/KRDU/observations?limit=6',
  forecast: 'https://api.weather.gov/gridpoints/RAH/75,57/forecast',
  gauges: 'https://waterservices.usgs.gov/nwis/iv/?format=json&countyCd=37183'
    + '&parameterCd=00065,00060&period=PT4H&siteStatus=active',
};

// All times in seconds.
//   ttl         how long one upstream answer is served as fresh
//   swr         how much longer it may be served while a new one is fetched
//               (or while the source is failing, with "error" set)
//   hold        how long to wait after a failure before asking upstream again
//   wait        things that move: past the ttl, wait for new positions instead of
//               answering with old ones (the last good copy still covers a failure)
//   staleAfter  source data older than this is flagged "stale"
//
// flights: adsb.fi comes first. It is free for personal, non-commercial use with
// credit, at up to one request a second; we ask at most every 20 seconds. adsb.lol
// is the backup. It allows 500 requests a day, counted per address and shared with
// strangers, and says how many are left, so its ttl is worked out from that (see
// flightsTtl), with 240 when it does not say.
export const FEEDS = {
  buses: { source: 'GoRaleigh, GoTriangle', build: buses, ttl: 15, swr: 45, hold: 15, wait: true, staleAfter: 300 },
  trains: { source: 'Amtrak via Amtraker', build: trains, ttl: 60, swr: 240, hold: 30, staleAfter: 900 },
  flights: { source: 'adsb.fi', build: flights, ttl: 20, swr: 120, hold: 60, wait: true, staleAfter: 600 },
  alerts: { source: 'National Weather Service', build: alerts, ttl: 60, swr: 600, hold: 30, staleAfter: 1800 },
  weather: { source: 'National Weather Service', build: weather, ttl: 300, swr: 1800, hold: 60, staleAfter: 7200 },
  gauges: { source: 'USGS', build: gauges, ttl: 600, swr: 3600, hold: 120, staleAfter: 10800 },
};

// ---------------------------------------------------------------- small helpers

const finite = (value) => {
  if (value === null || value === undefined || value === '') return null;
  const n = Number(value);
  return Number.isFinite(n) ? n : null;
};
const round = (value, digits = 0) => {
  const n = finite(value);
  return n === null ? null : Number(n.toFixed(digits));
};
const text = (value) => (typeof value === 'string' && value.trim() ? value.trim() : null);
const iso = (ms) => (Number.isFinite(ms) ? new Date(ms).toISOString() : null);
const parseTime = (value) => {
  const ms = typeof value === 'string' ? Date.parse(value) : NaN;
  return Number.isFinite(ms) ? ms : null;
};
const newest = (times) => {
  const known = times.filter((t) => Number.isFinite(t));
  return known.length ? Math.max(...known) : null;
};
const list = (value) => (Array.isArray(value) ? value : []);

function point(lon, lat) {
  const x = round(lon, 6);
  const y = round(lat, 6);
  if (x === null || y === null || Math.abs(x) > 180 || Math.abs(y) > 90 || (x === 0 && y === 0)) return null;
  return { type: 'Point', coordinates: [x, y] };
}

const feature = (id, geometry, properties) => ({ type: 'Feature', id, geometry, properties });

class UpstreamError extends Error {
  constructor(message, retryAfter = null, status = null) {
    super(message);
    this.retryAfter = retryAfter;
    this.status = status;
  }
}

function describe(error) {
  if (error?.name === 'TimeoutError' || error?.name === 'AbortError') return 'timed out';
  if (error instanceof UpstreamError) return error.message;
  if (error instanceof SyntaxError) return 'sent an unreadable reply';
  return 'could not be reached';
}

// Fetch with a timeout that also covers reading the body.
async function get(ctx, url, { as = 'json', timeout = 8 * SECOND, headers = {} } = {}) {
  const response = await ctx.fetch(url, {
    headers: { ...headers, 'User-Agent': USER_AGENT, Accept: as === 'json' ? 'application/geo+json, application/json' : '*/*' },
    signal: AbortSignal.timeout(timeout),
  });
  if (!response.ok) {
    await response.body?.cancel().catch(() => {});
    const limited = response.status === 429;
    // adsb.lol says when its count resets instead of sending Retry-After. That can be
    // hours away, but it counts per address and ours can change, so look again in 5 minutes.
    const reset = limited ? finite(response.headers.get('x-ratelimit-reset')) : null;
    const wait = finite(response.headers.get('retry-after')) ?? (reset && Math.min(300, reset));
    throw new UpstreamError(limited ? 'rate limit reached' : `answered HTTP ${response.status}`, wait, response.status);
  }
  const body = as === 'json' ? await response.json() : new Uint8Array(await response.arrayBuffer());
  return { body, headers: response.headers };
}

// ------------------------------------------------------------ protobuf / GTFS-RT

const utf8 = new TextDecoder();

class Reader {
  constructor(bytes) {
    this.bytes = bytes;
    this.view = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength);
    this.at = 0;
  }

  byte() {
    if (this.at >= this.bytes.length) throw new UpstreamError('sent a cut-off reply');
    return this.bytes[this.at++];
  }

  // Unsigned. Exact up to 2^53, which covers tags, lengths, enums and timestamps.
  varint() {
    let value = 0;
    let scale = 1;
    for (let i = 0; i < 10; i++) {
      const b = this.byte();
      value += (b & 0x7f) * scale;
      if (b < 0x80) return value;
      scale *= 128;
    }
    throw new UpstreamError('sent an unreadable reply');
  }

  // Signed 32-bit: negative numbers arrive as ten bytes, and only the low 32 bits matter.
  int32() {
    let value = 0;
    for (let shift = 0; shift < 70; shift += 7) {
      const b = this.byte();
      if (shift < 32) value |= (b & 0x7f) << shift;
      if (b < 0x80) return value;
    }
    throw new UpstreamError('sent an unreadable reply');
  }

  take(length) {
    if (length > this.bytes.length - this.at) throw new UpstreamError('sent a cut-off reply');
    this.at += length;
    return this.at - length;
  }

  float() { return this.view.getFloat32(this.take(4), true); }

  bytesField() {
    const length = this.varint();
    const start = this.take(length);
    return this.bytes.subarray(start, start + length);
  }

  string() { return utf8.decode(this.bytesField()); }

  skip(wire) {
    if (wire === 0) this.varint();
    else if (wire === 1) this.take(8);
    else if (wire === 2) this.take(this.varint());
    else if (wire === 5) this.take(4);
    else throw new UpstreamError('sent an unreadable reply');
  }
}

// Read one message. `fields` maps field number to [name, kind], where kind is a
// Reader method name or a nested `fields` object. A trailing true means repeated.
const WIRE_FOR = { varint: 0, int32: 0, float: 5, string: 2, bytesField: 2 };

function decode(bytes, fields) {
  const reader = new Reader(bytes);
  const out = {};
  while (reader.at < bytes.length) {
    const tag = reader.varint();
    const wire = tag % 8;
    const known = fields[Math.floor(tag / 8)];
    const wanted = known && (typeof known[1] === 'string' ? WIRE_FOR[known[1]] : 2);
    if (!known || wire !== wanted) {
      reader.skip(wire);
      continue;
    }
    const [name, kind, repeated] = known;
    const value = typeof kind === 'string' ? reader[kind]() : decode(reader.bytesField(), kind);
    if (repeated) (out[name] ||= []).push(value);
    else out[name] = value;
  }
  return out;
}

const TRIP = { 1: ['id', 'string'], 2: ['startTime', 'string'], 3: ['startDate', 'string'], 5: ['route', 'string'] };
const VEHICLE = { 1: ['id', 'string'], 2: ['label', 'string'] };
const STOP_EVENT = { 1: ['delay', 'int32'], 2: ['time', 'varint'] };
const TRIP_UPDATE = {
  1: ['trip', TRIP],
  2: ['stops', {
    1: ['sequence', 'varint'], 2: ['arrival', STOP_EVENT], 3: ['departure', STOP_EVENT], 5: ['relationship', 'varint'],
  }, true],
};
const FEED_MESSAGE = {
  1: ['header', { 1: ['version', 'string'], 3: ['timestamp', 'varint'] }],
  2: ['entities', {
    1: ['id', 'string'],
    3: ['tripUpdate', 'bytesField'], // left packed: see decodeTripUpdate
    4: ['vehicle', {
      1: ['trip', TRIP],
      2: ['position', { 1: ['lat', 'float'], 2: ['lon', 'float'], 3: ['bearing', 'float'], 5: ['speed', 'float'] }],
      5: ['timestamp', 'varint'],
      8: ['vehicle', VEHICLE],
    }],
  }, true],
};

export function decodeGtfsRealtime(bytes) {
  const message = decode(bytes, FEED_MESSAGE);
  if (!message.header?.version) throw new UpstreamError('sent something other than GTFS-realtime');
  return { timestamp: message.header.timestamp || null, entities: message.entities || [] };
}

export const decodeTripUpdate = (bytes) => decode(bytes, TRIP_UPDATE);
// Just the trip id. Most trip updates are for buses not on the road yet, and
// unpacking every stop of those would take most of a Worker's 10 ms of free CPU time.
const tripUpdateId = (bytes) => decode(bytes, { 1: TRIP_UPDATE[1] }).trip?.id;

// ------------------------------------------------------------------------ buses

const BUS_MAX_AGE = 10 * MINUTE;

function indexSchedule({ routes, patterns }) {
  const trips = new Map();
  for (const pattern of patterns) {
    for (const id of Object.keys(pattern.trips)) trips.set(id, pattern);
  }
  return { routes, trips };
}

// GTFS counts a service day from "noon minus 12 hours" in local time, which is
// midnight except on the two days a year when the clocks change.
const newYorkHour = new Intl.DateTimeFormat('en-US', { timeZone: 'America/New_York', hour: 'numeric', hourCycle: 'h23' });
export function serviceDayStart(yyyymmdd) {
  const m = /^(\d{4})(\d\d)(\d\d)$/.exec(yyyymmdd || '');
  if (!m) return null;
  const guess = Date.UTC(+m[1], +m[2] - 1, +m[3], 17);
  const hour = Number(newYorkHour.format(guess));
  return guess - (hour - 12) * HOUR - 12 * HOUR;
}

const clockSeconds = (clock) => {
  const m = /^(\d+):(\d\d):(\d\d)$/.exec(clock || '');
  return m ? +m[1] * 3600 + +m[2] * 60 + +m[3] : null;
};

// The scheduled pattern for a trip, only if the live feed agrees about its route
// and start time. Trip ids are reused when a new schedule comes out.
function matchTrip(schedule, trip) {
  const pattern = trip?.id ? schedule.trips.get(trip.id) : null;
  if (!pattern) return null;
  if (trip.route && trip.route !== pattern.route) return null;
  const start = pattern.trips[trip.id];
  const liveStart = clockSeconds(trip.startTime);
  if (liveStart !== null && liveStart !== start) return null;
  return { pattern, start };
}

// Minutes late (negative is early) at the next stop still ahead of the bus.
function delayMinutes(trip, match, packed, since) {
  if (!packed) return null;
  const update = decodeTripUpdate(packed);
  const day = serviceDayStart(trip.startDate);
  for (const stop of update.stops || []) {
    if (stop.relationship) continue; // 1 = skipped, 2 = no data
    const event = stop.arrival?.time ? stop.arrival : stop.departure;
    if (!event?.time || event.time * SECOND < since) continue;
    let late = null;
    if (event.delay !== undefined) late = event.delay;
    else {
      const offset = match?.pattern.offsets[stop.sequence];
      if (day === null || offset === null || offset === undefined) return null;
      late = event.time - (day / SECOND + match.start + offset);
    }
    const minutes = Math.round(late / 60);
    // Two hours out means the schedule does not match, not that the bus is that late.
    return Math.abs(minutes) <= 120 ? minutes || 0 : null;
  }
  return null;
}

async function buses(ctx) {
  const sources = [
    { agency: 'GoRaleigh', url: URLS.goraleighVehicles },
    { agency: 'GoTriangle', url: URLS.gotriangleVehicles },
  ];
  const read = async (url) => decodeGtfsRealtime((await get(ctx, url, { as: 'bytes' })).body);
  const [tripsResult, ...results] = await Promise.allSettled([read(URLS.goraleighTrips), ...sources.map((s) => read(s.url))]);
  const errors = [];
  const updates = new Map();
  if (tripsResult.status === 'fulfilled') {
    for (const { tripUpdate } of tripsResult.value.entities) {
      if (tripUpdate) updates.set(tripUpdateId(tripUpdate), tripUpdate);
    }
  }

  const features = [];
  const times = [];
  let dropped = 0;
  let working = 0;
  results.forEach((result, i) => {
    const { agency } = sources[i];
    if (result.status === 'rejected') {
      errors.push(`${agency} ${describe(result.reason)}`);
      return;
    }
    working++;
    const feedTime = result.value.timestamp && result.value.timestamp * SECOND;
    times.push(feedTime);
    if (feedTime && ctx.now - feedTime > FEEDS.buses.staleAfter * SECOND) {
      errors.push(`${agency} data is ${Math.round((ctx.now - feedTime) / MINUTE)} minutes old`);
    }
    for (const { id, vehicle: bus } of result.value.entities) {
      if (!bus) continue;
      const at = bus.timestamp ? bus.timestamp * SECOND : null;
      if (at === null || ctx.now - at > BUS_MAX_AGE) {
        dropped++;
        continue;
      }
      const geometry = bus.position && point(bus.position.lon, bus.position.lat);
      if (!geometry) continue;
      const goraleigh = agency === 'GoRaleigh';
      const match = goraleigh ? matchTrip(ctx.schedule, bus.trip) : null;
      const route = goraleigh ? ctx.schedule.routes[bus.trip?.route] : null;
      const number = text(bus.vehicle?.label?.replace(/^TTA-/, '')) || text(bus.vehicle?.id) || id;
      features.push(feature(`${agency}-${number}`, geometry, {
        id: `${agency}-${number}`,
        agency,
        // GoTriangle sends internal route ids (such as 3633) that are not the numbers
        // on the bus, so they go in routeId and route stays null.
        route: goraleigh ? route?.[0] ?? text(bus.trip?.route) : null,
        routeId: text(bus.trip?.route),
        routeName: route?.[1] ?? null,
        color: route?.[2] ?? null,
        headsign: match?.pattern.headsign ?? null,
        bearing: round(bus.position.bearing),
        speedMph: round(finite(bus.position.speed) === null ? null : bus.position.speed * 2.236936),
        delayMin: goraleigh ? delayMinutes(bus.trip || {}, match, updates.get(bus.trip?.id), at) : null,
        vehicle: number,
        ts: iso(at),
      }));
    }
  });
  if (!working) throw new UpstreamError(errors.join('; '));
  if (tripsResult.status === 'rejected') errors.push(`GoRaleigh trip delays ${describe(tripsResult.reason)}`);
  return { updated: newest(times), errors, extra: { dropped }, features };
}

// ----------------------------------------------------------------------- trains

const NC_ROUTES = new Set(['Piedmont', 'Carolinian', 'Silver Star', 'Floridian']);
const TRIANGLE_STOPS = new Set(['RGH', 'CYN', 'DNC']);
const COMPASS = { N: 0, NE: 45, E: 90, SE: 135, S: 180, SW: 225, W: 270, NW: 315 };
const TRAIN_MAX_AGE = 2 * HOUR;

function trainStatus(train, delay) {
  if (text(train.statusMsg)) return text(train.statusMsg);
  if (train.trainState === 'Predeparture') return 'Not departed';
  if (delay === null) return text(train.trainState);
  if (delay > 0) return `${delay} min late`;
  return delay < 0 ? `${-delay} min early` : 'On time';
}

async function trains(ctx) {
  const { body } = await get(ctx, URLS.trains, { timeout: 12 * SECOND });
  if (!body || typeof body !== 'object') throw new UpstreamError('sent an unreadable reply');
  const all = Object.values(body).flat().filter((t) => t && typeof t === 'object');
  const features = [];
  let dropped = 0;
  for (const train of all) {
    // The feed also carries VIA Rail and Brightline, whose stop codes can clash.
    if (train.provider !== 'Amtrak' || train.trainState === 'Completed') continue;
    const stops = list(train.stations);
    if (!NC_ROUTES.has(train.routeName) && !stops.some((s) => TRIANGLE_STOPS.has(s.code))) continue;
    const geometry = point(train.lon, train.lat);
    if (!geometry) continue;
    // Trains waiting to leave carry their departure time here, which can be in the future.
    const seen = parseTime(train.lastValTS);
    const ts = seen !== null && seen <= ctx.now + 5 * MINUTE ? seen : null;
    if (ts !== null && ctx.now - ts > TRAIN_MAX_AGE) {
      dropped++;
      continue;
    }
    const next = stops.find((s) => s.status !== 'Departed');
    const eta = next ? next.arr || next.dep : null;
    const due = next ? (next.arr ? next.schArr : next.schDep) : null;
    const late = parseTime(eta) !== null && parseTime(due) !== null
      ? Math.round((parseTime(eta) - parseTime(due)) / MINUTE) || 0 : null;
    const raleigh = stops.find((s) => s.code === 'RGH');
    const raleighDeparted = raleigh ? raleigh.status === 'Departed' : null;
    features.push(feature(train.trainID, geometry, {
      id: train.trainID,
      number: text(train.trainNum),
      route: text(train.routeName),
      from: text(train.origName),
      to: text(train.destName),
      status: trainStatus(train, late),
      state: text(train.trainState),
      delayMin: late,
      speedMph: round(train.velocity),
      heading: text(train.heading),
      bearing: COMPASS[train.heading] ?? null,
      nextStop: text(next?.name),
      atStop: next ? next.status === 'Station' : null,
      eta: text(eta),
      raleighTime: raleigh ? text(raleighDeparted ? raleigh.dep || raleigh.arr : raleigh.arr || raleigh.dep) : null,
      raleighDeparted,
      ts: iso(ts),
    }));
  }
  return { updated: newest(all.map((t) => parseTime(t.updatedAt))), extra: { dropped }, features };
}

// ---------------------------------------------------------------------- flights

// dbFlags is a bit field: 1 military, 2 interesting, 4 PIA (privacy address),
// 8 LADD (owner asked for limited display).
const HIDDEN_FLAGS = 1 | 4 | 8;

// Spread the requests we have left evenly over the time until the count resets,
// keeping 20 back. Never more often than once a minute, never slower than 15.
export function flightsTtl(headers) {
  const remaining = finite(headers.get('x-ratelimit-remaining'));
  const reset = finite(headers.get('x-ratelimit-reset'));
  if (remaining === null || reset === null) return 240;
  return Math.round(Math.min(900, Math.max(60, reset / Math.max(1, remaining - 20))));
}

// adsb.fi refuses Cloudflare's servers (403), so on the published site only adsb.lol can
// answer. A refusal is taken as a no: it is not asked again for a day.
//
// With an adsb.lol key (ADSB_LOL_KEY) that is used alone: its limit counts per key, so
// strangers cannot use it up. The free tier is 1,000 a day, one every 86 seconds.
async function flights(ctx) {
  if (ctx.adsbLolKey) {
    try {
      return await planes(ctx, URLS.flightsBackup, 'adsb.lol', flightsTtl, { 'x-api-key': ctx.adsbLolKey });
    } catch (error) {
      const refused = error?.status === 401 || error?.status === 403;
      throw new UpstreamError(`adsb.lol ${refused ? 'did not accept the key' : describe(error)}`, error?.retryAfter);
    }
  }
  try {
    if (ctx.now < (ctx.notes.adsbfiRefusedUntil ?? 0)) throw new UpstreamError('refuses requests from this server');
    return await planes(ctx, URLS.flightsMain, 'adsb.fi', () => FEEDS.flights.ttl);
  } catch (first) {
    if (first?.status === 403) ctx.notes.adsbfiRefusedUntil = ctx.now + 24 * HOUR;
    try {
      return await planes(ctx, URLS.flightsBackup, 'adsb.lol', flightsTtl);
    } catch (second) {
      const waits = [first, second].map((e) => finite(e?.retryAfter) ?? 0);
      throw new UpstreamError(`adsb.fi ${describe(first)}; adsb.lol ${describe(second)}`, Math.min(...waits));
    }
  }
}

async function planes(ctx, url, source, ttlFrom, extraHeaders) {
  const { body, headers } = await get(ctx, url, { headers: extraHeaders });
  if (!Array.isArray(body?.ac)) throw new UpstreamError('sent an unreadable reply');
  const time = finite(body.now);
  let hidden = 0;
  const features = [];
  for (const plane of body.ac) {
    if ((plane.dbFlags || 0) & HIDDEN_FLAGS) {
      hidden++;
      continue;
    }
    const geometry = point(plane.lon, plane.lat);
    if (!geometry) continue;
    const onGround = plane.alt_baro === 'ground';
    features.push(feature(plane.hex, geometry, {
      id: plane.hex,
      callsign: text(plane.flight),
      reg: text(plane.r),
      type: text(plane.t),
      altFt: onGround ? null : round(plane.alt_baro ?? plane.alt_geom),
      speedKt: round(plane.gs),
      track: round(plane.track ?? plane.true_heading),
      vertRate: round(plane.baro_rate ?? plane.geom_rate),
      onGround,
      ts: time === null || finite(plane.seen_pos) === null ? null : iso(time - plane.seen_pos * SECOND),
    }));
  }
  return { updated: time, extra: { hidden, source }, features, ttl: ttlFrom(headers) };
}

// ----------------------------------------------------------------------- alerts

const WAKE_SAME = '037183';
const WAKE_ZONES = new Set(['NCC183', 'NCZ041']);

async function alerts(ctx) {
  const { body } = await get(ctx, URLS.alerts);
  if (!Array.isArray(body?.features)) throw new UpstreamError('sent an unreadable reply');
  const features = body.features.filter(({ properties: p }) => p?.status === 'Actual'
    && p.messageType !== 'Cancel'
    && (list(p.geocode?.SAME).includes(WAKE_SAME) || list(p.geocode?.UGC).some((z) => WAKE_ZONES.has(z))));
  return {
    updated: parseTime(body.updated),
    features: features.map(({ geometry, properties: p }) => feature(p.id, geometry || null, {
      id: p.id,
      event: text(p.event),
      severity: text(p.severity),
      urgency: text(p.urgency),
      certainty: text(p.certainty),
      headline: text(p.headline),
      description: text(p.description),
      instruction: text(p.instruction),
      area: text(p.areaDesc),
      sender: text(p.senderName),
      onset: text(p.onset),
      ends: text(p.ends) || text(p.expires),
      expires: text(p.expires),
    })),
  };
}

// ---------------------------------------------------------------------- weather

const CLOUD_COVER = { SKC: 0, CLR: 0, FEW: 0.19, SCT: 0.44, BKN: 0.75, OVC: 1, VV: 1 };
const WIND_NAMES = ['N', 'NNE', 'NE', 'ENE', 'E', 'ESE', 'SE', 'SSE', 'S', 'SSW', 'SW', 'WSW', 'W', 'WNW', 'NW', 'NNW'];
// First match wins, so the more serious types come first. [type, pattern]
const PRECIPITATION = [
  ['thunderstorm', /thunder/i],
  ['freezing rain', /freezing[ _](rain|drizzle)/i],
  ['hail', /hail/i],
  ['sleet', /sleet|ice[ _]pellets/i],
  ['snow', /snow/i],
  ['rain', /rain|shower/i],
  ['drizzle', /drizzle/i],
];

function precipitationType(observation) {
  const reported = list(observation.presentWeather)
    .filter((w) => !/vicinity/i.test(`${w?.modifier ?? ''}${w?.rawString?.startsWith('VC') ? 'vicinity' : ''}`))
    .map((w) => `${w?.modifier ?? ''} ${w?.weather ?? ''}`).join('; ');
  const description = observation.textDescription ?? '';
  const words = reported || (/vicinity/i.test(description) ? '' : description);
  return PRECIPITATION.find(([, pattern]) => pattern.test(words))?.[0] ?? null;
}

async function weather(ctx) {
  const [observed, forecast] = await Promise.allSettled([get(ctx, URLS.observations), get(ctx, URLS.forecast)]);
  const errors = [];
  if (observed.status === 'rejected') errors.push(`RDU observations ${describe(observed.reason)}`);
  if (forecast.status === 'rejected') errors.push(`Forecast ${describe(forecast.reason)}`);

  // The newest report can arrive with blank readings, so use the newest one with a temperature.
  const reports = observed.status === 'fulfilled' ? list(observed.value.body?.features) : [];
  const report = reports.find((f) => finite(f?.properties?.temperature?.value) !== null);
  const now = report?.properties;
  if (observed.status === 'fulfilled' && !now) errors.push('RDU observations have no temperature');
  const periods = forecast.status === 'fulfilled' ? list(forecast.value.body?.properties?.periods) : [];
  // The first period can already be over if the forecast is late.
  const period = periods.find((p) => !(parseTime(p.endTime) <= ctx.now));
  if (forecast.status === 'fulfilled' && !period) errors.push('Forecast is empty');
  if (!now && !period) throw new UpstreamError(errors.join('; '));

  const mph = (reading) => round(finite(reading?.value) === null ? null : reading.value * 0.621371);
  const degrees = finite(now?.windDirection?.value);
  const layers = list(now?.cloudLayers).map((l) => CLOUD_COVER[l?.amount]).filter((c) => c !== undefined);
  const observedAt = parseTime(now?.timestamp);
  return {
    updated: observedAt,
    errors,
    features: [feature('KRDU', point(...(report?.geometry?.coordinates ?? [-78.7875, 35.8776])), {
      station: 'KRDU',
      stationName: 'Raleigh-Durham International Airport',
      tempF: round(now ? now.temperature.value * 1.8 + 32 : null),
      windMph: mph(now?.windSpeed),
      gustMph: mph(now?.windGust),
      // Direction the wind blows from. windDeg is the same in degrees.
      windDir: degrees === null ? null : WIND_NAMES[Math.round(degrees / 22.5) % 16],
      windDeg: degrees,
      humidity: round(now?.relativeHumidity?.value),
      visibilityMi: round(finite(now?.visibility?.value) === null ? null : now.visibility.value / 1609.344, 1),
      text: text(now?.textDescription),
      cloudCover: layers.length ? Math.max(...layers) : null,
      precip: now ? precipitationType(now) : null,
      forecastName: text(period?.name),
      forecastText: text(period?.shortForecast),
      forecastDetail: text(period?.detailedForecast),
      forecastTempF: round(period?.temperature),
      forecastPrecipPct: round(period?.probabilityOfPrecipitation?.value),
      isDaytime: period?.isDaytime ?? null,
      ts: iso(observedAt),
    })],
  };
}

// ----------------------------------------------------------------------- gauges

const GAUGE_WORDS = { at: 'at', near: 'near', nr: 'near', on: 'on', below: 'below', to: 'to', cr: 'Creek',
  r: 'River', trib: 'Tributary', us: 'US' };

// "CRABTREE CR AT EBENEZER CHURCH RD NR RALEIGH, NC" -> "Crabtree Creek at Ebenezer Church Rd near Raleigh"
function gaugeName(raw) {
  return String(raw).replace(/,\s*NC\s*$/i, '').toLowerCase()
    .replace(/\bsr ?(\d+)/g, 'SR $1')
    .replace(/(\w)blvd(at\b)?/, (_, before, at) => `${before} blvd${at ? ' at' : ''}`) // "CYNROWBLVDAT"
    .replace(/\b[a-z][a-z']*/g, (word) => GAUGE_WORDS[word]
      ?? word.replace(/^(mc)?([a-z])/, (_, mc, letter) => (mc ? 'Mc' : '') + letter.toUpperCase()));
}

function readings(series) {
  const missing = finite(series.variable?.noDataValue);
  return list(series.values).flatMap((v) => list(v.value))
    .map((v) => ({ at: parseTime(v.dateTime), value: finite(v.value) }))
    .filter((v) => v.at !== null && v.value !== null && v.value !== missing)
    .sort((a, b) => a.at - b.at);
}

async function gauges(ctx) {
  // USGS takes 8 or 9 seconds to answer this, hence the long timeout and cache.
  const { body } = await get(ctx, URLS.gauges, { timeout: 25 * SECOND });
  if (!Array.isArray(body?.value?.timeSeries)) throw new UpstreamError('sent an unreadable reply');
  const sites = new Map();
  for (const series of body.value.timeSeries) {
    const info = series.sourceInfo;
    const id = info?.siteCode?.[0]?.value;
    const code = series.variable?.variableCode?.[0]?.value;
    const values = readings(series);
    if (!id || !values.length) continue;
    if (!sites.has(id)) sites.set(id, { info });
    sites.get(id)[code] = values;
  }
  const features = [];
  for (const [id, site] of sites) {
    const place = site.info.geoLocation?.geogLocation;
    const geometry = point(place?.longitude, place?.latitude);
    if (!geometry) continue;
    const stage = site['00065'];
    const flow = site['00060'];
    const last = stage?.at(-1);
    // Compare with the oldest reading in the four hours asked for. Water level only:
    // under an hour of history says nothing, and under 0.1 ft is noise.
    const hours = last ? (last.at - stage[0].at) / HOUR : 0;
    const change = hours >= 1 ? round(last.value - stage[0].value, 2) : null;
    const at = newest([last?.at, flow?.at(-1).at]);
    features.push(feature(id, geometry, {
      id,
      name: gaugeName(site.info.siteName),
      stageFt: last?.value ?? null,
      flowCfs: flow?.at(-1).value ?? null,
      trend: change === null ? null : change >= 0.1 ? 'rising' : change <= -0.1 ? 'falling' : 'steady',
      changeFt: change,
      changeHours: change === null ? null : round(hours, 1),
      url: `https://waterdata.usgs.gov/monitoring-location/USGS-${id}/`,
      ts: iso(at),
    }));
  }
  return { updated: newest(features.map((f) => parseTime(f.properties.ts))), features };
}

// --------------------------------------------------- caching and the HTTP answer

// A cache entry is plain data: { status, meta, features (JSON text), freshUntil,
// keepUntil }. It is stored in caches.default as two lines, the entry without its
// features and then the features, so serving a copy never re-parses the big part.

const packEntry = ({ features, ...rest }) => `${JSON.stringify(rest)}\n${features}`;
function unpackEntry(packed) {
  const split = packed.indexOf('\n');
  return { ...JSON.parse(packed.slice(0, split)), features: packed.slice(split + 1) };
}

// Options exist for the tests, which replace all of them.
export function createApi({
  fetch: fetchImpl = (...args) => globalThis.fetch(...args),
  now = Date.now,
  cache = globalThis.caches?.default ?? null,
  schedule = goraleighSchedule,
  adsbLolKey = null,
} = {}) {
  const indexed = indexSchedule(schedule);
  const memory = new Map(); // feed -> entry, per running copy of the code
  const inflight = new Map(); // feed -> promise of an entry
  const notes = {}; // what feeds remember between calls

  const cacheKey = (feed, origin) => new Request(`${origin}/__feed-cache/v1/${feed}`);

  async function lookup(feed, origin) {
    const local = memory.get(feed);
    if (!cache || (local && now() < local.freshUntil)) return local;
    try {
      const hit = await cache.match(cacheKey(feed, origin));
      const shared = hit && unpackEntry(await hit.text());
      if (shared && (!local || shared.freshUntil > local.freshUntil)) {
        memory.set(feed, shared);
        return shared;
      }
    } catch { /* a broken cache must not take the feed down */ }
    return local;
  }

  async function build(feed, previous) {
    const { build: run, ttl, swr, hold } = FEEDS[feed];
    try {
      const result = await run({ fetch: fetchImpl, now: now(), schedule: indexed, notes, adsbLolKey });
      const at = now();
      const freshUntil = at + (result.ttl ?? ttl) * SECOND;
      return {
        status: 200,
        meta: {
          updated: iso(result.updated), fetched: iso(at),
          error: result.errors?.length ? result.errors.join('; ') : null, ...result.extra,
        },
        features: JSON.stringify(result.features),
        freshUntil,
        keepUntil: freshUntil + swr * SECOND,
      };
    } catch (error) {
      const at = now();
      const several = [buses, weather, flights].includes(FEEDS[feed].build);
      const reason = several && error instanceof UpstreamError ? error.message : `${FEEDS[feed].source} ${describe(error)}`;
      const wait = Math.min(900, Math.max(hold, error?.retryAfter ?? 0)) * SECOND;
      // Keep showing the last good copy for a while, but say so.
      if (previous?.status === 200 && at < previous.keepUntil) {
        return { ...previous, meta: { ...previous.meta, error: `${reason}; showing the last good copy` },
          freshUntil: Math.min(at + wait, previous.keepUntil) };
      }
      return { status: 502, meta: { updated: null, fetched: iso(at), error: reason }, features: '[]',
        freshUntil: at + wait, keepUntil: at + wait };
    }
  }

  // One upstream call at a time per feed, however many viewers are waiting.
  function refresh(feed, origin, previous, waitUntil) {
    let job = inflight.get(feed);
    if (!job) {
      job = (async () => {
        const entry = await build(feed, previous);
        memory.set(feed, entry);
        if (cache) {
          const seconds = Math.max(1, Math.ceil((entry.keepUntil - now()) / SECOND));
          await cache.put(cacheKey(feed, origin), new Response(packEntry(entry), {
            headers: { 'Content-Type': 'text/plain', 'Cache-Control': `public, max-age=${seconds}` },
          })).catch(() => {});
        }
        return entry;
      })().finally(() => inflight.delete(feed));
      inflight.set(feed, job);
      // Finish even if the viewer who started it leaves: others may be waiting on it.
      waitUntil?.(job);
    }
    return job;
  }

  // On Cloudflare a shared promise dies with the request that started it, so a
  // waiter gives up after a while and fetches for itself.
  async function patient(job, feed, previous) {
    let timer;
    const late = new Promise((resolve) => { timer = setTimeout(resolve, 27 * SECOND, null); });
    const entry = await Promise.race([job, late]);
    clearTimeout(timer);
    return entry ?? build(feed, previous);
  }

  function respond(feed, entry, cacheState, headOnly) {
    const { source, staleAfter, wait } = FEEDS[feed];
    const { updated, fetched, error, ...extra } = entry.meta;
    // Worked out on every answer, so a cached copy can become stale. No time from
    // the source counts as stale, because we cannot say it is current.
    const stale = updated === null || now() - Date.parse(updated) > staleAfter * SECOND;
    const head = JSON.stringify({ type: 'FeatureCollection', updated, fetched, source, stale, error, ...extra });
    const fresh = Math.max(0, Math.ceil((entry.freshUntil - now()) / SECOND));
    const reuse = Math.max(0, Math.ceil((entry.keepUntil - Math.max(now(), entry.freshUntil)) / SECOND));
    return new Response(headOnly ? null : `${head.slice(0, -1)},"features":${entry.features}}`, {
      status: entry.status,
      headers: {
        'Content-Type': 'application/json; charset=utf-8',
        'Cache-Control': entry.status === 200
          ? `public, max-age=${fresh}${wait ? '' : `, stale-while-revalidate=${reuse}`}` : 'no-store',
        'X-Content-Type-Options': 'nosniff',
        'X-Feed-Cache': cacheState,
      },
    });
  }

  function plainError(status, message, headers = {}) {
    return new Response(JSON.stringify({
      type: 'FeatureCollection', updated: null, fetched: iso(now()), source: null, stale: true, error: message, features: [],
    }), {
      status,
      headers: { 'Content-Type': 'application/json; charset=utf-8', 'Cache-Control': 'no-store', ...headers },
    });
  }

  return async function handle(request, { feed, waitUntil } = {}) {
    const url = new URL(request.url);
    const name = feed ?? url.pathname.replace(/^\/api\//, '').replace(/\/$/, '');
    if (!Object.hasOwn(FEEDS, name)) return plainError(404, 'Unknown feed');
    if (request.method !== 'GET' && request.method !== 'HEAD') {
      return plainError(405, 'Use GET', { Allow: 'GET, HEAD' });
    }
    const headOnly = request.method === 'HEAD';
    const entry = await lookup(name, url.origin);
    if (entry && now() < entry.freshUntil) return respond(name, entry, 'hit', headOnly);
    if (!FEEDS[name].wait && entry?.status === 200 && now() < entry.keepUntil) {
      refresh(name, url.origin, entry, waitUntil);
      return respond(name, entry, 'stale', headOnly);
    }
    const job = refresh(name, url.origin, entry, waitUntil);
    return respond(name, await patient(job, name, entry), 'miss', headOnly);
  };
}

let shared;
export function handleRequest(request, options) {
  shared ??= createApi({ adsbLolKey: options?.adsbLolKey?.trim() || null });
  return shared(request, options);
}
