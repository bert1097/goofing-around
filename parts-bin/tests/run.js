// Parts Bin browser tests. Run: node parts-bin/tests/run.js  (add --only <name> to run one test)
// Needs Playwright with Chromium: preinstalled in Claude cloud sessions; elsewhere `npm i -D playwright && npx playwright install chromium`.
const path = require('path');
const { chromium, devices } = require('playwright');

const URL = 'file://' + path.resolve(__dirname, '..', 'index.html');
const only = process.argv.includes('--only') ? process.argv[process.argv.indexOf('--only') + 1] : null;
const tests = [];
const test = (name, fn, ctx = { viewport: { width: 1280, height: 900 } }) => tests.push({ name, fn, ctx });
function assert(cond, msg) { if (!cond) throw new Error(msg); }
function eq(a, b, msg) { if (JSON.stringify(a) !== JSON.stringify(b)) throw new Error(`${msg}: expected ${JSON.stringify(b)}, got ${JSON.stringify(a)}`); }

// ---------- helpers ----------
function helpers(p) {
  const h = {
    async open() { await p.goto(URL); await p.waitForSelector('#pickGrid .gun'); },
    async gun(id) {
      if (!(await p.isVisible('#bPick'))) await p.click('#stepper [data-st=pick]');
      await p.click(`#pickGrid [data-gun="${id}"]`);
      if (await p.isVisible('#askYes')) await p.click('#askYes');
      if (await p.isVisible('#bSetup')) await p.click('#setupGo');
    },
    async setup(group, choice) {
      await p.click('#stepper [data-st=setup]');
      await p.locator('#setupOpts .optgroup', { hasText: group }).locator('.choice', { hasText: choice }).first().click();
      await p.click('#setupGo');
    },
    async pick(slot, name) {
      await p.locator('#strip button', { hasText: slot }).first().click();
      await p.locator('#pkOptions .opt').filter({ has: p.locator('.name', { hasText: name }) }).first().click();
    },
    issues: () => p.$$eval('#fitBody .issue', els => els.map(e => e.innerText.replace(/\s+/g, ' ').trim())),
    async addFirstFix() { await p.locator('#fitBody [data-add]').first().click(); },
    state: () => p.evaluate(() => ({ stage: bStage, platform: build.platform, picks: build.picks, extras: build.extras })),
  };
  return h;
}

