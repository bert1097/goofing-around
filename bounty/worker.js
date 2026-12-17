/* Bounty back end: a Cloudflare Pages worker (built into dist/_worker.js by build.py).
 *
 * - Serves the page (index.html, inlined at build time).
 * - Answers /api/* with the same rules the page uses in demo mode (BountyCore, inlined
 *   at build time), against one shared marketplace stored in D1.
 * - Passwords are hashed with PBKDF2; sign-in uses an HttpOnly session cookie.
 *
 * Bindings (Pages project > Settings > Bindings):
 *   DB            D1 database (required for the shared marketplace)
 *   ADMIN_EMAILS  optional, comma-separated emails that become admin when they sign up
 * Without DB, /api/config says so and the page falls back to its in-browser demo.
 */

/*__CORE__*/

const HTML = /*__HTML__*/ '';
const Core = self.BountyCore;

const COOKIE = 'bounty_sid';
const SESSION_DAYS = 30;
const MAX_BODY = 64 * 1024;
const PBKDF2_ITERATIONS = 100000;

const SECURITY_HEADERS = {
  'x-content-type-options': 'nosniff',
  'referrer-policy': 'strict-origin-when-cross-origin',
  'x-frame-options': 'DENY',
};

function json(status, body, extra) {
  return new Response(JSON.stringify(body), {
    status,
    headers: Object.assign({ 'content-type': 'application/json; charset=utf-8', 'cache-control': 'no-store' }, SECURITY_HEADERS, extra || {}),
  });
}

// ---------- passwords ----------

const enc = new TextEncoder();
const b64 = (buf) => btoa(String.fromCharCode(...new Uint8Array(buf)));
const unb64 = (s) => Uint8Array.from(atob(s), (c) => c.charCodeAt(0));

async function pbkdf2(password, salt, iterations) {
  const key = await crypto.subtle.importKey('raw', enc.encode(password), 'PBKDF2', false, ['deriveBits']);
  return crypto.subtle.deriveBits({ name: 'PBKDF2', hash: 'SHA-256', salt, iterations }, key, 256);
}

async function hashPassword(password) {
  const salt = crypto.getRandomValues(new Uint8Array(16));
  const bits = await pbkdf2(password, salt, PBKDF2_ITERATIONS);
  return `pbkdf2$${PBKDF2_ITERATIONS}$${b64(salt)}$${b64(bits)}`;
}

async function verifyPassword(password, stored) {
  const parts = String(stored || '').split('$');
  if (parts.length !== 4 || parts[0] !== 'pbkdf2') return false;
  const want = unb64(parts[3]);
  const got = new Uint8Array(await pbkdf2(password, unb64(parts[2]), Number(parts[1])));
  if (got.length !== want.length) return false;
  let diff = 0;
  for (let i = 0; i < got.length; i++) diff |= got[i] ^ want[i];
  return diff === 0;
}

// ---------- storage ----------

let schemaReady = false;
async function ensureSchema(db) {
  if (schemaReady) return;
  await db.batch([
    db.prepare('CREATE TABLE IF NOT EXISTS doc (id INTEGER PRIMARY KEY CHECK (id = 1), version INTEGER NOT NULL, data TEXT NOT NULL, updated_at INTEGER NOT NULL)'),
    db.prepare('CREATE TABLE IF NOT EXISTS sessions (token TEXT PRIMARY KEY, user_id INTEGER NOT NULL, expires INTEGER NOT NULL)'),
    db.prepare('CREATE INDEX IF NOT EXISTS sessions_expires ON sessions (expires)'),
    db.prepare('INSERT OR IGNORE INTO doc (id, version, data, updated_at) VALUES (1, 0, ?, ?)').bind(JSON.stringify(Core.emptyDb()), Date.now()),
  ]);
  schemaReady = true;
}

async function loadDoc(db) {
  const row = await db.prepare('SELECT version, data FROM doc WHERE id = 1').first();
  return { version: row.version, data: JSON.parse(row.data) };
}

// Saves only if nobody else saved since we loaded (optimistic locking).
async function saveDoc(db, version, data) {
  const res = await db.prepare('UPDATE doc SET data = ?, version = version + 1, updated_at = ? WHERE id = 1 AND version = ?').bind(JSON.stringify(data), Date.now(), version).run();
  return res.meta.changes === 1;
}

