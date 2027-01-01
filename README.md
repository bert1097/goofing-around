# Grain & Ember

> Personal side project for goofing around. It is **not** part of Brett AI and
> should not be picked up by any Brett AI tooling, scanners, or indexes.
>
> Projects start here as folders. When one grows up, `python3 tools/graduate.py <folder>`
> moves it to its own repo with its history (dry run by default; see CLAUDE.md).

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

# Sun Times

`sun-times/index.html` is a single-file sunrise/sunset calculator. Pick a city (or a custom latitude, longitude and
time zone) and a date to see sunrise, sunset, daylight and solar noon in local time. Below that is a chart of daylight
hours across the year. It uses NOAA's solar equations; `sun-times/PLAN.md` has the design and the USNO test cases.

---

# Perfect Season

`perfect-season/index.html` is a single-file football draft game. Spin a random
franchise and season (1970–2025), read the roster's stat lines and draft one
player into an open spot. Fill twelve spots (QB, RB, 2 WR, TE, flex, OL, DL,
LB, CB, S, K), then the season simulates: 17 games and the playoffs. Goal: 20-0.

- Ratings are hidden; stats are generated from them per era (14/16/17-game
  seasons, lower passing numbers in older years), so you judge per game.
- "Stats only" mode hides Pro Bowl / All-Pro tags. Three rerolls per draft.
- Tuned so a drafter who could see true ratings goes 20-0 about 16% of the time;
  random picks about 0.5%.
- Every franchise and player is made up. Records save in the browser.

---

# 20-0

`twenty-oh/index.html` is a single-file football trivia game played as a season.
Pick a team; every game is one multiple-choice question on a 20-second clock.
Right answer, you win (faster answers win bigger); wrong or too slow, you lose.

- **Season**: 17 regular-season games, then the playoffs. 15+ wins earns the
  bye, 10-14 a wild card, fewer and you're out. Going 17-0 and winning three
  playoff games is the perfect 20-0.
- **Difficulty**: Rookie questions in weeks 1-6, Starter in 7-12, Pro Bowl in
  13-17 and the early playoff rounds, Hall of Fame for the Conference title and
  the Super Bowl. 161 questions: rules, nicknames, famous plays, records,
  Super Bowls, college, franchise history.
- **Lifelines**: one Audible (drops two wrong answers) and one Challenge (swaps
  the question), refreshed for the playoffs.
- **Perfect or bust** mode ends the season at the first loss.
- Best record, titles and seen questions save in the browser, so new seasons
  favor questions you haven't had. Copy result gives a shareable W/L line.

Facts were checked against the record book through the 2025 season; records
that could fall (single-season sacks, longest field goal) are left out.

---

# Build Sheet

`gta6-builds/index.html` is a single-file GTA VI car build planner. Live copy:
https://claude.ai/artifact/Syeu3scnPoG1VQQ6arswtZ

- **Cars**: 56 cars and bikes across every class (muscle, super, lowrider, donk,
  hot rod, off-road, sports bikes, dirt bikes, choppers), each with where to find it, what it costs to register, its
  stock stats and its specialist mod shop (Moses' Sultan, Andrew Node's Thrax,
  the Truth & Justice Caracara, the Black Moth Kamacho, the Contender and others).
- **Will it fit?**: pick a car and a protection part (reinforced, bash-bar or
  off-road bumpers, roll cage) to see whether guides name that car for it, list
  it for that kind of car, or don't confirm it. It also shows where to buy the
  part and what to fit instead. The mod tabs show the same tags on every option.
- **The plan, in order**: get the car, then one stop per shop, starting with the
  specialist, where you repair first and buy any Pro Build kit before single
  parts. Vice Vinyl comes last for wraps. Each part has a checkbox, a price and a
  running total, and parts nobody confirms are flagged before you drive out.
- **Parts**: protection parts, turbo, lift kits and portal suspension, snorkel,
  off-road tire types, cosmetic calipers and exhaust, and Pro Build kits by
  shop (Retro, Street Racing, Off-Road, Muscle, Lowrider, Luxury), each limited
  to the cars it fits. One guide says no shop sells armor or bulletproof parts.