// ---------- fit check ----------
test('optic on a MOS slide needs the right plate, then a sight-height note', async p => {
  const h = helpers(p); await h.open(); await h.gun('glock-19');
  await h.pick('Optic', 'RMR Type 2');
  let iss = await h.issues();
  assert(iss.some(t => t.includes('Add Glock MOS RMR plate')), 'should offer the Glock MOS plate: ' + iss);
  await h.addFirstFix();
  iss = await h.issues();
  assert(iss.length === 1 && iss[0].includes('Suppressor-height'), 'only the sight-height note should remain: ' + iss);
  await h.addFirstFix();
  eq(await h.issues(), [], 'everything fits after adding sights');
});
test('standard slide offers milling instead of a plate', async p => {
  const h = helpers(p); await h.open(); await h.gun('glock-19');
  await h.setup('Slide', 'Standard (no optic cut)');
  await h.pick('Optic', 'RMR Type 2');
  assert((await h.issues()).some(t => t.includes('Add RMR optic cut')), 'should offer the RMR optic cut');
});
test('holster that is not light-bearing clashes with a light', async p => {
  const h = helpers(p); await h.open(); await h.gun('glock-19');
  await h.pick('Light', 'TLR-1 HL'); await h.pick('Holster', '578 GLS');
  assert((await h.issues()).some(t => t.startsWith('✕') && t.includes('578')), 'the 578 should not fit with a light');
});
test('AR light on a polymer handguard is fixed by a three-part chain', async p => {
  const h = helpers(p); await h.open(); await h.gun('ar15');
  await h.pick('Light', 'TLR-1 HL');
  const iss = await h.issues();
  assert(iss.some(t => t.includes('low-profile gas block') && t.includes('MK16') && t.includes('rail section')), 'chain fix expected: ' + iss);
  await h.addFirstFix();
  eq(await h.issues(), [], 'chain fix resolves everything');
  const st = await h.state();
  eq(st.picks.handguard, 'geissele-super-modular-rail-mk16-13-5', 'handguard slot gets the MK16');
});
test('optic mounts swap when the optic changes', async p => {
  const h = helpers(p); await h.open(); await h.gun('ar15');
  await h.pick('Optic', 'Micro T-2'); await h.addFirstFix();
  await h.pick('Optic', 'Strike Eagle');
  assert((await h.issues()).some(t => t.includes('30 mm mount')), 'LPVO needs a 30 mm mount');
  await h.addFirstFix();
  const st = await h.state();
  assert(st.extras.includes('vortex-sport-cantilever-30-mm-mount') && !st.extras.includes('unity-tactical-fast-micro-mount'), 'Micro mount replaced by the 30 mm mount');
});
test('large-pin lower, commercial tube and forend clash are flagged', async p => {
  const h = helpers(p); await h.open(); await h.gun('ar15');
  await h.setup('Trigger pins', 'Large'); await h.setup('Buffer tube', 'Commercial');
  await h.pick('Trigger', 'SSA-E'); await h.pick('Stock', 'Bravo');
  const iss = await h.issues();
  assert(iss.some(t => t.startsWith('✕') && t.includes('SSA-E')), 'SSA-E should not fit a large-pin lower');
  assert(iss.some(t => t.includes('Add Mil-spec carbine buffer tube kit')), 'stock should offer the buffer tube');
  await h.gun('rem-870'); await h.pick('Forend', 'MOE forend'); await h.pick('Light', 'TL-Racker');
  assert((await h.issues()).some(t => t.includes('Clashes')), 'two forends should clash');
});
test('K vs RMSc footprints and required steel mag catch', async p => {
  const h = helpers(p); await h.open(); await h.gun('sig-p365');
  await h.setup('Model', 'P365 (no optic cut)'); await h.pick('Optic', '507K');
  assert((await h.issues()).some(t => t.includes('Add RMSc optic cut')), 'original P365 needs an optic cut');
  await h.gun('glock-43x-48'); await h.pick('Magazine', 'S15');
  assert((await h.issues()).some(t => t.includes('Add Steel magazine catch')), 'S15 needs the steel catch');
});

// ---------- flow ----------
test('builds start with firearm selection and setup', async p => {
  const h = helpers(p); await h.open();
  eq(await p.evaluate(() => bStage), 'pick', 'fresh visit starts on the firearm screen');
  eq(await p.locator('#pickGrid .gun').count(), 17, 'all firearms listed');
  await p.click('#pickType [data-t=Rifle]');
  eq(await p.locator('#pickGrid .gun').count(), 3, 'rifle filter');
  await p.click('#pickGrid [data-gun=ar15]');
  assert(await p.isVisible('#bSetup'), 'AR goes to setup');
  await p.locator('#setupOpts .choice', { hasText: 'A2 carry handle' }).click();
  assert(await p.isVisible('#setupHost svg g:not([style*="display:none"]) path.fin-a[fill-rule]'), 'carry handle drawn');
  await p.click('#setupGo'); await h.pick('Optic', 'EXPS3');
  await p.click('#bChangeGun'); await p.click('#pickType [data-t=""]'); await p.click('#pickGrid [data-gun="rem-870"]');
  assert(await p.isVisible('#askYes'), 'switching guns with picks asks first');
  await p.click('#askYes');
  eq((await h.state()).platform, 'rem-870', 'switched to the 870');
});