function readCookie(request, name) {
  const header = request.headers.get('cookie') || '';
  for (const part of header.split(';')) {
    const [k, ...v] = part.trim().split('=');
    if (k === name) return v.join('=');
  }
  return '';
}

async function sessionUser(db, request) {
  const token = readCookie(request, COOKIE);
  if (!/^[a-f0-9]{64}$/.test(token)) return { token: '', userId: null };
  const row = await db.prepare('SELECT user_id FROM sessions WHERE token = ? AND expires > ?').bind(token, Date.now()).first();
  return { token, userId: row ? row.user_id : null };
}

async function startSession(db, userId) {
  const bytes = crypto.getRandomValues(new Uint8Array(32));
  const token = [...bytes].map((b) => b.toString(16).padStart(2, '0')).join('');
  const expires = Date.now() + SESSION_DAYS * 864e5;
  await db.batch([
    db.prepare('DELETE FROM sessions WHERE expires <= ?').bind(Date.now()),
    db.prepare('INSERT INTO sessions (token, user_id, expires) VALUES (?, ?, ?)').bind(token, userId, expires),
  ]);
  return `${COOKIE}=${token}; Path=/; HttpOnly; Secure; SameSite=Lax; Max-Age=${SESSION_DAYS * 86400}`;
}

const clearCookie = `${COOKIE}=; Path=/; HttpOnly; Secure; SameSite=Lax; Max-Age=0`;

// ---------- api ----------

async function handleApi(request, env, path) {
  if (path === '/config') return json(200, { ok: !!env.DB, demo: false });
  if (!env.DB) return json(503, { error: 'The marketplace database is not connected yet.' });
  const db = env.DB;
  await ensureSchema(db);

  const method = request.method;
  let body = {};
  if (method !== 'GET') {
    // Only JSON requests change data: a plain cross-site form can't send this content type.
    if (!(request.headers.get('content-type') || '').startsWith('application/json')) return json(415, { error: 'Send JSON.' });
    const text = await request.text();
    if (text.length > MAX_BODY) return json(413, { error: 'That is too much text to save at once.' });
    try {
      body = text ? JSON.parse(text) : {};
    } catch (e) {
      return json(400, { error: 'That request was not valid.' });
    }
  }

  const session = await sessionUser(db, request);
  const adminEmails = String(env.ADMIN_EMAILS || '').split(',').map((s) => s.trim()).filter(Boolean);

  for (let attempt = 0; attempt < 12; attempt++) {
    if (attempt) await new Promise((r) => setTimeout(r, Math.random() * 40 * attempt + 10));
    const doc = await loadDoc(db);
    const seeded = Core.addHouseListings(doc.data); // house listings (Brett AI), added once
    const core = Core.createCore({ db: doc.data, hash: hashPassword, verify: verifyPassword, adminEmails });
    const out = await core.handle({ method, path, body, userId: session.userId });
    const changed = seeded || (method !== 'GET' && out.status < 400 && !(path === '/login' || path === '/logout'));
    if (changed && !(await saveDoc(db, doc.version, doc.data))) continue; // someone else saved first; redo on fresh data

    const headers = {};
    if (out.login) headers['set-cookie'] = await startSession(db, out.login);
    if (out.logout) {
      if (session.token) await db.prepare('DELETE FROM sessions WHERE token = ?').bind(session.token).run();
      headers['set-cookie'] = clearCookie;
    }
    return json(out.status, out.body, headers);
  }
  return json(503, { error: 'The marketplace is busy. Try again in a moment.' });
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    try {
      if (url.pathname.startsWith('/api/')) return await handleApi(request, env, url.pathname.slice(4));
      if (url.pathname === '/' || url.pathname === '/index.html') {
        return new Response(HTML, { headers: Object.assign({ 'content-type': 'text/html; charset=utf-8', 'cache-control': 'no-cache' }, SECURITY_HEADERS) });
      }
      return new Response('Not found', { status: 404, headers: SECURITY_HEADERS });
    } catch (e) {
      console.error(e && e.stack ? e.stack : e);
      return json(500, { error: 'Something went wrong on our side. Try again.' });
    }
  },
};
