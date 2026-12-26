// Builds the product site from the demo board: node mancave-scoreboard/site/build.mjs
// The board itself is taken from ../index.html, and the name, sizes and prices from ../bounty/product.json,
// so neither is ever copied by hand. Edit page.html, not index.html.
import { readFileSync, writeFileSync } from 'node:fs';
import path from 'node:path';
import { withoutRealNames } from '../names.mjs';

const at = (f) => path.join(import.meta.dirname, f);
const p = JSON.parse(readFileSync(at('../bounty/product.json'), 'utf8'));
const { html } = withoutRealNames(at('../index.html'));
const usd = (n) => '$' + Math.round(n).toLocaleString('en-US');
const between = (a, b) => { const i = html.indexOf(a), j = html.indexOf(b, i); if (i < 0 || j < 0) throw new Error(`the demo no longer has "${a}" followed by "${b}"`); return html.slice(i, j); };
const swap = (text, find, put) => { if (!text.includes(find)) throw new Error('missing: ' + find); return text.replaceAll(find, () => put); };

let engine = between('// Lettering:', '/* ---------- controls ---------- */');
engine = swap(engine, 'document.getElementById(i)', '(document.getElementById(i)||{})');
engine = swap(engine, "KEY='mancave-scoreboard-v1'", "KEY='scoreboard-site-v1'");
const board = /<div class="board" id="board">[\s\S]*?<\/svg>\s*<\/div>/.exec(html)[0];

let page = readFileSync(at('page.html'), 'utf8');
page = swap(page, '/*BOARD CSS*/', between('/* The board:', '.bar{'));
page = swap(page, '<!--BOARD-->', board);
page = swap(page, '/*ENGINE*/', engine);
const facts = { name: p.name, company: p.seller.company, size: p.size, smallSize: p.smallSize, depth: p.depth, price: usd(p.price), smallPrice: usd(p.smallPrice), each: usd(p.price / p.leagueSize), leagueSize: p.leagueSize, seasonFee: usd(p.seasonFee), buildWeeks: p.buildWeeks, orderBy: p.orderBy };
page = page.replace(/\{\{(\w+)\}\}/g, (all, k) => { if (!(k in facts)) throw new Error('unknown ' + all); return String(facts[k]).replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`); });
writeFileSync(at('index.html'), page);
console.log(`Built the ${p.name} site (${Math.round(page.length / 1024)} KB).`);
