// ---------- the wall scoreboard, a sample product ----------
// Made by goofing-around/mancave-scoreboard/bounty (pack.mjs). Change it there and run it again, not here.
const WALL_BOARD = /*DATA*/ null;

// Adds the product, its made-up seller, its sales kit and Priya's deals. Runs once per set of sample data,
// including data already saved in a browser, and leaves everything else as it was.
function addWallBoard(db) {
  if (db.wallBoard) return;
  const sample = db.users.find((u) => u.email === 'producer@example.com');
  if (!sample || db.users.some((u) => u.email === WALL_BOARD.seller.email)) return;
  db.wallBoard = true;
  for (const t of Object.keys(TABLES)) if (!db[t]) db[t] = [];
  const now = Date.now(), ago = (days) => Math.round(now - days * 864e5);
  const day = (n) => new Date(now + n * 864e5 - new Date().getTimezoneOffset() * 6e4).toISOString().slice(0, 10);
  const add = (table, row) => { db[table].push(Object.assign(row, { id: db.seq++ })); return row; };

  const seller = add('users', Object.assign({ role: 'producer', pass: sample.pass, agreedAt: ago(16), createdAt: ago(16) }, WALL_BOARD.seller));
  const p = add('products', Object.assign({ producerId: seller.id, status: 'active', createdAt: ago(15) }, readProduct(WALL_BOARD.listing)));
  const place = {};
  WALL_BOARD.kit.forEach(([section, { file, ...f }], n) => {
    const row = file ? add('files', Object.assign({ ownerId: seller.id, createdAt: ago(14) }, file)) : null;
    place[section] = (place[section] || 0) + 1;
    add('kit_items', Object.assign({ productId: p.id, section, kind: file ? 'file' : f.url ? 'link' : 'text', useWhen: '', audience: 'sellers', channel: '', body: '', url: '', fileId: row && row.id, position: place[section] - 1, opens: 7 - (n % 4), createdAt: ago(14), updatedAt: null }, f));
  });

  const priya = db.users.find((u) => u.email === 'priya@example.com');
  if (priya) {
    add('engagements', { productId: p.id, repId: priya.id, createdAt: ago(14) });
    for (const { age, confirmed, next, inDays, touches, ...f } of WALL_BOARD.deals) {
      const won = f.stage === 'won';
      const d = add('deals', Object.assign({ productId: p.id, repId: priya.id, email: '', phone: '', monthly: 0, notes: '', nextStep: next || '', nextDate: next ? day(inDays) : '', createdAt: ago(age), wonAt: won ? ago(age * 0.4) : null, commission: won ? commissionFor(p, f.value) : null, confirmedAt: won && confirmed ? ago(age * 0.3) : null, paidAt: null }, f));
      for (const [type, note, days] of touches) add('activities', { dealId: d.id, userId: priya.id, type, note, at: ago(days) });
    }
  }
  upgradeDb(db); // turns the customers above into contacts
}