// ---------- share links & examples ----------
test('pasting a share link into an open tab loads it', async p => {
  const h = helpers(p); await h.open(); await h.gun('ar15'); await h.pick('Optic', 'EXPS3');
  const link = await p.evaluate(() => shareLink(build));
  await h.gun('glock-19');
  await p.evaluate(l => { location.hash = l.split('#')[1]; }, link); await p.waitForTimeout(300);
  eq((await h.state()).platform, 'ar15', 'hash change opens the shared build');
});
test('a share link reopens the same build', async p => {
  const h = helpers(p); await h.open(); await h.gun('glock-19');
  await h.pick('Optic', 'RMR Type 2'); await h.addFirstFix(); await h.pick('Light', 'TLR-7A');
  await p.fill('#bName', 'My carry gun');
  const before = await h.state();
  const link = await p.evaluate(() => shareLink(build));
  assert(link.includes('#build='), 'link carries the build');
  await p.evaluate(() => localStorage.clear());
  await p.goto('about:blank'); await p.goto(link); await p.waitForSelector('#bParts:not([hidden])');
  const after = await h.state();
  eq([after.platform, after.picks, after.extras], [before.platform, before.picks, before.extras], 'same build after opening the link');
  eq(await p.inputValue('#bName'), 'My carry gun', 'name travels too');
  assert(!(await p.evaluate(() => location.hash)), 'link hash is cleared after opening');
  await p.goto('about:blank'); await p.goto(URL + '#build=garbage'); await p.waitForTimeout(200);
  assert((await p.textContent('.toast')).includes("couldn't be opened"), 'bad links fail gently');
});
test('example builds open and fit', async p => {
  const h = helpers(p); await h.open();
  eq(await p.locator('#pickExamples .example').count(), 3, 'three examples');
  for (let i = 0; i < 3; i++) {
    if (!(await p.isVisible('#bPick'))) await p.click('#stepper [data-st=pick]');
    await p.click(`#pickExamples [data-ex="${i}"]`);
    if (await p.isVisible('#askYes')) await p.click('#askYes');
    eq(await p.evaluate(() => bStage), 'parts', 'example opens the parts screen');
    eq(await h.issues(), [], `example ${i} fits cleanly`);
  }
});

// ---------- views ----------
test('rear view reacts to picks like the side view', async p => {
  const h = helpers(p); await h.open(); await h.gun('glock-19');
  await p.click('#viewSeg [data-v=rear]');
  await h.pick('Holster', 'LightTuck'); await h.pick('Light', 'TLR-1');
  assert(await p.isVisible('#svgHost g.acc.on[data-slot="holster"]'), 'holster shows from behind');
  assert(await p.isVisible('#svgHost g.acc.on[data-slot="light"]'), 'light shows from behind');
  await p.locator('#strip button', { hasText: 'Optic' }).first().click();
  assert(await p.isVisible('#svgHost g.acc.ghost[data-slot="optic"]'), 'open optic slot shows a preview');
  assert((await p.textContent('#stageCap')).includes('Iron sights'), 'caption explains the sight picture');
});
test('photos load and the theme toggle sticks', async p => {
  const h = helpers(p); await h.open();
  await p.click('nav.tabs button[data-view=catalog]'); await p.waitForTimeout(400);
  const imgs = await p.evaluate(() => [...document.querySelectorAll('#cRows img')].map(i => [i.complete, i.naturalWidth]));
  assert(imgs.length >= 40 && imgs.every(([c, w]) => !c || w > 0), 'catalog photos load');
  await p.click('#themeBtn'); const t = await p.evaluate(() => document.documentElement.dataset.theme);
  await p.reload(); eq(await p.evaluate(() => document.documentElement.dataset.theme), t, 'theme remembered');
});

