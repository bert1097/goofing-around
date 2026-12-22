# defense-matchups: handoff for Claude Code

Side project with Brett's friend Tommy. Question: do NFL defenses change what they do based on the offense they face, and does it work? Start with `README.md` for how to run it, then `hypotheses.md`.

## Where things stand (2026-12-05)

First pass is done and published in `site/`. Findings:

- League-wide, defenses adapt. Against run-heavy offenses they stack the box about 4 points more and play two-high about 3 points less. Against WR1-dependent offenses they play two-high about 1.6 points more.
- One defense-season can't show it. Each team sees an offense type only 4 to 7 times, so the standard error is about 6 points against real shifts of 1 to 4. No single shift survives the false discovery correction.
- The Patriots (2018 to 2023) rank 11th of 32 in adaptiveness. No evidence yet that adapting lowers offense EPA.

Second pass (2026-12-06), whether the adapting defenses do works, pre-registered as H6 to H8:

- H6, play level: the 11 league moves (exploration seasons, |z| of 2.5 or more, pressure excluded; listed in `hypotheses.md` and asserted in `analyze.py`) don't work better against the offenses they're used on. Average payoff is -0.012, -0.005 and -0.012 EPA per play across the three eras, all intervals spanning zero. "More stacked box vs run-heavy" is -0.064 (interval -0.112 to -0.015) in exploration: the eighth man helps less against run-heavy teams.
- H7, game level: first-half alignment against second-half EPA gap has slope +0.004 (-0.001 to 0.009) over 1,891 games. The positive control passes: mean alignment is +0.45, about 8 standard errors above zero.
- H8: per defense-season slopes vary no more than noise (tau 0), so shrinkage sends every team to the league slope. It needs coordinator pooling.
- One reading: defenses may already be close to an equilibrium where each move's marginal payoff is about zero. Worth checking with the targeted outcome (rush EPA for box, WR1 production for two-high) before saying more.

The research plan is a claude.ai doc (https://claude.ai/artifact/47wWefphhfEoFeDKyLXoer). The first explorer page is a claude.ai artifact (https://claude.ai/artifact/K2EwJSVPMdZxFCJcaB2SAW). This repo copy is the one to keep updating.

## Decisions to keep

- **Rigor is the point.** Brett wants methods a working data scientist would recognize. Keep pre-registration, holdout seasons, game-level bootstrap, permutation tests, Benjamini-Hochberg and shrinkage. Don't swap in a simpler method without saying why.
- **Pre-registration.** `hypotheses.md` is dated. Don't edit past hypotheses. Add new ones with a new date before looking at their results, and record any change to the plan under "Changes from the pre-registered plan" on the page's Methods tab.
- **Eras.** Coverage labels start in 2018. The source changed in 2023 (NGS to FTN), and league man rate jumps from about 29% to 42%. Always compare within a season. Exploration is 2018 to 2021, holdout is 2022, replication is 2023 to 2025.
- **Pre-snap controls only.** The situation model uses down, distance, field zone and score (plus win probability and clock on the Explore tab). Never control for run or pass or anything else that happens after the snap.
- **Pressure is an outcome, not a choice.** Counting it as a defensive behavior made H5 look significant, because pressure lowers EPA by itself. It's excluded from adaptiveness and H5.
- **Two views on the page.** The Model results tab shows the pre-registered analysis at default filters. The Explore tab recomputes under any filter and is labeled as unshrunk and uncorrected. Keep that split honest.
- **Visual design is on hold.** Brett wants the findings settled first. The page is deliberately plain.

## Next steps, in order

1. Add defensive coordinators (not in nflverse; needs a source, research it) and pool seasons under the same coordinator. Then rerun H8 per coordinator (pre-register that first).
2. Use offense metrics as continuous values instead of top-third cutoffs.
3. Fit shifts as one hierarchical model (defense random effects, behavior by offense-type interactions) instead of per defense-season.
4. Compute offense types leaving out the game being measured (they currently use the full season).
5. Film check: Brett and Tommy chart the same 50 random flagged plays; report Cohen's kappa.
6. Later: visuals, then maybe a pitch to The Side Quest (thesidequest.com), which publishes one reader pitch a week.

## Gotchas

- `regexp_extract` in DuckDB returns `''`, not null, on no match. That's why `nullif` wraps it in `build_plays.py`.
- FTN personnel strings list linemen ("1 C, 2 G, 1 QB, 1 RB, 2 T, 1 TE, 3 WR"); NGS ones don't. The regex reads RB and TE counts from both.
- Stacked box rates also drop in 2024 with the new source. Within-season comparison handles it.
- The page packs plays into a 20-byte binary row (layout in `export_web.py`, decoder in `web/template.html`). Change both together.
- Win probability on the Explore tab is rounded to whole percents, so counts differ by about 1% from the pipeline.
- H6 to H8 sit at the end of `analyze.py` so they draw from the shared random generator after every older result. Add new analyses after them, not before, or H1 to H8 numbers all move.
- `build_plays.py` now carries `game_half`; overtime plays are in neither half for H7.
- Random seeds are fixed (Python `20261205`, page bootstrap seeded too). A rerun should reproduce every number; if it doesn't, something changed.
- Seeds alone aren't enough: the bootstrap and permutation draws follow row order, and DuckDB doesn't keep row order stable. Every table the pipeline writes needs an explicit `order by`, and picks like WR1 need a tie-break (2019 IND has a tie in targets). Since 2026-12-06, three back-to-back runs give a byte-identical `web_data.json`.
- `site/data/web_data.json` is derived from CC-BY-SA data and must keep its license file and FTN credit.
- This repo is public. The page names Brett and Tommy; check with Brett before adding anything more personal.
