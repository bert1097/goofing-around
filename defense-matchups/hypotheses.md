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

---

# Added 2026-12-06: does the adapting that defenses do work?

Written before computing any of the results below. Already known when this was written: the first-pass results above, including the league-wide shifts by era and H5 (no link between how much a defense changes in a game and offense EPA).

H5 asked whether games where a defense changes *a lot* go better. It ignores direction (a stacked box against a passing team counts the same as against a running team) and it measures the change on the same plays as the outcome, so in-game reactions blur it. These hypotheses ask whether the changes defenses actually make, in the direction they make them, pay off.

## Definitions

- **League moves:** the behavior by offense-type pairs where the league-wide average shift in the exploration seasons (2018 to 2021) is at least 2.5 standard errors from zero, pressure excluded. There are 11, each with a direction:
  - Stacked box: more against run-heavy; less against elite QB and WR1-dependent.
  - Two-high: less against run-heavy; more against WR1-dependent and elite QB.
  - Blitz: more against run-heavy; less against elite QB and WR1-dependent.
  - Man: less against TE-heavy and WR1-dependent.
  The directions come from exploration seasons only, so holdout and replication tests don't reuse the data that chose them.
- **Expected EPA:** the opponent-adjusted expectation from the first pass (ridge on offense, defense and home, per season).
- **Payoff of a league move (play level):** with situation controls (down, distance, field zone, score), offense personnel group, and the play's expected EPA, the behavior's effect on offense EPA against the offense type minus its effect against all other offenses, same season. Signed so that positive means the move is good for the defense: it helps more against the offenses the league uses it against (or hurts more against the ones it avoids it against).
- **Alignment (game level):** for each behavior, the defense's situation-adjusted rate in the game's first half minus its own rate in its other games that season. Multiply by the league direction for that behavior against this opponent (+1, -1, or the sum when the opponent has several types), scale each behavior by its league-wide game-level standard deviation, and add up. High means the defense moved the way the league moves against this kind of offense. Opponents with no type have no expected direction and are left out.
- **Second-half EPA gap:** offense EPA per play minus expected EPA, neutral plays in the second half only. Games need at least 8 neutral plays in each half.

## Hypotheses

**H6. The moves defenses make are the right ones.**
- Test: payoff for each of the 11 league moves, and the play-weighted average across them. Intervals from a game-level bootstrap. Benjamini-Hochberg at 10% across the 11 per-move payoffs.
- Yes if: the average payoff is positive with a 95% interval above zero in the exploration seasons, and positive in both the holdout and the replication seasons.

**H7. Games where a defense adapts go better.**
- Test: slope of second-half EPA gap on first-half alignment, game-level bootstrap. Reported overall and by era.
- Yes if: the slope is negative (more alignment, less offense EPA) with a 95% interval below zero, overall and in the same direction in each era.
- Secondary (not part of the yes/no): the same slope with whole-game alignment and whole-game EPA gap, for comparison with H5.
- Known bias: if an offense is doing well early, a defense may respond by moving further in the league's direction, and the offense may keep doing well. That pushes the slope toward zero or positive, so a negative slope here would understate the true effect.

**H8. Some defenses adapt better than others, and it lasts.**
- Test: for each defense-season, the H7 slope among its own games, shrunk toward the league slope (empirical Bayes, as for shifts). Year-to-year correlation of the shrunk slope in consecutive seasons, leaving out 2022 to 2023 (source change).
- Yes if: correlation above 0.2 with a 95% interval (team bootstrap) above zero.
- The per-season sample is small (about 16 games), so a "no" here is expected to be inconclusive. Pooling under the same defensive coordinator is the next step.
