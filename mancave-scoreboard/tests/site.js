// The product site: node mancave-scoreboard/tests/site.js
const { chromium } = require('playwright'), assert = require('assert'), path = require('path'), fs = require('fs'), { execFileSync } = require('child_process');
const file = path.join(__dirname, '../site/index.html'), shots = process.env.SHOTS;
(async () => {
  const before = fs.readFileSync(file, 'utf8');
  execFileSync('node', [path.join(__dirname, '../site/build.mjs')]); // stops if a real player or team name is left
  assert.equal(fs.readFileSync(file, 'utf8'), before, 'site/index.html was out of date. It has been rebuilt, so run this again.');
  const b = await chromium.launch();
  await Promise.all([[1280, 860], [720, 900], [390, 844], [360, 740]].map(async ([width, height]) => {
    const p = await b.newPage({ viewport: { width, height } }), errors = [];
    p.on('pageerror', (e) => errors.push(e.message)); p.setDefaultTimeout(8000);
    await p.goto('file://' + file, { waitUntil: 'domcontentloaded' });
    await p.waitForFunction(() => window.Site?.S.phase === 'early');
    const press = async (k) => { await p.click(`[data-do=${k}]`); await p.waitForTimeout(150); return p.evaluate(() => ({ word: Site.ev?.word, sides: Site.ev?.sides, show: !!Site.show, pts: Site.ev?.pts, me: Site.total(0), blink: document.querySelectorAll('.lamp.blink').length, pulse: document.querySelectorAll('.lamp.pulse').length })); };
    const start = await p.evaluate(() => Site.total(0));
    let r = await press('me'); assert.deepEqual([r.word, r.sides], ['TOUCHDOWN', [0]]); assert.ok(r.me > start && r.blink > 0);
    r = await press('opp'); assert.deepEqual([r.word, r.sides], ['TOUCHDOWN', [1]]);
    r = await press('both'); assert.deepEqual([...r.sides].sort(), [0, 1]);
    r = await press('run'); assert.deepEqual([r.word, r.sides], ['BIG RUN', [0]]);
    r = await press('int'); assert.deepEqual([r.word, r.pts], ['INTERCEPTED', '-2']);
    r = await press('none'); assert.deepEqual(r.sides, []);
    r = await press('show'); assert.ok(r.show && !r.word); if (shots) await p.screenshot({ path: `${shots}/site-${width}-show.png` });
    r = await press('win'); assert.deepEqual([r.word, r.show, r.blink], ['YOU WIN', false, 5]);
    await p.locator('#lg').scrollIntoViewIfNeeded();
    if (width < 1000) assert.ok(await p.evaluate(() => { const q = document.getElementById('board').getBoundingClientRect(); return q.top >= 0 && q.bottom < innerHeight; }), 'the board stays in sight at the last buttons');
    if (shots) await p.screenshot({ path: `${shots}/site-${width}-low.png` });
    r = await press('rz'); assert.ok(r.pulse > 0); r = await press('rz'); assert.equal(r.pulse, 0);
    await press('dim'); assert.equal(await p.evaluate(() => Site.S.bri), 30); await press('dim');
    await p.click('#lg [data-v=sup]'); r = await press('both'); assert.equal(r.sides.length, 2, 'works from either league');
    await p.fill('#n0', 'Mud Dogs'); await p.click('[data-c="#b58cff"]');
    await p.reload({ waitUntil: 'domcontentloaded' }); await p.waitForFunction(() => window.Site?.S.phase === 'early');
    assert.deepEqual(await p.evaluate(() => [Site.S.names.std[0], Site.S.c0]), ['Mud Dogs', '#b58cff'], 'name and color are remembered');
    // NFL mode
    await p.click('#mode [data-v=nfl]'); const score = () => p.evaluate(() => Site.score()), was = await score();
    r = await press('td0'); assert.deepEqual([r.word, r.sides], ['TOUCHDOWN', [0]]); assert.deepEqual(await score(), [was[0] + 7, was[1]]);
    r = await press('fg1'); assert.deepEqual([r.word, r.sides], ['FIELD GOAL', [1]]); assert.deepEqual(await score(), [was[0] + 7, was[1] + 3]);
    if (shots) await p.screenshot({ path: `${shots}/site-${width}-nfl.png` });
    const ball = await p.evaluate(() => Site.game.sit[0]); r = await press('turn'); assert.equal(r.word, 'TAKEAWAY'); assert.equal(await p.evaluate(() => Site.game.sit[0]), 1 - ball);
    r = await press('mine'); assert.equal(r.word, 'TOUCHDOWN'); assert.equal(r.sides.length, 1);
    await press('rz'); assert.equal(await p.evaluate(() => Site.game.sit[1]), '1&G'); await press('rz');
    r = await press('win'); assert.equal(r.word, 'FINAL');
    r = await press('show'); assert.ok(r.show);
    for (let i = 0; i < 16; i++) { // every game, including those not being played at the start
      await p.selectOption('#game', String(i)); const [a, h] = await score();
      await p.click('[data-do=td1]'); assert.deepEqual(await score(), [a, h + 7], 'game ' + i); await p.click('[data-do=mine]');
    }
    await p.reload({ waitUntil: 'domcontentloaded' }); await p.waitForFunction(() => window.Site?.S.phase !== 'pre' && document.querySelector('#nfl button'));
    assert.equal(await p.evaluate(() => Site.S.mode), 'nfl', 'the mode is remembered');
    assert.equal(await p.evaluate(() => document.documentElement.scrollWidth), width, 'NFL mode fits the screen');
    await p.click('#mode [data-v=fan]'); assert.ok(await p.locator('[data-do=me]').isVisible());
    assert.equal(await p.evaluate(() => document.documentElement.scrollWidth), width, 'nothing runs off the side');
    if (shots) { await press('me'); await p.screenshot({ path: `${shots}/site-${width}.png`, fullPage: true }); }
    assert.deepEqual(errors, []);
  }));
  await b.close(); console.log('ok: every button, both leagues, NFL mode in all 16 games, remembered settings and four screen sizes');
})().catch((e) => { console.error(e.message); process.exit(1); });
