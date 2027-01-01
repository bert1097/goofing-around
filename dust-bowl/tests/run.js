// node dust-bowl/tests/run.js          simulated matches, no browser needed
// node dust-bowl/tests/run.js page     also plays the page itself (needs Playwright with Chromium; runs its own copy of three.js if THREE_JS is a path to one)
const fs = require('fs'), path = require('path'), assert = require('assert');
const file = path.join(__dirname, '..', 'index.html'), html = fs.readFileSync(file, 'utf8');
const Sim = new Function(html.match(/<script id="sim">([\s\S]*?)<\/script>/)[1] + '\nreturn Sim;')();
const { A, BR } = Sim;

function match(size, l0, l1, seed, length = 120) {
  const players = [l0, l1].flatMap((level, team) => Array.from({ length: size }, (_, i) => ({ team, level, name: team + '-' + i })));
  const S = Sim.create({ size, players, seed, length }), seen = {}; let idle = 0;
  for (let n = 0; S.phase !== 'over'; n++) {
    assert(n < 120 * 900, 'match never ended'); S.step();
    const b = S.ball; idle = Math.max(idle, S.sinceTouch);
    assert(Math.abs(b.x) <= A.HX - BR + .01 && Math.abs(b.z) <= A.HZ + A.GD && b.y >= BR - .01 && b.y <= A.TOP, `ball got out: ${b.x} ${b.y} ${b.z}`);
    for (const c of S.cars) assert(Math.abs(c.x) < A.HX && Math.abs(c.z) < A.HZ + A.GD && c.y >= 0 && c.bin >= 0 && c.bin <= 100, 'vacuum out of bounds');
    for (const e of S.events.splice(0)) seen[e.type] = (seen[e.type] || 0) + 1;
  }
  assert(S.score[0] !== S.score[1], 'a match cannot end tied'); assert(idle < 20, `nobody touched the ball for ${idle}s`);
  assert.strictEqual(S.score[0] + S.score[1], seen.goal || 0);
  return { score: S.score, seen };
}
// one human-driven vacuum on an empty rug
function solo(setup, drive, secs) {
  const S = Sim.create({ size: 1, players: [{ team: 0, human: true, name: 'me' }, { team: 1, human: true, name: 'them' }], seed: 1 }), c = S.cars[0];
  S.phase = 'play'; S.cars[1].x = 15; S.cars[1].z = 20; setup(S, c); let top = 0, fast = 0;
  for (let i = 0; i < secs * 120; i++) { drive(c.inp, i / 120, S, c); S.step(); top = Math.max(top, c.y); fast = Math.max(fast, Math.hypot(c.vx, c.vz)); }
  return { S, c, top, fast };
}

const tests = {
  'matches finish with the ball in bounds'() { for (const size of [1, 2, 3]) for (const l of ['easy', 'normal', 'hard']) { const r = match(size, l, l, size * 7); console.log(`   ${size}v${size} ${l}: ${r.score.join('-')}`); } },
  'same seed, same match'() { assert.deepStrictEqual(match(2, 'normal', 'normal', 5, 60), match(2, 'normal', 'normal', 5, 60)); },
  'better bots win'() { for (const [a, b] of [['normal', 'easy'], ['hard', 'normal']]) { let w = 0; for (let s = 0; s < 6; s++) { const r = s % 2 ? match(2, b, a, s + 40).score.reverse() : match(2, a, b, s + 40).score; if (r[0] > r[1]) w++; } assert(w >= 5, `${a} beat ${b} only ${w}/6`); } },
  'boost is faster and burns cereal'() {
    const far = S => { S.ball.x = 15; S.ball.z = -20; S.crumbs.forEach(k => k.on = false); S.cars[0].bin = 100; S.cars[0].z = -28; }, slow = solo(far, I => { I.throttle = 1; }, 2), quick = solo(far, I => { I.throttle = 1; I.boost = true; }, 1.6);
    assert(quick.fast > slow.fast * 1.4, `${quick.fast} vs ${slow.fast}`); assert(quick.c.bin < 60); assert(quick.S.crumbs.some(k => k.on), 'exhaust lands on the rug');
  },
  'steering right turns right'() { const r = solo(S => { S.ball.x = 15; }, I => { I.steer = 1; }, .3); assert(r.c.yaw < 0); },
  'hop, double hop and air boost reach higher'() {
    const s = S => { S.ball.x = 15; S.cars[0].bin = 100; S.cars[0].z = -25; }, hop = solo(s, (I, t) => { I.jump = t < .1; }, 1).top, fly = solo(s, (I, t) => { I.jump = t < .1; I.boost = t > .15; }, 2).top;
    assert(hop > 1.4 && hop < 2.5, hop); assert(fly > 6, fly);
  },
  'driving the ball in scores, credits the scorer and resets'() {
    const r = solo((S, c) => { S.ball.z = 20; c.x = 0; c.z = 14; c.yaw = 0; c.bin = 100; }, I => { I.throttle = 1; I.boost = true; }, 1.6); assert.deepStrictEqual(r.S.score, [1, 0]); assert.strictEqual(r.c.stats.goals, 1); assert.strictEqual(r.c.stats.shots, 1);
    for (let i = 0; i < 360; i++) r.S.step(); assert.strictEqual(r.S.ball.z, 0); assert.strictEqual(r.S.phase, 'count');
  },
  'ramming at full boost empties a bin'() { const r = solo((S, c) => { S.ball.x = 15; S.ball.z = -25; const v = S.cars[1]; v.x = 0; v.z = 0; v.bin = 100; c.x = 0; c.z = -22; c.yaw = 0; c.bin = 100; }, I => { I.throttle = 1; I.boost = true; }, 1.4); assert.strictEqual(r.c.stats.bumps, 1); assert(r.S.cars[1].bin < 60, r.S.cars[1].bin); }
};