// ---------- data ----------
test('backup, restore, in-page confirm and old-save upgrade', async p => {
  const h = helpers(p); await h.open();
  await p.click('#dataMenu summary'); await p.click('[data-act=export-json]');
  const backup = await p.inputValue('#txtArea'); await p.click('#txtClose');
  assert(JSON.parse(backup).parts.length >= 60, 'backup has the catalog');
  await p.click('nav.tabs button[data-view=catalog]');
  const n0 = await p.evaluate(() => db.parts.length);
  await p.locator('#cRows tr').first().click(); await p.click('#dlgPart [data-delete]'); await p.click('#askYes');
  eq(await p.evaluate(() => db.parts.length), n0 - 1, 'delete works through the in-page confirm');
  await p.click('#dataMenu summary'); await p.click('[data-act=import-json]');
  await p.fill('#txtArea', 'nope'); await p.click('#txtGo');
  assert(await p.isVisible('#txtErr'), 'bad backup shows an error');
  await p.$eval('#txtArea', (el, v) => { el.value = v; }, backup); await p.click('#txtGo'); await p.click('#askYes');
  eq(await p.evaluate(() => db.parts.length), n0, 'restore brings the part back');
  await p.evaluate(() => { const d = JSON.parse(localStorage.getItem('partsbin.v1')); d.version = 1; d.parts.forEach(x => { delete x.needs; delete x.sources; }); localStorage.setItem('partsbin.v1', JSON.stringify(d)); });
  await p.reload();
  assert(await p.evaluate(() => db.version === DATA_VERSION && db.parts.find(x => x.id === 'trijicon-rmr-type-2').needs.length > 0), 'old saves upgrade in place');
});

// ---------- layouts ----------
test('desktop: steps above the gun, stage size fixed across steps, Next always on screen', async p => {
  const h = helpers(p); await h.open(); await h.gun('ar15');
  const order = await p.evaluate(() => document.querySelector('#strip').getBoundingClientRect().bottom <= document.querySelector('#stage').getBoundingClientRect().top);
  assert(order, 'steps sit above the gun');
  const seen = new Set(); let nextOk = true;
  const n = await p.locator('#strip button').count();
  for (let i = 0; i < n; i++) {
    await p.locator('#strip button').nth(i).click();
    const r = await p.evaluate(() => { const st = document.querySelector('#stage').getBoundingClientRect(); return [Math.round(st.width) + 'x' + Math.round(st.height), document.querySelector('#pkGo').getBoundingClientRect().bottom <= innerHeight]; });
    seen.add(r[0]); nextOk = nextOk && r[1];
  }
  eq(seen.size, 1, 'stage keeps one size on every step');
  assert(nextOk, 'Next button visible on every step');
  const widths = await p.$$eval('#strip button', bs => new Set(bs.map(b => Math.round(b.getBoundingClientRect().width))).size);
  eq(widths, 1, 'step buttons share one width');
}, { viewport: { width: 1366, height: 768 } });

test('phone layout: no sideways scroll, pinned stage, tabs, tap tips', async p => {
  const h = helpers(p); await h.open();
  eq(await p.evaluate(() => document.documentElement.scrollWidth), 390, 'firearm screen fits');
  await h.gun('glock-19'); await h.pick('Optic', 'RMR Type 2');
  eq(await p.evaluate(() => document.documentElement.scrollWidth), 390, 'parts screen fits');
  await p.evaluate(() => scrollBy(0, 500)); await p.waitForTimeout(200);
  assert(await p.evaluate(() => document.querySelector('#buildbar').getBoundingClientRect().top < 80), 'build bar stays at the top');
  await p.click('#bbFit'); await p.waitForTimeout(500);
  eq(await p.evaluate(() => document.querySelector('#bParts').dataset.mp), 'fit', 'fit chip opens the fit tab');
  await p.locator('#pFit .tip').tap(); await p.waitForTimeout(150);
  assert(await p.isVisible('#tipPop'), 'tip opens on tap');
}, { ...devices['iPhone 13'] });

// ---------- runner ----------
(async () => {
  const browser = await chromium.launch();
  let failed = 0;
  for (const t of tests.filter(t => !only || t.name.includes(only))) {
    const ctx = await browser.newContext(t.ctx);
    const page = await ctx.newPage();
    const errors = [];
    page.on('pageerror', e => errors.push(e.message));
    try {
      await t.fn(page);
      if (errors.length) throw new Error('page errors: ' + errors.join(' | '));
      console.log('✓', t.name);
    } catch (e) {
      failed++; console.log('✗', t.name, '\n   ', e.message.split('\n')[0]);
    }
    await ctx.close();
  }
  await browser.close();
  console.log(failed ? `\n${failed} failed` : '\nall passed');
  process.exit(failed ? 1 : 0);
})();