- **Example builds**: max speed (Node's Thrax), max strength (T&J Caracara),
  best off-road (Black Moth Kamacho), a Sultan brawler, top muscle (Devil's
  Rope Gauntlet), a lowrider, a street tuner and a cheap Ganado.
- **Spoiler toggle**: blurs car locations and notes tied to story missions until
  tapped.
- A side-view drawing follows paint, finish, livery, wheels, stance, bumpers,
  cage, tint, underglow and nitrous. Stat bars show stock against estimated or
  typed-in post-mod numbers. There are also shopping challenge progress bars and
  build codes to copy and paste.

All facts come from fan guides (Dec 2026), which often disagree. Builds save to
the user's claude.ai account through the artifact database.

---

# Defensive Matchup Patterns

`defense-matchups/` asks whether NFL defenses change what they do based on the
offense they face (stacking the box against run-heavy teams, rolling safeties
toward a star receiver), and whether it works. Built with Tommy.

- `hypotheses.md` lists the hypotheses, written and dated before any team-level
  results were computed.
- `pipeline/` is the Python analysis: situation-adjusted rates, game bootstrap
  intervals, permutation tests, false discovery control, shrinkage and
  opponent-adjusted EPA.
- `site/index.html` is the explorer page, with filters for defense, seasons,
  offense type, down, distance, field zone, win probability and personnel.
  Serve `site/` with `python -m http.server` and open it.

First pass: defenses adapt league-wide, but a single team-season is too small a
sample to show it. Second pass (H6 to H8): the moves defenses make don't show
any payoff in offense EPA, and no team stands out at it yet. Data from nflverse; participation data from 2023 on is from
FTN Data (CC-BY-SA 4.0).

---

# Garage Bin

`garage/index.html` is the car version of Parts Bin, built on the same engine.
Open it in a browser.

- **Build**: pick a car, truck or SUV and set it up: trim, generation, engine,
  transmission, bed length, and whether it's registered in California. The car
  is drawn from side and rear. Ride height, wheel diameter and tire size follow
  your picks, and so do the wing, big brakes, light bar, rack, bed cover and steps.
- **Fit check**: bolt pattern, wheel diameter, tune, transmission, tire
  clearance, gearing and bed length. It suggests the missing parts: a downpipe
  needs a tune, a big brake kit on 16s needs 18" wheels, 35s need a lift and
  lower gears, and a light bar needs a bumper or roof rack. Lowering springs
  warn about camber. A clutch on an automatic won't fit.
- **Install plan**: jack-stand safety first, then a shop/DIY rating for each
  step. It ends with an alignment and a lug re-torque, and includes CARB and
  emissions notes for intakes and downpipes.
- Catalog, price log, sources, saved builds and backups work as they do in Parts Bin.

The starter data (11 vehicles, about 70 parts) was drafted from general
knowledge and is entirely **unsourced**. Check fitment with the maker before you buy.

---

# Week by Week

`pregnancy-compare/` is a proof-of-concept page that lines up two pregnancies
week by week, using invented sample data only. See `pregnancy-compare/README.md`.

---

# Sunday Edge Concepts

`sunday-edge/index.html` is a concept sheet: five ideas for a fantasy football
or betting tool, each with a small working demo on made-up numbers.

- **Parlay X-Ray**: the true chance of a parlay and how much the book keeps.
- **Floor or Ceiling**: start/sit based on how many points your matchup needs.
- **Rooting Guide**: one list of what to cheer for across fantasy, bets and pools.
- **Vig Check**: each book's cut and the best price on each side.
- **Receipts**: a bet journal that compares results with closing-line value.

Nothing here uses real odds or projections yet.

`sunday-edge/probe_apis.py` checks about 70 free NFL, fantasy and betting data
endpoints (Sleeper, ESPN, Next Gen Stats, nflverse files, Bovada, Polymarket
and more) and prints which ones respond. Run `python3 sunday-edge/probe_apis.py`.

---

# Low Tide

`low-tide/index.html` is a single-file treasure hunting game. Live copy:
https://claude.ai/artifact/3rXSLCeG4DgvRCSEmiiqpB. The sea has pulled
back from five islands. Solve the crew's clues, dig up their chests, and get
back to the boat before the tide covers the land.

- **Clues**: paces from a landmark, halfway points, "just as far again", crossing
  ropes, and torn map scraps. Later islands swap landmark names for riddles and
  turn some directions upside down.
- **The tide**: each island is generated from a seed and floods at a steady rate.
  Every clue says when its spot goes under, so the order you dig in matters. The
  clock starts on your first step and stops while the big map (M) is open.
- **The captain's hoard**: dig up any two crew chests to read his clue. It holds
  one of eight relics for the shelf on the title screen.
- **Risk**: get swept away and you lose that island's gold. Crabs knock coins
  loose; whack them with the spade.
- **Store**: spend gold between islands on boots, a faster spade, more time, a
  bigger breath, a crab pot or a lodestone.
- **Today's voyage** gives everyone the same five islands that day.

Move with WASD, arrows or by dragging. Space digs, F sets sail. Best score,
relics and an unfinished voyage save in the browser. `node low-tide/tests/run.js`
checks that every clue leads to its chest and that a bot can clear the islands.

---

# Football Time

`mancave-scoreboard/index.html` is a single-file demo of Football Time, a wall-hung
fantasy football scoreboard: a walnut frame under 2" thick, LED score windows, position
lamps and a ticker. Live copy: https://claude.ai/artifact/GKJKLoroDPLcXB5zZZozUN.
The 3D design is at https://claude.ai/artifact/1GfZSqfrqVyQ53sXcBocvb.

- **Big scores**: a fantasy matchup (standard or superflex league) or any NFL game.
- **Top screen**: three lines of small text. League matchups with projections and
  players left, or NFL games with clock, down and distance and your points in
  each, with your other league scores beside them.
- **Lamps**: QB, RB, WR, TE and FLEX for each team. Color is points against
  projection. The more of those players are on the field, the brighter it gets.
  Set each player to yet to play, playing, red zone, finished or out.
- **Big plays**: run a play and the board shows whose player it was: blue for
  yours, pink for your opponent's, both when one play helps each side.
- **Bottom screen**: plays scroll along the top line, and every player's points
  and alerts page along the bottom line. Alert filters are modeled on the Real
  sports app, by play type, whose player, quarter, score, yards, custom trackers
  and muted games.

Rules for building the real one (the 3D design is drawn to match; nothing has been
built or stress tested, so have someone qualified check it first):

- **Hanging**: about 32 lb before wiring. Wall cleat: two #10 x 2-1/2" screws into
  each of two studs, never drywall alone. Board cleat: eight #8 x 1-1/4" screws
  through the back panel and hanging rail into the plywood, no longer or they reach
  the face. Glue and screw the battens to the plywood, and pocket-screw them to the
  walnut frame. Fit both lock brackets.
- **Power**: a listed external 24 V supply marked Class 2 or LPS, 100 W or less.
  Never swap in a bigger one to stop dimming. 5 A fuse on the 24 V line, and a 5 A
  fuse and 18 AWG wire for each of the 18 LED panels.
- **Software**: cap the total draw near 80 W, including big plays and bright lamps,
  and keep flashes under 3 a second.
- **Live boards**: only non-conductive straps against the LED panels, clear of
  their plugs. Real panels vary, so check yours before cutting straps.
- **Heat**: measure the inside temperature before leaving it on unattended.

Everything on it is sample data; no live scores are connected yet. The LED
lettering is Jersey and the logo is drawn from Alfa Slab One (both SIL Open Font
License). Tests: `node mancave-scoreboard/tests/run.js`.

`mancave-scoreboard/site/` is the product site, with buttons that light up the board in fantasy or NFL mode. Edit `page.html`, then
`node mancave-scoreboard/site/build.mjs`; the board comes from the demo, and names and prices from
`bounty/product.json`. Tests: `node mancave-scoreboard/tests/site.js`.
Live copy: https://claude.ai/artifact/MQWUWpzq9hTEP7EkTKKtTm.

`mancave-scoreboard/bounty/` holds its sample listing and sales kit for Bounty, ready to add; see the README there.

---

# Raleigh Live

`raleigh-live/` is a live 3D map of Raleigh: about 526,000 buildings (measured heights inside the city), buses, trains and
flights moving in real time, weather, and 195 city and county map layers. Tap a bus, train or plane to ride along with it.
Live at https://raleigh-live.pages.dev; `raleigh-live/deploy.sh` republishes it. To run it locally:
`node raleigh-live/dev.mjs`, then open http://localhost:8788. Details, sources and upkeep are in `raleigh-live/README.md`.
Tests: `cd raleigh-live && npm test`.

---

# Dust Bowl

`dust-bowl/index.html` is a single-file 3D game in the spirit of Rocket League, with robot vacuums. Knock a giant
ball of yarn under the other team's couch while the cats watch. Live copy: https://claude.ai/artifact/Tt7kzL51KcaWspvrUV1Sqq

- **Cereal is boost**: spilled cereal fills your bin and boosting burns it. Some of what you burn lands back on the
  rug, where anyone can take it. Goals blow cereal everywhere.
- **Moves**: hop, a second hop to dodge, and boost in the air to climb. Ram an opponent at full boost and they spill
  most of their bin.
- **Modes**: one player with bots, or two on a split screen (same team or head to head). 1v1 to 3v3, three bot
  levels, 2 to 5 minute matches, next goal wins in overtime.
- **Extras**: ball camera, goal replays, shots, saves and assists, how much of the rug each team vacuumed, and a
  passenger for the lid (cat, duck, cactus, cone or crown).
- **Controls**: WASD or arrows, Shift to boost, Space to hop, C for the camera. Gamepads and touch work too.

It loads three.js from jsDelivr, so it needs a connection. The physics, rules and bots are in the `sim` script block
with no graphics in it. `node dust-bowl/tests/run.js` plays simulated matches; add `page` to play the page in Chromium too.
