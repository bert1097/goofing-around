# Grain & Ember

> Personal side project for goofing around. It is **not** part of Brett AI and
> should not be picked up by any Brett AI tooling, scanners, or indexes.

A tiny falling-sand toy in a single HTML file. Open `index.html` in a browser.

## Elements

| Key | Element | Behavior |
| --- | ------- | -------- |
| 1 | Sand  | Falls and piles up; sinks through liquids |
| 2 | Water | Flows and spreads; puts out fire |
| 3 | Stone | Doesn't move |
| 4 | Plant | Drinks nearby water and grows; flammable |
| 5 | Fire  | Burns out, spreads to plants and oil |
| 6 | Oil   | Floats on water; very flammable |
| 7 | Lava  | Slow liquid; ignites things, turns water to stone |
| 8 | Steam | Rises, sometimes condenses back to water |
| 9 | Smoke | Rises and fades |
| 0 | Eraser | Digs a hole (right-click works too) |

Space pauses. The Rain and Meteor buttons do what you'd expect.

---

# 2 Minute Drill

`two-minute-drill/index.html` is a single-file football game: take over a real
end-of-game drive the coach lost and try to change the ending. You get the same
score, clock, field position and timeouts, then call every play.

Drives included: Super Bowl XLIX (Seahawks at the 1), the 2020 NFC Championship
(Packers, 1st & goal at the 8), Super Bowl LI (Falcons in field-goal range),
Super Bowl XXXIX (Eagles' slow drive) and the 2021 NFC Wild Card (Cowboys, 14
seconds). There's also a random late-game deficit mode.

- **Tempo**: hurry-up, huddle or milk the clock decides how much clock runs
  before the next snap.
- **Clock rules**: incompletions stop the clock, out of bounds stops it inside
  5:00, there's a two-minute warning, and spiking or kneeling costs a down.
- **The field**: a vertical, behind-the-offense camera like Madden's. All 22
  players are numbered dots from that game's lineups, and every snap animates:
  routes, throws, runs, sacks, kicks. Players ease to a stop, a callout marks
  the result at the whistle, and the teams jog back to the line. Tap the field
  to skip a replay.
- **Play card**: above the call sheet, the last play (with clock used), where
  you stand now (down, clock, timeouts, what score you need, field-goal odds)
  and a scouting note on the defense you're facing.
- **Defense**: you see the defensive front before you call the play (base,
  nickel, blitz, prevent, goal line), but they rotate at the snap about a
  quarter of the time. The front shifts the odds of each call.
- **On phones**: a floating play-call bar sits at the bottom of the screen
  with the clock, down and distance, a tempo toggle and a swipeable row of
  every call, so you can watch the field while you call plays.
