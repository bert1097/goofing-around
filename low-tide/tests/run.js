// node low-tide/tests/run.js   (needs Playwright with Chromium)
// Checks that every generated clue, read as text, leads to its chest, and that a
// bot who knows the answers can clear islands and get back to the boat.
const { chromium } = require('playwright');
const path = require('path');
const assert = require('assert');

// Reads a clue the way a player would, using only its words and the landmarks.
function solve(text, marks) {
  const find = s => marks.find(m => s === 'the ' + m.n || s === m.riddle);
  const paces = s => {
    let dx = 0, dy = 0;
    for (const [, n, d] of s.matchAll(/(\d+) paces? (north|south|east|west)/g))
      ({ north: () => dy -= +n, south: () => dy += +n, east: () => dx += +n, west: () => dx -= +n })[d]();
    return [dx, dy];
  };
  let m;
  if ((m = text.match(/From (.+?), (?:walk )?(\d.+)\./))) {
    const a = find(m[1]), [dx, dy] = paces(m[2]), k = /upside down/.test(text) ? -1 : 1;
    return { x: a.x + k * dx, y: a.y + k * dy };
  }
  if ((m = text.match(/^Halfway between (.+) and (.+)\.$/))) {
    const a = find(m[1]), b = find(m[2]);
    return { x: (a.x + b.x) / 2, y: (a.y + b.y) / 2 };
  }
  if ((m = text.match(/^Walk from (.+) straight to (.+), then/))) {
    const a = find(m[1]), b = find(m[2]);
    return { x: 2 * b.x - a.x, y: 2 * b.y - a.y };
  }
  if ((m = text.match(/^Stretch a rope from (.+) to (.+), and another from (.+) to (.+)\. Dig/))) {
    const [a, b, c, d] = m.slice(1).map(find);
    const D = (b.x - a.x) * (d.y - c.y) - (b.y - a.y) * (d.x - c.x);
    const t = ((c.x - a.x) * (d.y - c.y) - (c.y - a.y) * (d.x - c.x)) / D;
    return { x: a.x + (b.x - a.x) * t, y: a.y + (b.y - a.y) * t };
  }
  return null;
}

(async () => {
  const browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: 1200, height: 760 } });
  const errors = [];
  page.on('pageerror', e => errors.push(e.message));
  await page.route(/^https?:/, r => r.abort());
  await page.goto('file://' + path.join(__dirname, '..', 'index.html'));

  const islands = await page.evaluate(() => {
    const out = [];
    for (let lvl = 0; lvl < 5; lvl++) for (let s = 0; s < 60; s++) {
      const t = performance.now(), I = LowTide.makeIsland(s * 1301 + 17, lvl);
      out.push({ lvl, s, ms: performance.now() - t, marks: I.marks, crabs: I.crabs.length, loot: I.loot.length,
        dry: I.sites.every(q => I.at(q.x, q.y) > I.L0), sites: I.sites });
    }
    return out;
  });
  const kinds = {};
  for (const I of islands) {
    assert.equal(I.sites.length, 4);
    assert(I.dry, 'chest starts under water');
    for (const s of I.sites) {
      const kind = s.scrap ? 'scrap' : s.text.split(' ')[0];
      kinds[kind] = (kinds[kind] || 0) + 1;
      if (s.scrap) { assert(I.marks.some(m => Math.hypot(m.x - s.x, m.y - s.y) < 4.6)); continue; }
      const p = solve(s.text, I.marks);
      assert(p, 'unreadable clue: ' + s.text);
      assert(Math.hypot(p.x - s.x, p.y - s.y) < 0.01, `lvl ${I.lvl} seed ${I.s}: "${s.text}" is off`);
    }
  }
  console.log(`ok  ${islands.length} islands, clues lead to chests`, kinds, 'slowest', Math.round(Math.max(...islands.map(i => i.ms))) + 'ms');

  // Same seed, same island.
  assert(await page.evaluate(() => JSON.stringify(LowTide.makeIsland(5, 3).sites) === JSON.stringify(LowTide.makeIsland(5, 3).sites)));
  console.log('ok  islands repeat from their seed');

  // Bot voyage, driven through the real key handling and game step.
  const runs = await page.evaluate(() => {
    const res = [];
    for (let v = 0; v < 6; v++) {
      const btn = document.getElementById(v ? 'start' : 'daily'); btn.click();
      while (LowTide.mode === 'play') {
        const { G, I, keys, step } = LowTide, dt = 1 / 30;
        const walk = (to, r) => {
          let stuck = 0, side = 0;
          for (let n = 0; n < 3000 && LowTide.mode === 'play' && !G.over; n++) {
            const p = G.p, o = to(), dx = o.x - p.x, dy = o.y - p.y;
            if (Math.hypot(dx, dy) < r) return true;
            keys.clear();
            const a = Math.atan2(dy, dx) + (side > 0 ? 1.4 : 0), x = p.x, y = p.y;
            if (Math.cos(a) > .38) keys.add('KeyD'); if (Math.cos(a) < -.38) keys.add('KeyA');
            if (Math.sin(a) > .38) keys.add('KeyS'); if (Math.sin(a) < -.38) keys.add('KeyW');
            step(dt); side -= dt;
            if (Math.hypot(p.x - x, p.y - y) < .04) { if (++stuck > 3) { side = .7; stuck = 0; } }
            if (I.crabs.some(k => !k.stun && !k.gone && Math.hypot(k.x - p.x, k.y - p.y) < 1.5)) LowTide.act();
          }
          return false;
        };
        for (const i of [0, 1, 2, 3]) {
          if (!walk(() => I.sites[i], .9)) break;
          for (let t = 0; t < 4 && !G.got.includes(i); t++) { keys.clear(); LowTide.act(); for (let n = 0; n < 40; n++) step(dt); }
        }
        walk(() => G.boat, 2);
        const row = { lvl: I.lvl, got: G.got.length, used: +(G.t / G.D).toFixed(2), haul: G.haul, relic: G.relic };
        keys.clear(); LowTide.sail();
        if (LowTide.mode === 'play') { row.fail = true; for (let n = 0; n < 9000 && LowTide.mode === 'play'; n++) step(dt); }
        res.push(row);
        if (LowTide.V.isl < 5) document.getElementById('next').click();
      }
      document.getElementById('next').click();
    }
    return res;
  });
  for (let l = 0; l < 5; l++) {
    const r = runs.filter(x => x.lvl === l);
    console.log(`    island ${l + 1}: chests ${r.map(x => x.got).join(' ')}  tide used ${r.map(x => x.used).join(' ')}  haul ${r.map(x => x.haul).join(' ')}`);
  }
  const clean = runs.filter(r => r.got === 4 && !r.fail).length;
  assert(clean >= runs.length * .85, `bot cleared only ${clean} of ${runs.length}`);
  console.log(`ok  bot cleared ${clean} of ${runs.length} islands`);

  // Doing nothing but standing on the beach must end in the sea.
  const fate = await page.evaluate(() => {
    document.getElementById('start').click();
    const { G, step, keys } = LowTide; G.run = true;
    for (let n = 0; n < 20000 && LowTide.mode === 'play'; n++) step(1 / 30);
    return [LowTide.mode, document.getElementById('eHead').textContent, LowTide.V.earned];
  });
  assert.deepEqual(fate, ['end', 'Swept away', 0]);
  console.log('ok  standing still gets you swept away');
  assert.deepEqual(errors, []);
  await browser.close();
})().catch(e => { console.error(e); process.exit(1); });
