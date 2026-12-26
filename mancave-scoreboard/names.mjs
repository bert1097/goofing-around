// The demo uses real players and teams. Pages and pictures made from it for Bounty may not, so they get
// made-up players, and cities in place of team names.
import { readFileSync } from 'node:fs';

const FIRST = ['Cole', 'Marcus', 'Dante', 'Eli', 'Trey', 'Andre', 'Wes', 'Jalen', 'Nico', 'Reggie'];
const LAST = ['Harlow', 'Beckett', 'Vance', 'Ridgeway', 'Mercer', 'Tolliver', 'Pruitt', 'Dawes', 'Langford', 'Sayre', 'Colter', 'Bishop', 'Marsh', 'Quill', 'Hollis', 'Ames', 'Drummond', 'Pike', 'Rowe', 'Stroud', 'Easton', 'Falk', 'Garrity', 'Hale', 'Ives', 'Jessup', 'Keene', 'Lomax', 'Maddox', 'Nash', 'Oakes', 'Penn', 'Rusk', 'Shaw', 'Thorne', 'Upton', 'Voss', 'Wilder', 'York', 'Zeller', 'Abbott', 'Boone', 'Crane', 'Dunn', 'Ellery'];
const CITY = { ARI: 'ARIZONA', ATL: 'ATLANTA', BAL: 'BALTIMORE', BUF: 'BUFFALO', CAR: 'CAROLINA', CHI: 'CHICAGO', CIN: 'CINCINNATI', CLE: 'CLEVELAND', DAL: 'DALLAS', DEN: 'DENVER', DET: 'DETROIT', GB: 'GREEN BAY', HOU: 'HOUSTON', IND: 'INDY', JAX: 'JAX', KC: 'KANSAS CITY', LAC: 'LA', LAR: 'LA', LV: 'LAS VEGAS', MIA: 'MIAMI', MIN: 'MINNESOTA', NE: 'NEW ENGLAND', NO: 'NEW ORLEANS', NYG: 'NEW YORK', NYJ: 'NEW YORK', PHI: 'PHILLY', PIT: 'PITTSBURGH', SEA: 'SEATTLE', SF: 'SAN FRAN', TB: 'TAMPA', TEN: 'TENNESSEE', WAS: 'WASHINGTON' };
const words = (s) => s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');

export function withoutRealNames(file) {
  let html = readFileSync(file, 'utf8');
  const players = [...html.matchAll(/\[(?:'([^'\n]+)'|"([^"\n]+)"),'[A-Z]{2,3}','(?:QB|RB|WR|TE|K)',/g)].map((m) => m[1] || m[2]).filter((n) => n.includes(' '));
  const teams = [...html.matchAll(/\b([A-Z]{2,3}):'([A-Z0-9 ]+)'/g)].filter((m) => CITY[m[1]]);
  if (players.length < 10 || players.length > LAST.length || teams.length < 32) throw new Error(`the demo's player or team list has changed (${players.length} players, ${teams.length} teams), so a real name could show. Update names.mjs.`);
  const surname = (n) => n.split(' ').slice(1).join(' ').toUpperCase();
  const swap = players.map((n, i) => [n, FIRST[i % FIRST.length] + ' ' + LAST[i]]);
  for (const [real, other] of swap) html = html.replaceAll(real, other);
  for (const [real, other] of swap) html = html.replace(new RegExp(`\\b${words(surname(real))}\\b`, 'g'), surname(other));
  for (const [all, code, name] of teams) {
    html = html.replace(all, `${code}:'${CITY[code]}'`);
    const title = name[0] + name.slice(1).toLowerCase(), city = CITY[code][0] + CITY[code].slice(1).toLowerCase();
    html = html.replaceAll(`${title} defense`, `${city} defense`);
  }
  const left = [...players, ...teams.map((t) => `'${t[2]}'`)].filter((n) => html.includes(n));
  if (left.length) throw new Error('real names are still there: ' + left.join(', '));
  return { html, players };
}
