// The wall scoreboard sample product. Made by goofing-around/mancave-scoreboard/bounty (pack.mjs).
import { after, before, describe, it } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { worker } from './helpers/market.mjs';
import { launch, open, startDemo } from './helpers/browser.mjs';

const { Core } = worker;
const NAME = /*NAME*/ '';
const SELLER = /*SELLER*/ '';
const seeded = async () => { const db = Core.emptyDb(); await Core.seed(db, async (p) => 'plain:' + p); return db; };
const as = (db, email) => {
  const core = Core.createCore({ db, files: true });
  const userId = db.users.find((u) => u.email === email).id;
  return async (path) => { const o = await core.handle({ method: 'GET', path, userId }); assert.equal(o.status, 200, path); return o.body; };
};

describe('the wall scoreboard sample', () => {
  it('is listed for sellers, with every part of its kit covered', async () => {
    const db = await seeded();
    const { products } = await as(db, 'priya@example.com')('/products');
    const p = products.find((x) => x.name === NAME);
    assert.ok(p && p.joined);
    const { kit } = await as(db, SELLER)(`/products/${p.id}/kit`);
    assert.deepEqual(kit.checklist.filter((c) => !c.done), []);
    assert.equal((await as(db, 'priya@example.com')('/deals')).deals.filter((d) => d.productId === p.id).length, 3);
  });
  it('is added once to data saved earlier, and loses nothing', () => {
    for (const name of ['saved-before-contacts', 'saved-before-kits', 'saved-before-tasks']) {
      const { db } = JSON.parse(readFileSync(new URL(`fixtures/${name}.json`, import.meta.url), 'utf8'));
      const before = { products: db.products.length, deals: db.deals.length };
      Core.addWallBoard(db);
      assert.deepEqual([db.products.length, db.deals.length], [before.products + 1, before.deals + 3], name);
      const once = JSON.stringify(db);
      Core.addWallBoard(db);
      assert.equal(JSON.stringify(db), once);
      const ids = Object.values(db).filter(Array.isArray).flat().map((x) => x.id);
      assert.equal(new Set(ids).size, ids.length, 'no id is used twice');
    }
  });
  describe('in the browser', () => {
    let browser, demo;
    before(async () => { browser = await launch(); demo = await startDemo(); });
    after(async () => { await browser.close(); await demo.stop(); });
    it('a seller can start selling it, see the picture and download the files', async () => {
      const tab = await open(browser, demo.url, { size: 'phone' });
      await tab.act('[data-act="demo"][data-email="rep@example.com"]');
      await tab.visit('market');
      const href = await tab.page.locator('main a', { hasText: NAME }).first().getAttribute('href');
      await tab.visit(href.slice(1));
      await tab.act('[data-act="join"]');
      await tab.visit(href.slice(1).replace('product', 'kit'));
      const item = (title) => tab.page.locator('.kit-item', { has: tab.page.locator('.kit-head strong', { hasText: title }) }).first();
      await item('Picture of the board').locator('[data-act="kit-file"]').click();
      const img = tab.page.locator('dialog.viewer img');
      await img.waitFor();
      assert.ok(await img.evaluate(async (i) => { await i.decode(); return i.naturalWidth > 500 && i.getBoundingClientRect().right <= innerWidth; }));
      await tab.page.locator('dialog.viewer [data-close]').click();
      for (const title of ['One-pager', 'Price sheet']) {
        const [file] = await Promise.all([tab.page.waitForEvent('download'), item(title).locator('[data-act="kit-file"]').click()]);
        const bytes = readFileSync(await file.path());
        const row = await tab.page.evaluate((n) => JSON.parse(localStorage.getItem('bounty.db')).files.find((f) => f.name === n), file.suggestedFilename());
        assert.equal(bytes.length, row.size);
        assert.equal(Core.fileType(row.name, bytes), row.type);
      }
      assert.deepEqual(tab.errors, []);
      await tab.close();
    });
  });
});
