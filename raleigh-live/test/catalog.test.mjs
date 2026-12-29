// Checks the shipped data files without the network. tools/vet_layers.py checks the layers live.
import assert from 'node:assert/strict'; import { readFileSync, existsSync } from 'node:fs'; import { test } from 'node:test';
const load = p => JSON.parse(readFileSync(new URL('../public/' + p, import.meta.url)));
const layers = load('layers.json');
test('every city layer is complete and comes from the city or the county', () => {
  assert.ok(layers.length >= 120); assert.equal(new Set(layers.map(l => l.id)).size, layers.length); assert.equal(new Set(layers.map(l => l.label)).size, layers.length);
  for (const l of layers) {
    assert.match(l.id, /^[a-z0-9-]+$/); assert.ok(['point', 'line', 'polygon'].includes(l.geom), l.id); assert.ok(l.label && l.group && l.where, l.id);
    assert.match(l.url, /^https:\/\/services1?\.arcgis\.com\/(v400IkDOw1ad7Yad|a7CWfuGP5ZnLYE7I)\/.+\/FeatureServer\/\d+$/i, l.id);
    assert.ok(l.titleField || l.fields.length, `${l.id} would ask for every field`);
  }
});
test('no layer asks for contact details or staff names', () => {
  for (const l of layers) for (const [f] of l.fields) assert.doesNotMatch(f, /e_?mail|created_?user|last_edited|^creator$|^editor$|owner_?name|contact/i, `${l.id} ${f}`);
});
test('police and fire dots are rounded, and sensitive reports are left out', () => {
  for (const id of ['police-incidents-latest-day', 'police-incidents-90-days', 'fire-incidents-past-month']) assert.equal(layers.find(l => l.id === id).blur, true, id);
  for (const l of layers.filter(l => l.id.startsWith('police-incidents'))) { assert.match(l.where, /crime_category IN \(/); assert.doesNotMatch(l.where.split(') AND')[0], /SEX|JUVENILE|SUICIDE|KIDNAP|MISSING/); }
});
test('the poetry trail names the poem and poet, not the text', () => assert.deepEqual(layers.find(l => l.id === 'poetry-trail').fields, [['Author', 'Poet']]));
test('building tiles are there for downtown at each zoom', () => {
  const b = load('data/buildings.json'); assert.ok(b.city > 180000 && b.total === b.city + b.osm);
  for (const z of [12, 13, 14]) { const n = 2 ** z, lat = 35.7766 * Math.PI / 180, x = Math.floor((180 - 78.6391) / 360 * n), y = Math.floor((1 - Math.asinh(Math.tan(lat)) / Math.PI) / 2 * n); assert.ok(existsSync(new URL(`../public/tiles/b/${z}/${x}/${y}.pbf`, import.meta.url)), `${z}/${x}/${y}`); }
});