- **Play-by-play**: uses the real names ("Wilson pass to Lockette,
  intercepted by Butler").
- **After you score**: choose the extra point or two, kick deep or onside, then
  play defense with your remaining timeouts while the opponent drives.

Situations and lineups are approximations from public game accounts; a few
depth-chart spots and jersey numbers may be off.

---

# Leonida Log

`gta6-companion/index.html` is a single-file GTA VI completion companion.

- **Checklist**: all 94 story missions by chapter, 30 side missions (Strangers &
  Freaks ones tagged), 26 robbery opportunities by gang, and 238 collectibles
  (cards, books, WAiNK landmarks/curiosities/sculptures, meditation spots,
  flamingos, stunts and more) with where to find each. Search, hide done, and a
  "My list" tab for your own goals.
- **Missables**: every story point of no return in order, with what you lose,
  what you keep and a do-first checklist; side-quest soft-locks; missable
  collectibles; a best-ending checklist and key choices. A banner on the
  checklist always shows the next point of no return, and those missions are
  flagged in the story list.
- **Spoiler toggle**: in the header. When hidden, anything past your story
  progress (later chapters' missions, upcoming points of no return, later
  choices, hidden trophies, the ending checklist) is blurred until you tap it.
- **Map**: a sketch of Leonida with every named area as a circle showing what's
  left there. Tap an area for its checklist; drag circles to fix positions.
- **Trophies**: all 55 trophies by tier. Mission and collectible trophies fill
  from your checklist, with tips.

Lists come from Game8's GTA 6 wiki (Nov 2026, still a work in progress there).
Area positions are approximate. Progress saves to your claude.ai account.

---

# Parts Bin

`parts-bin/index.html` is a single-file aftermarket firearm parts catalog with a
product-customizer front end, the way sneaker sites let you build your own shoe.

- **Build**: pick a firearm and set it up (Gen 3/4/5, MOS or standard slide,
  rail or no rail; for an AR the upper, handguard, barrel length, thread,
  trigger pins and buffer tube). It appears on a studio stage as a generic
  silhouette. Numbered hotspots walk you through each slot, and your picks
  show up on the drawing. A Finish step recolors the slide and frame. The
  running total uses the best retailer price you've logged, or the estimate.
- **Fit check**: every part is checked against the firearm *and* the other
  parts in the build. Firearms resolve to interfaces (optic cut, light mount,
  gas block, buffer tube...); parts say what they need, what they provide and
  what space they take. When something doesn't fit, the app searches the
  catalog for the parts that bridge the gap, chaining up to three deep (a light
  on a polymer handguard → low-profile gas block + M-LOK handguard + rail
  section), and adds them in one click. It also flags clashes (two forend
  replacements), soft "works, but" notes (co-witness sight height, steel mag
  catch) and parts nothing needs any more.
- **Install plan**: the steps from every part, in a sensible order (shop work,
  then gas and barrel work, internals, optics, lights, holster), starting with
  an unload check and ending with a function check and zero. It shows the
  overall difficulty (DIY → gunsmith), tools, hands-on time, and checkboxes to
  track progress, and flags legal points like pinning a muzzle device on a
  14.5" barrel or 922(r) on imported AKs. Copy it as text.
- **Catalog**: search and filter every part by firearm, category and brand, and
  sort by price. Open a part to log what retailers charge (with date, link and
  stock). It shows the best current price, the change since your last check at
  that store, and the older history.
- **Firearms**: add your own platforms, optionally copying another one's fit
  setup (and which parts fit) as a starting point.
- **Data**: everything saves in the browser. Back up to JSON or copy parts and
  prices as CSV (both shown for copying, since artifact pages can't download),
  restore by pasting a backup or choosing a file, or reset to the starter data.

**Footer:** the page ends with the "Powered by Brett AI" footer, copied from
`bai-project-repository/viewer/shared/powered-by-footer.html`.

**Sharing:** the Share button copies a link that carries the whole build, so opening it loads that
build. The live demo is at https://parts-bin-demo.pages.dev and `parts-bin/deploy.sh` republishes it.
Tests live in `parts-bin/tests/` (`node parts-bin/tests/run.js`).

The page also runs as a claude.ai artifact: `python3 parts-bin/build-artifact.py out.html`
strips the document wrapper the viewer adds itself.

- **Sources**: every rule (which firearms a part fits, each need, what it
  provides, what it replaces, its install steps) and every firearm setup fact
  can cite sources: link, publisher, type (maker / retailer / reference), a
  verbatim quote, the date checked, and whether it supports, partly supports or
  contradicts the rule. A part is *Sourced* only when every rule has a
  supporting source; *Disputed* if any source contradicts it. The fit check
  and install plan show the source next to each verdict and step, a coverage
  bar shows how much of a build's check is backed, and the catalog can filter
  to Unsourced parts as a to-do list.

The starter data (64 parts across 17 platforms) was drafted from general
knowledge, then checked against maker, retailer and reference pages. That pass
corrected about 40 rules: the RMSc vs. Holosun K footprint, separate RMR plates
for each optic system, the P320's ROMEO1PRO cut, SIG and Hellcat rails, the
S15's required steel mag catch, large-pin and commercial-tube versions, and
more. It attached 119 sources. About 60% of rules are sourced so far; install
steps are the main gap. The raw findings and the generator live in
`parts-bin/research/`. No retailer prices are included; those are yours to log.

---

# Bounty

`bounty/index.html` is a single-file commission marketplace: producers list a
product and what they pay per sale, freelance salespeople pick products, log
leads and track what they've earned. Live at https://bounty.brett-ai.com
(Cloudflare Pages project `bounty`).

- **Back end**: `bounty/worker.js` is a Pages worker that serves the page and
  answers `/api/*` with the same rules the page uses (the "Bounty core" script in
  `index.html`), against one shared marketplace stored in a D1 database bound as
  `DB`. Passwords are hashed (PBKDF2) and sign-in uses an HttpOnly session
  cookie. Saves use optimistic locking with retries, so simultaneous edits don't
  overwrite each other. Optional `ADMIN_EMAILS` variable (comma-separated):
  those emails become admin when they sign up.
- **For salespeople**: every lead has a next step and a due date (set when adding
  the lead, when logging a call, or by editing). Home opens with a Follow-ups list
  (overdue, today, coming up, and open deals with no next step), and pipeline cards
  show the next step in color by due date.
- **Points and leaderboard**: salespeople earn points for leads, logged touches
  (capped at 3 per deal per day), following up on time (once per next-step date),
  moving deals forward, wins, and most of all producer-confirmed sales (100 + 1 per
  $10 of commission). Points set a level (Rookie, Rising, Closer, Pro, Legend), and
  there are badges, a daily streak, and an optional monthly goal (commission, sales
  won or points). The Leaderboard tab ranks salespeople for the last 7 days, 30
  days or all time, overall or per product. Other salespeople see name, level,
  points, wins and streak only; producers see their own products' boards. Scores
  are worked out from deals and activity, so changing the rules (`POINTS` in the
  core) needs no data migration.
- **Build + monthly pricing**: a product can have a build fee plus a monthly fee,
  with one commission rate on the build and another on every monthly payment.
- **House listings**: Brett AI's two services (Single Build + Maintenance, $1,200 +
  $300/mo; Get to Know Your Business + Improve Efficiencies, $2,000 + $500/mo; 30%
  of the build + 10% of the monthly) are added once to the live site and the demo,
  under a Brett AI producer account with no password. Signing up with
  brett@brett-ai.com claims that account and its listings, so do that right after
  the back end goes live.
- **Where the data lives**: everything people enter (accounts, intake surveys,
  products, leads, deals, activity) is in the D1 database `bounty`. The admin's
  overview page downloads it all as CSV spreadsheets or one JSON file (passwords
  never included).
- **Without the server** (opening `index.html` directly, or no `DB` binding), the
  page falls back to an in-browser demo with sample data.
- **Deploy**: run `bounty/deploy.sh` from a Claude Code session. Or link the
  Cloudflare Pages project `bounty` to this repo (Settings > Build > Git
  repository; Cloudflare's GitHub app needs access to goofing-around first), with
  production branch `bounty-site`, build command `python3 bounty/build.py` and
  output directory `bounty/dist`, so every push deploys. Don't use the dashboard's
  drag-and-drop upload for the back end: it stores `_worker.js` as a plain file and
  the site 404s. The D1 database `bounty` is bound as `DB`; admin emails are in
  the `ADMIN_EMAILS` variable.
- **Display panel**: the "Aa Display" button in the bottom right (theme, color,
  text size, spacing, saved per device) is temporary. To remove it, delete the
  block between the `UI OPTIONS PANEL` comments at the end of `index.html`.
