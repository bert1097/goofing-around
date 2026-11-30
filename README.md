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
Area positions are approximate. Progress saves in your browser.
