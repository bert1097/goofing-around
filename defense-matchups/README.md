# Defensive Matchup Patterns

Do NFL defenses change what they do based on the offense they face, and does it work?

## Run it

Needs Python 3.11+ with pandas, pyarrow, duckdb and scikit-learn.

```
# 1. Download nflverse data (2016-2025) into data/
for y in $(seq 2016 2025); do
  curl -sL -o data/pbp_$y.parquet  https://github.com/nflverse/nflverse-data/releases/download/pbp/play_by_play_$y.parquet
  curl -sL -o data/part_$y.parquet https://github.com/nflverse/nflverse-data/releases/download/pbp_participation/pbp_participation_$y.parquet
done

# 2. Build, analyze, export
python -I pipeline/build_plays.py data build
python -I pipeline/offense_types.py build
python -I pipeline/analyze.py build
python -I pipeline/export_web.py build site/data/web_data.json
cp web/template.html site/index.html
```

Open `site/index.html` through a local server (`python -m http.server` in `site/`).

## Files

- `hypotheses.md` lists the pre-registered hypotheses, dated before any team-level results were computed.
- `pipeline/build_plays.py` joins play-by-play and participation data, flags the neutral-play filters and labels the defensive behaviors.
- `pipeline/offense_types.py` gives each offense-season its metrics and within-season percentiles.
- `pipeline/analyze.py` runs the situation model, shifts, bootstrap, permutation tests, false discovery rate, shrinkage, opponent-adjusted EPA, the WR1 test and H1 to H5, then whether adapting works (H6 to H8).
- `pipeline/export_web.py` packs plays and results for the page.
- `web/template.html` is the explorer page.

Random seeds are fixed, so a rerun gives the same numbers.

## Credit

Data from nflverse. Participation data from 2023 on is from FTN Data, licensed CC-BY-SA 4.0: credit FTN Data via nflverse.

## Status and next steps

First pass done on 2026-12-05. Results are on the page's Hypotheses tab. In short: league-wide shifts are clear (about +4 points of stacked boxes against run-heavy offenses), but single team-seasons are too noisy to show them, and there's no evidence yet that adapting lowers offense EPA.

Second pass on 2026-12-06: does the adapting that defenses do work? Pre-registered as H6 to H8. None is supported. The 11 moves the league clearly makes don't work better against the offenses they're used on (average payoff about -0.01 EPA per play in every era; an eighth man in the box even helps less against run-heavy teams). Games where a defense moves further in the league's direction in the first half go no better in the second half, though defenses clearly do make the moves. Team-level payoffs don't vary beyond noise, so no team can be singled out yet.

Next, in order:

1. Add defensive coordinators and pool seasons under the same coordinator, then rerun H8 per coordinator.
2. Use offense metrics as continuous values instead of top-third cutoffs.
3. Fit the shifts as one hierarchical model instead of per defense-season.
4. Film check: Brett and Tommy each chart the same 50 random flagged plays and measure agreement.
5. Design the page's visuals (on hold until the findings settle).
