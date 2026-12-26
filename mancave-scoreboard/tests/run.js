// node mancave-scoreboard/tests/run.js   (needs Playwright with Chromium)
// Checks the lamp rules, who a big play lights up, the ticker filters and that every control works.
const { chromium } = require('playwright');
const path = require('path');
const assert = require('assert');

(async () => {
  const browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
  const errors = [];
  page.on('pageerror', e => errors.push(e.message));
  await page.route(/^https?:/, r => r.abort());
  await page.goto('file://' + path.join(__dirname, '..', 'index.html'));
  await page.waitForTimeout(300);
  const done = () => page.evaluate(() => document.getElementById('reset').click());

  // Brightness steps up with players live, white before kickoff, off when out
  const lamps = await page.evaluate(() => {
    Demo.S.lg = 'sup'; const m = Demo.LG.sup.sides[0].filter(s => s[0] === 'WR').map(s => s[1]), L = [];
    const set = a => { m.forEach((n, i) => { Demo.S.pl[n].st = a[i]; Demo.S.pl[n].pts = a[i] === 'pre' ? 0 : 30; }); L.push(Demo.lamp(0, 'WR')); };
    set(['pre', 'pre', 'pre']); set(['live', 'pre', 'pre']); set(['live', 'rz', 'pre']); set(['live', 'live', 'live']); set(['done', 'done', 'done']); set(['out', 'out', 'out']);
    m.forEach(n => { Demo.S.pl[n].st = 'done'; Demo.S.pl[n].pts = 1; }); L.push(Demo.lamp(0, 'WR'));
    Demo.S.lg = 'std'; Demo.setPhase('early'); Demo.ui(); return L;
  });
  assert.equal(lamps[0].c, '#fff3d8');
  assert(lamps[1].l < lamps[2].l && lamps[2].l < lamps[3].l && lamps[3].l === 1, 'brighter with more playing');
  assert(lamps[2].rz && !lamps[3].rz);
  assert(lamps[4].l < lamps[1].l, 'finished is dim');
  assert.equal(lamps[5].l, 0);
  assert.equal(lamps[6].c, '#ff3a24');

  // A big play lights the right side and lamp, and adds the points once
  const run = (b, mode) => page.evaluate(([b, mode]) => { Demo.S.mode = mode || 'fan'; const a = [Demo.total(0), Demo.total(1)]; Demo.fire(b); const e = Demo.ev; return { k: e.k, sides: e.sides, lamps: e.lamps, d: [Demo.total(0) - a[0], Demo.total(1) - a[1]].map(x => +x.toFixed(2)), say: document.getElementById('say').textContent }; }, [b, mode]);
  let e = await run({ p: 'Bijan Robinson', t: 'rush_td', y: 12 });
  assert.deepEqual([e.k, e.sides, e.lamps, e.d], ['me', [0], ['0RB'], [7.2, 0]]);
  assert(await page.locator('.lamp.blink').count() === 1 || (await page.waitForTimeout(100), await page.locator('.lamp.blink').count() === 1));
  await done();
  e = await run({ p: 'Jahmyr Gibbs', t: 'fum', y: 0 });
  assert.deepEqual([e.k, e.sides, e.lamps, e.d], ['opp', [1], ['1RB'], [0, -2]]); await done();
  e = await run({ p: "Ja'Marr Chase", t: 'rec_td', y: 38 });
  assert.equal(e.k, 'both'); assert.deepEqual(e.lamps.sort(), ['0QB', '1WR']); assert.deepEqual(e.d, [5.52, 10.3]); await done();
  e = await run({ p: 'Rome Odunze', t: 'rec_td', y: 20 });
  assert.deepEqual([e.k, e.sides, e.lamps, e.d], ['none', [], [], [0, 0]]); await done();
  e = await run({ p: 'Saquon Barkley', t: 'rush_td', y: 5 });
  assert.equal(e.k, 'other'); await done();
  e = await run({ p: 'Joe Burrow', t: 'int', y: 0 }, 'nfl');
  assert.deepEqual([e.k, e.sides, e.lamps], ['me', [0], ['0QB']]); await done();

  // The four quick buttons do what they say in both leagues and at any time of day
  for (const lg of ['std', 'sup']) for (const k of ['me', 'opp', 'none', 'both']) for (let i = 0; i < 6; i++) {
    const got = await page.evaluate(([lg, k]) => { Demo.S.mode = 'fan'; Demo.S.lg = lg; Demo.ui(); Demo.quick(k); return Demo.ev && Demo.ev.k; }, [lg, k]);
    if (got) assert.equal(got, k, `${lg} ${k} gave ${got}`); else assert(k === 'both' && lg === 'sup');
    if (got) { await page.click('#reset', { force: true }).catch(() => {}); await page.evaluate(() => document.getElementById('reset').click()); }
    await page.waitForFunction(() => !Demo.ev);
  }

  // Filters
  const f = await page.evaluate(() => { const n = () => Demo.PLAYS.filter(Demo.passes).length, a = n(), S = Demo.S; S.who.none = false; const b = n(); S.who.none = true; S.fq = 4; const c = n(); S.fq = 0; S.fy = 30; const long = Demo.PLAYS.filter(Demo.passes).filter(p => /rec|rush|pass|comp/.test(p.t)).every(p => p.y >= 30); S.fy = 0; return { a, b, c, long }; });
  assert(f.b < f.a && f.c < f.a && f.long);

  // Every lettered name fits its window
  const over = await page.evaluate(() => [...'BENGALS,BUCCANEERS,COMMANDERS,INTERCEPTED,FIELD GOAL,TOUCHDOWN'.split(',')].filter(s => Demo.wide(10, s) > 124));
  assert.deepEqual(over, []);

  // Small text on the top and bottom screens fits in every mode, league and time of day
  const cut = await page.evaluate(async () => {
    const S = Demo.S, bad = []; S.sec = 0.08;
    for (const mode of ['fan', 'nfl']) for (const lg of ['std', 'sup']) for (const split of [true, false]) for (const ph of ['pre', 'early', 'late', 'night', 'mon', 'done']) {
      Object.assign(S, { mode, lg, split }); Demo.setPhase(ph); Demo.ui(); await new Promise(r => setTimeout(r, 330));
      if (Demo.over.size) { bad.push([mode, lg, split, ph, ...Demo.over]); Demo.over.clear(); }
      if (!Demo.low.length) bad.push([mode, lg, ph, 'empty bottom line']);
    }
    S.sec = 6; S.split = true; S.mode = 'fan'; return bad;
  });
  assert.deepEqual(cut, []);
  const long = await page.evaluate(() => {
    const bad = [];
    for (const lg of ['std', 'sup']) { Demo.S.lg = lg; Demo.setPhase('early'); Demo.ui(); for (const n in Demo.P) for (const t of ['rec_td', 'pass_td', 'int', 'big_rush', 'def_td']) { Demo.fire({ p: n, t, y: 88 }); if (Demo.ev.lines.some(l => l[1] > 314)) bad.push([lg, n, t]); document.getElementById('reset').click(); } }
    return bad;
  });
  assert.deepEqual(long, []);

  // Click through everything, at three sizes
  for (const [w, h] of [[1440, 900], [720, 900], [360, 740]]) {
    await page.setViewportSize({ width: w, height: h });
    for (const mode of [1, 2]) for (const lg of [1, 2]) for (const ph of ['pre', 'early', 'late', 'night', 'mon', 'done']) {
      await page.click(`#mode button:nth-child(${mode})`); await page.click(`#lg button:nth-child(${lg})`); await page.selectOption('#phase', ph);
    }
    for (const t of ['lineup', 'play', 'ticker', 'look']) { await page.click('#t-' + t); assert(await page.isVisible('#p-' + t)); assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), `sideways scroll at ${w} on ${t}`); }
  }
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.selectOption('#phase', 'early'); await page.click('#mode button:nth-child(1)'); await page.click('#lg button:nth-child(1)');
  await page.click('.lamp:has-text("TE") >> nth=1');
  assert.equal(await page.textContent('#men strong'), 'Brock Bowers');
  await page.click('#men [data-st=live]'); assert.equal(await page.evaluate(() => Demo.S.pl['Brock Bowers'].st), 'live');

  // Settings survive a reload
  await page.click('#t-look'); await page.fill('#n0', '<b>Zed</b>'); await page.reload(); await page.waitForTimeout(300);
  assert.equal(await page.evaluate(() => Demo.S.names.std[0]), '<b>Zed</b>');
  assert.equal(await page.evaluate(() => Demo.S.pl['Brock Bowers'].st), 'live');
  assert.deepEqual(errors, []);
  await browser.close();
  console.log('ok: lamps, big plays, quick buttons, filters, controls and saving');
})().catch(e => { console.error(e); process.exit(1); });
