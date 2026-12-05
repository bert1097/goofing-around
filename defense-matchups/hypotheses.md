# Pre-registered hypotheses

Written 2026-12-05, before any team-level results were computed. Only data coverage (which seasons have which fields) had been checked.

## Definitions

- **Neutral play:** regular season, downs 1 to 3, win probability 20% to 80%, outside the last 2 minutes of each half, run or pass, no kneels or spikes.
- **Behaviors:** man coverage, two-high shell, stacked box (8+ in the box), blitz (5+ rushers), pressure.
- **Offense types** (per offense-season, top third of the league that season unless noted):
  - Run-heavy: lowest third in pass rate over expected.
  - WR1-dependent: top third in the leading receiver's share of team targets.
  - TE-heavy: top third in share of plays with 2+ tight ends.
  - Elite QB: top third in EPA per dropback.
- **Shift:** a defense's situation-adjusted rate of a behavior against an offense type minus its rate against all other offenses, same season.
- **Adjusted EPA gap:** offense EPA per play in the game minus what opponent-adjusted team strengths predict.

## Hypotheses

**H1. Some defenses adapt.** More defense-season by behavior by offense-type shifts are significant than chance would produce.
- Test: game-level permutation test per shift, Benjamini-Hochberg at 10% false discovery rate.
- Yes if: more discoveries survive than the 10% expected under the null, and the share of p-values under 0.05 is clearly above 5%.

**H2. Belichick's Patriots adapt more than the average defense.**
- Test: the Patriots' average absolute shift across behaviors and offense types, 2018 to 2023, compared with the distribution for all 32 defenses.
- Yes if: the Patriots rank in the top quarter.

**H3. Adaptation is a stable trait, not noise.**
- Test: year-to-year correlation of each team's absolute shift score in consecutive seasons.
- Yes if: correlation above 0.2 with a 95% interval that excludes zero.

**H4. Taking away the WR1 lowers his production.**
- Test: WR1 target share against a given defense minus his own season average excluding that game.
- Yes if: defenses with high man or two-high rates against WR1-dependent teams show a negative average gap with a 95% interval that excludes zero.

**H5. Adapting works.**
- Test: the relationship between a defense's absolute shift in a game and the adjusted EPA gap in that game.
- Yes if: larger shifts go with lower offense EPA than predicted, with a 95% interval on the slope that excludes zero.

## Data split

- The coverage source changed in 2023 (NGS before, FTN after). League man rate jumps from about 31% to about 42% across the switch, so the two eras are not directly comparable.
- All rates are measured relative to the same-season league average.
- Exploration: 2018 to 2021. Holdout: 2022, same source. Replication: 2023 to 2025, FTN source.