async function page() {
  const { chromium } = require('playwright'), lib = process.env.THREE_JS && fs.readFileSync(process.env.THREE_JS);
  const b = await chromium.launch({ args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader'] });
  const run = async (mode, vp) => {
    const p = await b.newPage({ viewport: vp }), errs = []; p.on('pageerror', e => errs.push(e.message)); p.setDefaultTimeout(60000);
    if (lib) await p.route(/three\.min\.js/, r => r.fulfill({ body: lib, contentType: 'text/javascript' }));
    await p.goto('file://' + file); await p.check('#mode-' + mode); await p.check('#size-1', { force: true }).catch(() => {}); await p.click('#play');
    const G = f => p.waitForFunction(f);
    await p.evaluate(() => { dustBowl.G.S.timer = .05; }); await G(() => dustBowl.G.S.phase === 'play');
    await p.keyboard.down('KeyW'); await G(() => dustBowl.G.S.cars[0].vz > 2); await p.keyboard.up('KeyW');
    if (mode !== 'solo') { await p.keyboard.down('ArrowUp'); await G(() => Math.abs(dustBowl.G.S.cars[dustBowl.G.views[1].car].vz) > 2); await p.keyboard.up('ArrowUp'); }
    await p.keyboard.press('Escape'); await p.waitForSelector('#pause:not([hidden])'); await p.click('#resume');
    await p.evaluate(() => { const S = dustBowl.G.S, r = []; for (let i = 0; i < 60; i++) { S.step(); } dustBowl.G.rec.push(...Array(50).fill({ b: [0, 2, 20], q: [0, 0, 0, 1], c: S.cars.map(c => [c.x, c.y, c.z, c.yaw, false, 0, 0, 0]) })); S.phase = 'play'; Object.assign(S.ball, { x: 0, y: 2, z: 32, vx: 0, vz: 9, hidden: false }); });
    await G(() => dustBowl.G.S.score[0] >= 1); await p.evaluate(() => { dustBowl.G.S.timer = .05; }); await G(() => dustBowl.G.replay); await p.screenshot({ path: path.join(process.env.SHOTS || require('os').tmpdir(), `dust-bowl-${mode}-replay.png`) });
    await p.keyboard.press('Space'); await G(() => !dustBowl.G.replay);
    await p.evaluate(() => { const S = dustBowl.G.S; S.score = [2, 1]; S.phase = 'play'; S.clock = .01; S.ball.y = 1.7; }); await p.waitForSelector('#over:not([hidden])'); await p.screenshot({ path: path.join(process.env.SHOTS || require('os').tmpdir(), `dust-bowl-${mode}-over.png`) });
    await p.click('#tomenu'); await p.waitForSelector('#menu:not([hidden])'); assert(await p.evaluate(() => document.documentElement.scrollWidth <= innerWidth)); assert.deepStrictEqual(errs, []); await p.close(); console.log('ok page:', mode);
  };
  try { await Promise.all([run('solo', { width: 390, height: 700 }), run('versus', { width: 900, height: 560 })]); } finally { await b.close(); }
}
(async () => {
  for (const [name, f] of Object.entries(tests)) { f(); console.log('ok', name); }
  if (process.argv[2] === 'page') await page();
})().catch(e => { console.error(e); process.exit(1); });
