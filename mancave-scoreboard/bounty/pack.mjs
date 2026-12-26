// Puts the scoreboard on Bounty as a sample product. See README.md.
//   node pack.mjs art              redraw the picture and one-pager from the demo
//   node pack.mjs check <bounty>   rehearse on a copy of the Bounty repo and run its tests; changes nothing there
//                                  (--quick runs only this product's tests; --keep leaves the copy to look at)
//   node pack.mjs add <bounty>     write it into the Bounty repo, ready for a pull request
import { cpSync, existsSync, mkdirSync, mkdtempSync, readFileSync, rmSync, symlinkSync, writeFileSync } from 'node:fs';
import { spawnSync } from 'node:child_process';
import { createRequire } from 'node:module';
import { tmpdir } from 'node:os';
import path from 'node:path';
import vm from 'node:vm';
import { content } from './content.mjs';
import { withoutRealNames } from '../names.mjs';

const here = import.meta.dirname, made = path.join(here, 'made');
const read = (f) => readFileSync(f, 'utf8');
const product = JSON.parse(read(path.join(here, 'product.json')));
const c = content(product);
const demoFile = path.resolve(here, product.demoFile);
const stop = (why) => { console.error('Stopped: ' + why); process.exit(1); };
const esc = (s) => String(s).replace(/[&<>"]/g, (x) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' })[x]);

async function art() {
  let chromium;
  try { ({ chromium } = createRequire(import.meta.url)('playwright')); } catch { stop('this needs Playwright: npm install playwright && npx playwright install chromium'); }
  mkdirSync(made, { recursive: true });
  const browser = await chromium.launch();
  try {
    const page = await browser.newPage({ viewport: { width: 1500, height: 1100 }, deviceScaleFactor: 1.25, reducedMotion: 'no-preference' });
    const { html } = withoutRealNames(demoFile);
    await page.setContent(html);
    await page.waitForTimeout(700); // the ticker has a whole word on it
    const picture = await page.locator('#board').screenshot({ path: path.join(made, 'picture.jpg'), type: 'jpeg', quality: 78 });
    const o = c.onePager;
    await page.setContent(`<style>body{font:15px/1.5 Arial,sans-serif;color:#1c1c1a;margin:0}img{width:100%;display:block}h1{font-size:34px;margin:26px 0 4px}.pitch{font-size:17px;margin:0 0 18px}ul{padding-left:20px;margin:0 0 20px}li{margin:5px 0}.price{font-weight:bold}.by{margin-top:28px;color:#555;font-size:12px}</style>
      <img src="data:image/jpeg;base64,${picture.toString('base64')}"><h1>${esc(product.name)}</h1><p class="pitch">${esc(c.listing.pitch)}</p><ul>${o.lines.map((l) => `<li>${esc(l)}</li>`).join('')}</ul>
      <p class="price">${esc(o.price)}</p><p>${esc(o.split)}</p><p>${esc(o.order)}</p><p class="by">${esc(product.seller.company)} is a made-up company. This is a sample listing.</p>`);
    await page.pdf({ path: path.join(made, 'one-pager.pdf'), format: 'Letter', printBackground: true, margin: { top: '0.6in', bottom: '0.6in', left: '0.7in', right: '0.7in' } });
  } finally { await browser.close(); }
  console.log('Drew made/picture.jpg and made/one-pager.pdf from the demo.');
}

const nameOnDemo = () => (/<h1>([^<]+)<\/h1>/.exec(read(demoFile)) || [])[1] || 'nothing';

// Runs the listing and kit through Bounty's own rules, so a word that no longer fits is caught here.
function followsTheRules(bounty) {
  const src = ['input', 'options', 'products', 'kits'].map((f) => read(path.join(bounty, `src/core/${f}.js`))).join('\n');
  const rules = vm.runInNewContext(src + '\n({ readProduct, readKitItem })');
  const same = (what, given, kept) => { for (const [k, v] of Object.entries(given)) if (JSON.stringify(kept[k]) !== JSON.stringify(v) && kept[k] !== undefined && !Array.isArray(v)) stop(`${what}: "${k}" does not fit on Bounty as written`); };
  same('listing', c.listing, rules.readProduct(c.listing));
  for (const [, i] of c.kit) if (!i.file) same('kit item ' + i.title, { title: i.title, body: i.body || '', url: i.url || '' }, rules.readKitItem({ ...i, kind: i.url ? 'link' : 'text' }));
}

function add(bounty) {
  const at = (f) => path.join(bounty, f);
  if (!existsSync(at('src/core/demo.js'))) stop(bounty + ' is not the Bounty repo');
  followsTheRules(bounty);
  const files = {
    picture: [product.name + '.jpg', 'image/jpeg', readFileSync(path.join(made, 'picture.jpg'))],
    onePager: [product.name + ' one-pager.pdf', 'application/pdf', readFileSync(path.join(made, 'one-pager.pdf'))],
    priceSheet: [product.name + ' price sheet.csv', 'text/csv', Buffer.from('\ufeff' + c.priceSheet)],
  };
  const keys = { picture: 'wall-board-picture', onePager: 'wall-board-one-pager', priceSheet: 'wall-board-price-sheet' };
  const kit = c.kit.map(([section, i]) => [section, i.file ? { ...i, file: { name: files[i.file][0], type: files[i.file][1], size: files[i.file][2].length, blobKey: keys[i.file] } } : i]);
  const data = { seller: c.seller, listing: c.listing, kit, deals: c.deals };
  const put = (text, marker, value) => { if (!text.includes(marker)) stop('missing ' + marker); return text.replace(marker, () => value); };

  writeFileSync(at('src/core/demo-wall-board.js'), put(read(path.join(here, 'sample.js')), '/*DATA*/ null', JSON.stringify(data, null, 2)));
  writeFileSync(at('src/app/sample-files-wall-board.js'), `// The wall scoreboard's files. Their rows are in src/core/demo-wall-board.js.\nObject.assign(SAMPLE_FILES, ${JSON.stringify(Object.fromEntries(Object.keys(files).map((k) => [keys[k], files[k][2].toString('base64')])), null, 2)});\n`);
  let test = put(read(path.join(here, 'sample.test.mjs')), "/*NAME*/ ''", JSON.stringify(product.name));
  test = put(test, "/*SELLER*/ ''", JSON.stringify(product.seller.email));
  writeFileSync(at('tests/wall-board.test.mjs'), test);

  // The few lines that switch it on. Each is skipped when it is already there.
  const edit = (file, find, replace, has) => {
    const text = read(at(file));
    if (text.includes(has)) return;
    if (text.split(find).length !== 2) stop(`${file} has changed, so this line needs adding by hand: ${has}`);
    writeFileSync(at(file), text.replace(find, () => replace));
  };
  edit('src/core.js', '/* include: core/demo.js */\n', '/* include: core/demo.js */\n/* include: core/demo-wall-board.js */\n', 'core/demo-wall-board.js');
  edit('src/core.js', ' addSampleKit,', ' addSampleKit, addWallBoard,', 'addWallBoard,');
  edit('src/app.js', '/* include: app/sample-files.js */\n', '/* include: app/sample-files.js */\n/* include: app/sample-files-wall-board.js */\n', 'sample-files-wall-board.js');
  edit('src/core/demo.js', '  addSampleKit(db);\n  return true;', '  addSampleKit(db);\n  addWallBoard(db);\n  return true;', 'addWallBoard(db);');
  edit('src/app/api.js', '  C.addSampleKit(localDb);', '  C.addWallBoard(localDb);\n  C.addSampleKit(localDb);', 'C.addWallBoard(localDb);');
  // One existing test counts the sample products.
  const rules = read(at('tests/rules.test.mjs')), count = /(get\(admin, '\/admin'\)\)\.products\.length, )(\d+)/;
  if (!count.test(rules)) stop('tests/rules.test.mjs no longer counts the sample products the way this expects');
  const others = JSON.parse(spawnSync('git', ['show', 'HEAD:tests/rules.test.mjs'], { cwd: bounty, encoding: 'utf8' }).stdout.match(count)[2]);
  const inHead = spawnSync('git', ['cat-file', '-e', 'HEAD:src/core/demo-wall-board.js'], { cwd: bounty }).status === 0;
  writeFileSync(at('tests/rules.test.mjs'), rules.replace(count, (_, a) => a + (others + (inHead ? 0 : 1))));
}

const [command, where] = process.argv.slice(2);
if (command === 'art') {
  await art();
} else if ((command === 'check' || command === 'add') && where) {
  const bounty = path.resolve(where);
  const onDemo = nameOnDemo(), differs = onDemo !== product.name;
  const naming = `the demo says "${onDemo}" and product.json says "${product.name}"`;
  if (differs && command === 'add') stop(naming + ', so the picture would show the wrong name. Update whichever is out of date.');
  await art();
  if (command === 'add') {
    add(bounty);
    console.log(`Added ${product.name} to ${bounty}. Next: npm test there, then open a pull request.`);
  } else {
    const copy = mkdtempSync(path.join(tmpdir(), 'bounty-check-'));
    cpSync(bounty, copy, { recursive: true, filter: (f) => !/\/(node_modules|\.wrangler|dist)$/.test(f) });
    if (existsSync(path.join(bounty, 'node_modules'))) symlinkSync(path.join(bounty, 'node_modules'), path.join(copy, 'node_modules'));
    add(copy);
    const quick = process.argv.includes('--quick'); // only this product's tests, while writing
    const run = quick ? spawnSync('sh', ['-c', 'python3 build.py && node --test --test-reporter=spec tests/wall-board.test.mjs'], { cwd: copy, encoding: 'utf8' }) : spawnSync('npm', ['test'], { cwd: copy, encoding: 'utf8' });
    writeFileSync(path.join(tmpdir(), 'bounty-check.log'), run.stdout + run.stderr);
    console.log((run.stdout.match(/^ℹ (tests|pass|fail) \d+$/gm) || ['no test counts']).join('\n'));
    if (run.status) { console.log(run.stdout.slice(-3000)); stop('the rehearsal failed. The copy is in ' + copy); }
    if (process.argv.includes('--keep')) console.log('The copy is in ' + copy); else rmSync(copy, { recursive: true });
    if (quick) console.log('Quick run: only the new tests. Run it without --quick before adding.');
    else console.log(differs ? `The rehearsal passed, but it is not ready to add: ${naming}.` : 'The rehearsal passed. Ready to add.');
  }
} else {
  stop('say what to do: art, check <bounty repo> or add <bounty repo>');
}
