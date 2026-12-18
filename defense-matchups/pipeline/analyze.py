"""Step 3: models and tests from hypotheses.md.

1. Expected behavior rates from pre-snap situation only (league model per season).
2. Shift per defense-season x behavior x offense type, with game bootstrap
   intervals, game permutation p-values, Benjamini-Hochberg q-values and
   empirical-Bayes shrinkage.
3. Opponent-adjusted EPA (ridge per season) and the game-level EPA gap.
4. WR1 target-share gap.
5. Hypothesis tests H1 to H5.

Usage: python -I analyze.py <build_dir>
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression, RidgeCV

B = Path(sys.argv[1])
RNG = np.random.default_rng(20261205)
N_BOOT, N_PERM = 1000, 2000

BEHAVIORS = ["b_man", "b_two_high", "b_stacked_box", "b_blitz", "b_pressure"]
TYPES = ["run_heavy", "wr1_dependent", "te_heavy", "elite_qb"]
SITUATION = ["down", "distance", "field_zone", "score_bucket"]  # pre-snap only


def era(season):
    if season <= 2021:
        return "exploration"
    if season == 2022:
        return "holdout"
    return "replication"


plays = pd.read_parquet(B / "plays.parquet")
otypes = pd.read_parquet(B / "offense_types.parquet")
plays = plays[plays.season >= 2018].copy()  # coverage fields start in 2018
plays["neutral"] = plays.is_reg & plays.is_early_down & plays.is_neutral_wp & plays.is_not_two_min
plays["score_bucket"] = pd.cut(plays.score_differential, [-99, -9, -4, 3, 8, 99]).astype(str)
plays = plays.merge(otypes[["season", "offense"] + [f"is_{t}" for t in TYPES]],
                    on=["season", "offense"], how="left")
neutral = plays[plays.neutral].copy()

# ---------- 1. expected rates from situation ----------
for b in BEHAVIORS:
    neutral[f"exp_{b}"] = np.nan
    for season, g in neutral.groupby("season"):
        m = g[b].notna()
        if m.sum() < 1000:
            continue
        X = pd.get_dummies(g.loc[m, SITUATION].astype(str), drop_first=True)
        y = g.loc[m, b].astype(int)
        model = LogisticRegression(max_iter=500, C=1.0).fit(X, y)
        neutral.loc[g.index[m], f"exp_{b}"] = model.predict_proba(X)[:, 1]
    neutral[f"res_{b}"] = neutral[b] - neutral[f"exp_{b}"]

# game-level sums per defense
games = []
for b in BEHAVIORS:
    g = (neutral[neutral[f"res_{b}"].notna()]
         .groupby(["season", "defense", "game_id", "offense"] + [f"is_{t}" for t in TYPES])
         .agg(n=(f"res_{b}", "size"), s=(f"res_{b}", "sum"), obs=(b, "mean"))
         .reset_index())
    g["behavior"] = b[2:]
    games.append(g)
games = pd.concat(games, ignore_index=True)


# ---------- 2. shifts ----------
def shift_stats(s, n, f):
    """s, n: per-game residual sums and counts. f: 0/1 flag per game."""
    f = f.astype(bool)
    if f.sum() == 0 or (~f).sum() == 0:
        return None
    est = s[f].sum() / n[f].sum() - s[~f].sum() / n[~f].sum()
    # bootstrap: resample games within each group
    i1 = np.flatnonzero(f); i0 = np.flatnonzero(~f)
    b1 = RNG.choice(i1, (N_BOOT, len(i1))); b0 = RNG.choice(i0, (N_BOOT, len(i0)))
    boot = s[b1].sum(1) / n[b1].sum(1) - s[b0].sum(1) / n[b0].sum(1)
    # permutation: shuffle the flag across this defense's games
    perm = np.argsort(RNG.random((N_PERM, len(f))), axis=1)
    F = f[perm]
    null = (F * s).sum(1) / (F * n).sum(1) - (~F * s).sum(1) / (~F * n).sum(1)
    p = (np.sum(np.abs(null) >= abs(est)) + 1) / (N_PERM + 1)
    return dict(shift=est, se=boot.std(ddof=1), lo=np.percentile(boot, 2.5),
                hi=np.percentile(boot, 97.5), p=p, n_type_games=int(f.sum()),
                n_other_games=int((~f).sum()), plays_type=int(n[f].sum()))


rows = []
for (season, defense, beh), g in games.groupby(["season", "defense", "behavior"]):
    s, n = g.s.to_numpy(), g.n.to_numpy()
    for t in TYPES:
        r = shift_stats(s, n, g[f"is_{t}"].fillna(0).to_numpy())
        if r:
            rows.append(dict(season=season, defense=defense, behavior=beh, offense_type=t, **r))
shifts = pd.DataFrame(rows)
shifts["era"] = shifts.season.map(era)


def bh(p):
    p = np.asarray(p); m = len(p); o = np.argsort(p)
    q = p[o] * m / np.arange(1, m + 1)
    q = np.minimum.accumulate(q[::-1])[::-1]
    out = np.empty(m); out[o] = np.minimum(q, 1)
    return out


shifts["q"] = shifts.groupby("era").p.transform(bh)

# empirical-Bayes shrinkage toward zero, per behavior x type x era
grp = shifts.groupby(["behavior", "offense_type", "era"])
tau2 = (grp["shift"].transform("var") - grp["se"].transform(lambda s: (s ** 2).mean())).clip(lower=0)
shifts["shrink_weight"] = tau2 / (tau2 + shifts["se"] ** 2)
shifts["shrunk"] = shifts["shift"] * shifts["shrink_weight"]

# ---------- 3. opponent-adjusted EPA ----------
neutral["exp_epa"] = np.nan
for season, g in neutral.groupby("season"):
    X = pd.concat([pd.get_dummies("o_" + g.offense), pd.get_dummies("d_" + g.defense),
                   (g.offense == g.home_team).astype(int).rename("home")], axis=1)
    model = RidgeCV(alphas=[10, 30, 100, 300, 1000, 3000]).fit(X, g.epa)
    neutral.loc[g.index, "exp_epa"] = model.predict(X)
epa_games = (neutral.groupby(["season", "defense", "game_id", "offense"] + [f"is_{t}" for t in TYPES])
             .agg(plays=("epa", "size"), epa=("epa", "mean"), exp_epa=("exp_epa", "mean"))
             .reset_index())
epa_games["epa_gap"] = epa_games.epa - epa_games.exp_epa


def boot_mean(x, w):
    x, w = np.asarray(x), np.asarray(w)
    if len(x) == 0:
        return np.nan, np.nan, np.nan
    idx = RNG.choice(len(x), (N_BOOT, len(x)))
    bm = (x[idx] * w[idx]).sum(1) / w[idx].sum(1)
    return (x * w).sum() / w.sum(), np.percentile(bm, 2.5), np.percentile(bm, 97.5)


out_rows = []
for (season, defense), g in epa_games.groupby(["season", "defense"]):
    for t in TYPES:
        sub = g[g[f"is_{t}"] == 1]
        if len(sub):
            m, lo, hi = boot_mean(sub.epa_gap, sub.plays)
            out_rows.append(dict(season=season, defense=defense, offense_type=t,
                                 games=len(sub), epa_gap=m, lo=lo, hi=hi))
outcomes = pd.DataFrame(out_rows)

# ---------- 4. WR1 target share gap ----------
pt = plays[plays.is_reg & (plays["pass"] == 1) & plays.receiver_player_id.notna()]
wr1 = otypes[["season", "offense", "wr1_id", "wr1_name"]]
tg = (pt.merge(wr1, on=["season", "offense"])
      .assign(is_wr1=lambda d: (d.receiver_player_id == d.wr1_id).astype(int))
      .groupby(["season", "offense", "defense", "game_id", "wr1_name"])
      .agg(targets=("is_wr1", "size"), wr1_targets=("is_wr1", "sum")).reset_index())
tot = tg.groupby(["season", "offense"])[["targets", "wr1_targets"]].transform("sum")
tg["share"] = tg.wr1_targets / tg.targets
tg["share_rest"] = (tot.wr1_targets - tg.wr1_targets) / (tot.targets - tg.targets)
tg["share_gap"] = tg.share - tg.share_rest
tg = tg.merge(otypes[["season", "offense", "is_wr1_dependent"]], on=["season", "offense"])

wr_rows = []
for (season, defense), g in tg[tg.is_wr1_dependent == 1].groupby(["season", "defense"]):
    m, lo, hi = boot_mean(g.share_gap, g.targets)
    wr_rows.append(dict(season=season, defense=defense, games=len(g), share_gap=m, lo=lo, hi=hi,
                        opponents=", ".join(f"{o} ({w})" for o, w in zip(g.offense, g.wr1_name))))
wr1_out = pd.DataFrame(wr_rows)

# ---------- 5. hypotheses ----------
results = {}

# H1: more significant shifts than chance
h1 = {}
for e, g in shifts.groupby("era"):
    h1[e] = dict(tests=len(g), share_p_under_05=round((g.p < 0.05).mean(), 4),
                 bh_discoveries_q10=int((g.q < 0.10).sum()))
results["H1"] = h1

# adaptiveness score per defense-season
adapt = (shifts[shifts.behavior != "pressure"].assign(abs_shrunk=lambda d: d.shrunk.abs())
         .groupby(["season", "defense", "era"]).abs_shrunk.mean()
         .rename("adaptiveness").reset_index())
adapt["rank"] = adapt.groupby("season").adaptiveness.rank(ascending=False).astype(int)

# H2: Patriots 2018-2023 vs league
mean_by_team = adapt[adapt.season.between(2018, 2023)].groupby("defense").adaptiveness.mean()
results["H2"] = dict(ne_mean=round(mean_by_team["NE"], 4),
                     ne_rank=int(mean_by_team.rank(ascending=False)["NE"]),
                     teams=len(mean_by_team),
                     league_median=round(mean_by_team.median(), 4))

# H3: year-to-year stability
a = adapt.pivot(index="defense", columns="season", values="adaptiveness")
pairs = pd.concat([pd.DataFrame({"x": a[s], "y": a[s + 1], "season": s})
                   for s in a.columns if s + 1 in a.columns]).dropna()
# exclude the 2022->2023 pair that crosses the data source change
pairs = pairs[pairs.season != 2022]
r = np.corrcoef(pairs.x, pairs.y)[0, 1]
boot = []
teams = pairs.index.unique()
for _ in range(N_BOOT):
    pick = RNG.choice(teams, len(teams))
    bb = pairs.loc[pick]
    boot.append(np.corrcoef(bb.x, bb.y)[0, 1])
results["H3"] = dict(r=round(r, 3), lo=round(np.percentile(boot, 2.5), 3),
                     hi=round(np.percentile(boot, 97.5), 3), pairs=len(pairs))

# H4: WR1 share gap vs WR1-dependent offenses, by the game's coverage shift
cov_dev = (games[games.behavior.isin(["man", "two_high"])]
           .assign(rate=lambda d: d.s / d.n)
           .assign(rate=lambda d: d.rate - d.groupby(["season", "defense", "behavior"]).rate.transform("mean"))
           .pivot_table(index=["season", "defense", "game_id"], columns="behavior", values="rate")
           .reset_index())
h4 = tg[tg.is_wr1_dependent == 1].merge(cov_dev, on=["season", "defense", "game_id"], how="left")
h4["heavy_coverage"] = (h4[["man", "two_high"]].max(axis=1) > 0.10)  # 10+ points above its own season norm
m1, lo1, hi1 = boot_mean(h4[h4.heavy_coverage].share_gap, h4[h4.heavy_coverage].targets)
m0, lo0, hi0 = boot_mean(h4[~h4.heavy_coverage].share_gap, h4[~h4.heavy_coverage].targets)
results["H4"] = dict(heavy_coverage_games=int(h4.heavy_coverage.sum()),
                     heavy_share_gap=round(m1, 4), heavy_lo=round(lo1, 4), heavy_hi=round(hi1, 4),
                     other_games=int((~h4.heavy_coverage).sum()),
                     other_share_gap=round(m0, 4), other_lo=round(lo0, 4), other_hi=round(hi0, 4))

# H5: game-level adaptation magnitude vs EPA gap
# pressure is left out: it is partly an outcome of the offense, not a defensive choice
dev = games[games.behavior != "pressure"].assign(rate=lambda d: d.s / d.n)
dev["season_mean"] = dev.groupby(["season", "defense", "behavior"]).rate.transform("mean")
dev["z"] = (dev.rate - dev.season_mean) / dev.groupby("behavior").rate.transform("std")
mag = dev.groupby(["season", "defense", "game_id"]).z.apply(lambda z: z.abs().mean()).rename("magnitude")
h5 = epa_games.merge(mag.reset_index(), on=["season", "defense", "game_id"]).dropna()
x, y = h5.magnitude.to_numpy(), h5.epa_gap.to_numpy()
slope = np.polyfit(x, y, 1)[0]
bs = [np.polyfit(x[i], y[i], 1)[0] for i in RNG.choice(len(x), (N_BOOT, len(x)))]
results["H5"] = dict(all=dict(games=len(h5), slope=round(slope, 4),
                     lo=round(np.percentile(bs, 2.5), 4), hi=round(np.percentile(bs, 97.5), 4)))
for e, g in h5.assign(era=h5.season.map(era)).groupby("era"):
    x, y = g.magnitude.to_numpy(), g.epa_gap.to_numpy()
    bs = [np.polyfit(x[i], y[i], 1)[0] for i in RNG.choice(len(x), (N_BOOT, len(x)))]
    results["H5"][e] = dict(games=len(g), slope=round(np.polyfit(x, y, 1)[0], 4),
                            lo=round(np.percentile(bs, 2.5), 4), hi=round(np.percentile(bs, 97.5), 4))

# ---------- save ----------
shifts.to_parquet(B / "shifts.parquet", index=False)
adapt.to_parquet(B / "adaptiveness.parquet", index=False)
outcomes.to_parquet(B / "outcomes.parquet", index=False)
wr1_out.to_parquet(B / "wr1.parquet", index=False)
(B / "hypotheses_results.json").write_text(json.dumps(results, indent=2))
print(json.dumps(results, indent=2))
